"""PDF intake invariants: magic bytes, immutable hash and provenance."""

from __future__ import annotations

import hashlib
import os
import re
import zlib
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from urllib.parse import quote
from uuid import UUID

from .encryption import (
    ENVELOPE_MAGIC,
    EnvelopeEncryptionError,
    EnvelopeMetadata,
    KeyProvider,
    configured_key_provider,
    decrypt_envelope,
    encrypt_envelope,
    is_encrypted_envelope,
)

PDF_MAGIC = b"%PDF-"
PDF_CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'none'; object-src 'self'; frame-ancestors 'self'"
)
_ENVELOPE_OVERHEAD_BYTES = 4096
_MAX_OBJSTM_STREAMS = 256
_MAX_OBJSTM_TOTAL_BYTES = 16 * 1024 * 1024
_PDF_NAME_RE = re.compile(rb"/([A-Za-z0-9_.#+\-]+)")
_PDF_HEX_ESCAPE_RE = re.compile(rb"#([0-9A-Fa-f]{2})")
_PDF_STREAM_RE = re.compile(rb"(?s)(<<(?:(?!(?:<<|>>)).)*?>>)\s*stream\r?\n(.*?)\r?\n?endstream")
_FORBIDDEN_PDF_NAMES = frozenset(
    {
        "JavaScript",
        "JS",
        "Launch",
        "RichMedia",
        "SubmitForm",
        "ImportData",
        "XFA",
    }
)
_SUSPICIOUS_ACTION_TRIGGERS = frozenset({"OpenAction", "AA"})
_DANGEROUS_TRIGGER_TARGETS = frozenset(
    {"URI", "GoToR", "GoToE", "Named", "Sound", "Movie", "Rendition"}
)


@dataclass(frozen=True)
class SourceFile:
    path: Path
    sha256: str
    size: int
    mime_type: str = "application/pdf"
    envelope: EnvelopeMetadata | None = None


@dataclass(frozen=True)
class Provenance:
    source_url: str | None
    publisher_domain: str | None
    retrieved_at: str | None
    sha256: str
    redirect_chain: tuple[str, ...] = ()
    source_verified_by: UUID | None = None


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _decode_pdf_name(raw_name: bytes) -> str:
    decoded = _PDF_HEX_ESCAPE_RE.sub(lambda m: bytes([int(m.group(1), 16)]), raw_name)
    return decoded.decode("latin-1", errors="ignore")


def _extract_pdf_structural_chunks(content: bytes) -> list[bytes]:
    """Return non-stream PDF object structure plus bounded decompressed /ObjStm bodies.

    Stream payloads for images/fonts are skipped so random compressed bytes cannot cause
    false positives, while compressed object streams (/ObjStm) are safely inspected so
    active objects cannot hide behind FlateDecode compression.
    """

    chunks: list[bytes] = []
    cursor = 0
    objstm_count = 0
    objstm_bytes = 0

    for match in _PDF_STREAM_RE.finditer(content):
        dict_bytes = match.group(1)
        stream_bytes = match.group(2)
        chunks.append(content[cursor : match.start()])
        chunks.append(dict_bytes)
        cursor = match.end()

        dict_names = {_decode_pdf_name(m.group(1)) for m in _PDF_NAME_RE.finditer(dict_bytes)}
        if "ObjStm" in dict_names and objstm_count < _MAX_OBJSTM_STREAMS:
            objstm_count += 1
            if "FlateDecode" in dict_names or "Fl" in dict_names:
                try:
                    decomp = zlib.decompressobj()
                    remaining = _MAX_OBJSTM_TOTAL_BYTES - objstm_bytes
                    if remaining > 0:
                        inflated = decomp.decompress(stream_bytes, remaining)
                        objstm_bytes += len(inflated)
                        chunks.append(inflated)
                except zlib.error:
                    pass
            elif len(stream_bytes) <= _MAX_OBJSTM_TOTAL_BYTES - objstm_bytes:
                objstm_bytes += len(stream_bytes)
                chunks.append(stream_bytes)

    chunks.append(content[cursor:])
    return chunks


def inspect_pdf_active_content(content: bytes) -> tuple[str, ...]:
    """Read-only scan for executable/active PDF constructs without altering file bytes."""

    findings: list[str] = []
    seen: set[str] = set()

    for chunk in _extract_pdf_structural_chunks(content):
        tokens = [(m.start(), _decode_pdf_name(m.group(1))) for m in _PDF_NAME_RE.finditer(chunk)]
        for idx, (_pos, name) in enumerate(tokens):
            if name in _FORBIDDEN_PDF_NAMES and name not in seen:
                seen.add(name)
                findings.append(f"/{name}")
            elif name in _SUSPICIOUS_ACTION_TRIGGERS:
                # Inspect nearby dictionary tokens; allow harmless /OpenAction /GoTo navigation.
                window_names = {tok for _p, tok in tokens[idx + 1 : idx + 10]}
                dangerous = window_names & _DANGEROUS_TRIGGER_TARGETS
                if dangerous:
                    tag = f"{name}:{sorted(dangerous)[0]}"
                    if tag not in seen:
                        seen.add(tag)
                        findings.append(f"/{name}->/{sorted(dangerous)[0]}")

    return tuple(findings)


def validate_pdf_bytes(content: bytes) -> None:
    if len(content) < 5 or not content.startswith(PDF_MAGIC):
        raise ValueError("INVALID_PDF_MAGIC")
    if b"%%EOF" not in content[-4096:]:
        raise ValueError("INVALID_PDF_STRUCTURE")
    if inspect_pdf_active_content(content):
        raise ValueError("PDF_ACTIVE_CONTENT_FORBIDDEN")


def save_immutable_pdf(
    content: bytes,
    destination: Path,
    *,
    key_provider: KeyProvider | None = None,
) -> SourceFile:
    validate_pdf_bytes(content)
    digest = sha256_bytes(content)
    meta: EnvelopeMetadata | None = None
    stored_bytes = content
    if key_provider is not None:
        stored_bytes, meta = encrypt_envelope(
            content, key_provider, aad=digest.encode("ascii")
        )
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"{digest}.pdf"
    if not target.exists():
        with NamedTemporaryFile(
            mode="wb", prefix=".incoming-", suffix=".pdf", dir=destination, delete=False
        ) as temporary:
            temporary.write(stored_bytes)
            temporary.flush()
            os.fsync(temporary.fileno())
            staged = Path(temporary.name)
        try:
            try:
                os.link(staged, target)
            except FileExistsError:
                pass
        finally:
            staged.unlink(missing_ok=True)
    on_disk = target.read_bytes()
    if is_encrypted_envelope(on_disk):
        provider = key_provider or configured_key_provider()
        try:
            plain = decrypt_envelope(on_disk, provider, aad=digest.encode("ascii"))
        except EnvelopeEncryptionError as exc:
            raise ValueError("IMMUTABLE_FILE_CONFLICT") from exc
        if sha256_bytes(plain) != digest:
            raise ValueError("IMMUTABLE_FILE_CONFLICT")
    else:
        if sha256_bytes(on_disk) != digest:
            raise ValueError("IMMUTABLE_FILE_CONFLICT")
        meta = None
    return SourceFile(path=target, sha256=digest, size=len(content), envelope=meta)


def save_source_file(
    content: bytes,
    source_format: str,
    destination: Path,
    *,
    key_provider: KeyProvider | None = None,
) -> str:
    """Keep the uploaded Word/TXT file next to the PDF rendered from it."""
    digest = sha256_bytes(content)
    stored_bytes = content
    if key_provider is not None:
        stored_bytes, _ = encrypt_envelope(
            content, key_provider, aad=digest.encode("ascii")
        )
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"{digest}.{source_format}"
    if not target.exists():
        with NamedTemporaryFile(
            mode="wb", prefix=".incoming-", dir=destination, delete=False
        ) as temporary:
            temporary.write(stored_bytes)
            temporary.flush()
            os.fsync(temporary.fileno())
            staged = Path(temporary.name)
        try:
            try:
                os.link(staged, target)
            except FileExistsError:
                pass
        finally:
            staged.unlink(missing_ok=True)
    on_disk = target.read_bytes()
    if is_encrypted_envelope(on_disk):
        provider = key_provider or configured_key_provider()
        try:
            plain = decrypt_envelope(on_disk, provider, aad=digest.encode("ascii"))
        except EnvelopeEncryptionError as exc:
            raise ValueError("IMMUTABLE_FILE_CONFLICT") from exc
        if sha256_bytes(plain) != digest:
            raise ValueError("IMMUTABLE_FILE_CONFLICT")
    elif sha256_bytes(on_disk) != digest:
        raise ValueError("IMMUTABLE_FILE_CONFLICT")
    return digest


def _stored_pdf_path(store_root: Path, relative_path: str, digest: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or relative_path != f"originals/{digest}.pdf":
        raise ValueError("PDF_STORAGE_CONFLICT")
    return store_root / "originals" / f"{digest}.pdf"


# (resolved path, digest) -> (size, mtime_ns, ctime_ns) of the file when its
# SHA-256 last matched.  Bounded; any change to the file invalidates the entry.
_VERIFIED_FILES: OrderedDict[tuple[str, str], tuple[int, int, int]] = OrderedDict()
_VERIFIED_FILES_LIMIT = 512
_VERIFIED_FILES_LOCK = Lock()


def verify_immutable_pdf(
    store_root: Path,
    relative_path: str,
    digest: str,
    *,
    max_bytes: int,
    key_provider: KeyProvider | None = None,
) -> None:
    """Check a stored PDF still matches its digest without loading it into memory when plaintext.

    Used to re-validate evidence for every chat turn.  When size and timestamps
    are unchanged since the last successful check the hash is not recomputed.
    Encrypted ``EVENC1`` envelopes are decrypted and checked against ``digest``.
    """

    target = _stored_pdf_path(store_root, relative_path, digest)
    try:
        resolved = target.resolve()
        if not resolved.is_relative_to(store_root.resolve()):
            raise ValueError("PDF_STORAGE_CONFLICT")
        stat = resolved.stat()
        if stat.st_size > max_bytes + _ENVELOPE_OVERHEAD_BYTES:
            raise ValueError("PDF_STORAGE_CONFLICT")
        key = (str(resolved), digest)
        signature = (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
        with _VERIFIED_FILES_LOCK:
            if _VERIFIED_FILES.get(key) == signature:
                _VERIFIED_FILES.move_to_end(key)
                return
        with resolved.open("rb") as stream:
            head = stream.read(len(ENVELOPE_MAGIC))
        if head == ENVELOPE_MAGIC:
            raw = resolved.read_bytes()
            provider = key_provider or configured_key_provider()
            try:
                plaintext = decrypt_envelope(raw, provider, aad=digest.encode("ascii"))
            except EnvelopeEncryptionError as exc:
                raise ValueError("PDF_STORAGE_CONFLICT") from exc
            if len(plaintext) > max_bytes or sha256_bytes(plaintext) != digest:
                with _VERIFIED_FILES_LOCK:
                    _VERIFIED_FILES.pop(key, None)
                raise ValueError("PDF_STORAGE_CONFLICT")
        else:
            if stat.st_size > max_bytes:
                raise ValueError("PDF_STORAGE_CONFLICT")
            hasher = hashlib.sha256()
            read = 0
            with resolved.open("rb") as stream:
                while chunk := stream.read(1024 * 1024):
                    read += len(chunk)
                    if read > max_bytes:
                        raise ValueError("PDF_STORAGE_CONFLICT")
                    hasher.update(chunk)
            if hasher.hexdigest() != digest:
                with _VERIFIED_FILES_LOCK:
                    _VERIFIED_FILES.pop(key, None)
                raise ValueError("PDF_STORAGE_CONFLICT")
    except OSError as exc:
        raise ValueError("PDF_STORAGE_CONFLICT") from exc
    with _VERIFIED_FILES_LOCK:
        _VERIFIED_FILES[key] = signature
        _VERIFIED_FILES.move_to_end(key)
        while len(_VERIFIED_FILES) > _VERIFIED_FILES_LIMIT:
            _VERIFIED_FILES.popitem(last=False)


SOURCE_FORMATS = ("docx", "doc", "txt")

SOURCE_MEDIA: dict[str, tuple[str, str]] = {
    "pdf": ("application/pdf", "inline"),
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "attachment",
    ),
    "doc": ("application/msword", "attachment"),
    "txt": ("text/plain", "attachment"),
}


def content_disposition(disposition: str, filename: str, source_format: str) -> str:
    """RFC 6266 header with an ASCII fallback and the original (UTF-8) file name."""

    name = Path(filename.replace("\\", "/")).name.strip() or f"document.{source_format}"
    name = re.sub(r"[\x00-\x1f\x7f\"]", "_", name)
    if not name.lower().endswith(f".{source_format}"):
        name = f"{name}.{source_format}"
    ascii_name = (
        re.sub(r"[^A-Za-z0-9._\-]+", "_", name).strip("_") or f"document.{source_format}"
    )
    return f'{disposition}; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(name)}'


def read_original_source_bytes(
    store_root: Path,
    *,
    original_file_path: str,
    source_hash: str,
    source_format: str,
    source_file_sha256: str | None,
    max_bytes: int,
    key_provider: KeyProvider | None = None,
) -> tuple[bytes, str]:
    """Read and SHA-verify the original uploaded file (PDF or Word/TXT source)."""

    if source_format == "pdf":
        content = read_immutable_pdf(
            store_root,
            original_file_path,
            source_hash,
            max_bytes=max_bytes,
            key_provider=key_provider,
        )
        return content, source_hash
    content = read_immutable_source(
        store_root,
        source_format,
        source_file_sha256,
        max_bytes=max_bytes,
        key_provider=key_provider,
    )
    return content, source_file_sha256 or ""


def read_immutable_source(
    store_root: Path,
    source_format: str,
    digest: str | None,
    *,
    max_bytes: int,
    key_provider: KeyProvider | None = None,
) -> bytes:
    """Bytes of the Word/TXT file the curator uploaded, checked against its own SHA-256."""

    if source_format not in SOURCE_FORMATS or not digest or not re.fullmatch(
        r"[0-9a-f]{64}", digest
    ):
        raise ValueError("SOURCE_STORAGE_CONFLICT")
    target = store_root / "sources" / f"{digest}.{source_format}"
    try:
        if not target.resolve().is_relative_to(store_root.resolve()):
            raise ValueError("SOURCE_STORAGE_CONFLICT")
        with target.open("rb") as stream:
            raw = stream.read(max_bytes + _ENVELOPE_OVERHEAD_BYTES + 1)
    except OSError as exc:
        raise ValueError("SOURCE_STORAGE_CONFLICT") from exc
    if is_encrypted_envelope(raw):
        provider = key_provider or configured_key_provider()
        try:
            content = decrypt_envelope(raw, provider, aad=digest.encode("ascii"))
        except EnvelopeEncryptionError as exc:
            raise ValueError("SOURCE_STORAGE_CONFLICT") from exc
    else:
        content = raw
    if len(content) > max_bytes:
        raise ValueError("SOURCE_STORAGE_CONFLICT")
    if sha256_bytes(content) != digest:
        raise ValueError("SOURCE_STORAGE_CONFLICT")
    return content


def read_immutable_pdf(
    store_root: Path,
    relative_path: str,
    digest: str,
    *,
    max_bytes: int,
    key_provider: KeyProvider | None = None,
) -> bytes:
    """Never follow an arbitrary stored path or serve bytes with a changed hash."""
    target = _stored_pdf_path(store_root, relative_path, digest)
    try:
        if not target.resolve().is_relative_to(store_root.resolve()):
            raise ValueError("PDF_STORAGE_CONFLICT")
        with target.open("rb") as stream:
            raw = stream.read(max_bytes + _ENVELOPE_OVERHEAD_BYTES + 1)
    except OSError as exc:
        raise ValueError("PDF_STORAGE_CONFLICT") from exc
    if is_encrypted_envelope(raw):
        provider = key_provider or configured_key_provider()
        try:
            content = decrypt_envelope(raw, provider, aad=digest.encode("ascii"))
        except EnvelopeEncryptionError as exc:
            raise ValueError("PDF_STORAGE_CONFLICT") from exc
    else:
        content = raw
    if len(content) > max_bytes:
        raise ValueError("PDF_STORAGE_CONFLICT")
    if sha256_bytes(content) != digest:
        raise ValueError("PDF_STORAGE_CONFLICT")
    return content
