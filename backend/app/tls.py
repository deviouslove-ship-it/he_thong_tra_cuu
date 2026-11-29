"""Mandatory LAN HTTPS/TLS certificate provisioning, validation and probe helpers.

Uses OpenSSL's ``libcrypto`` already bundled with Python's ``ssl`` module so the
Windows LAN portable package can generate and rotate a two-tier local CA +
server certificate (ECDSA P-256, SAN for localhost + LAN IPs + hostname) completely
offline without extra third-party Python packages or external ``openssl.exe``.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import hashlib
import http.client
import ipaddress
import json
import os
import secrets
import socket
import ssl
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

# Ensure Python's ssl extension has loaded OpenSSL into the current process.
_ = ssl.OPENSSL_VERSION

_MBSTRING_UTF8 = 0x1000
_CA_VALIDITY_DAYS = 3650
_SERVER_VALIDITY_DAYS = 825
_RENEW_BEFORE_DAYS = 30


class TlsError(ValueError):
    """Raised when TLS certificate provisioning or validation fails."""


@dataclass(frozen=True)
class TlsMaterial:
    certfile: Path
    keyfile: Path
    ca_certfile: Path | None
    mode: str  # "custom" | "local_ca"
    regenerated: bool
    san_dns: tuple[str, ...]
    san_ips: tuple[str, ...]
    fingerprint_sha256: str


class _X509V3Ctx(ctypes.Structure):
    # OpenSSL 3 x509v3_ctx_st has 8 pointers/fields; 256 bytes gives ample headroom.
    _fields_ = [("_opaque", ctypes.c_byte * 256)]


_LIBCRYPTO: ctypes.CDLL | None = None


def _load_libcrypto() -> ctypes.CDLL:
    global _LIBCRYPTO
    if _LIBCRYPTO is not None:
        return _LIBCRYPTO

    candidates: list[str] = []
    if sys.platform == "win32":
        prefixes = {Path(sys.prefix), Path(sys.base_prefix), Path(sys.executable).parent}
        for prefix in prefixes:
            for rel in ("DLLs", "", "Library/bin"):
                folder = prefix / rel if rel else prefix
                if not folder.is_dir():
                    continue
                for pattern in ("libcrypto-3-x64.dll", "libcrypto-3*.dll", "libcrypto-1_1-x64.dll"):
                    for match in sorted(folder.glob(pattern)):
                        candidates.append(str(match))
        candidates.extend(["libcrypto-3-x64.dll", "libcrypto-3.dll"])
    else:
        found = ctypes.util.find_library("crypto")
        if found:
            candidates.append(found)
        candidates.extend(["libcrypto.so.3", "libcrypto.so.1.1", "libcrypto.dylib"])

    lib: ctypes.CDLL | None = None
    last_error: Exception | None = None
    for candidate in candidates:
        try:
            lib = ctypes.CDLL(candidate)
            break
        except OSError as exc:
            last_error = exc
    if lib is None:
        raise TlsError(f"OpenSSL libcrypto runtime not available: {last_error}")

    vp = ctypes.c_void_p
    cp = ctypes.c_char_p
    ci = ctypes.c_int
    cl = ctypes.c_long

    lib.EVP_PKEY_CTX_new_from_name.argtypes = [vp, cp, cp]
    lib.EVP_PKEY_CTX_new_from_name.restype = vp
    lib.EVP_PKEY_CTX_free.argtypes = [vp]
    lib.EVP_PKEY_CTX_free.restype = None
    lib.EVP_PKEY_keygen_init.argtypes = [vp]
    lib.EVP_PKEY_keygen_init.restype = ci
    lib.EVP_PKEY_CTX_set_group_name.argtypes = [vp, cp]
    lib.EVP_PKEY_CTX_set_group_name.restype = ci
    lib.EVP_PKEY_generate.argtypes = [vp, ctypes.POINTER(vp)]
    lib.EVP_PKEY_generate.restype = ci
    lib.EVP_PKEY_free.argtypes = [vp]
    lib.EVP_PKEY_free.restype = None
    lib.EVP_sha256.argtypes = []
    lib.EVP_sha256.restype = vp

    lib.X509_new.argtypes = []
    lib.X509_new.restype = vp
    lib.X509_free.argtypes = [vp]
    lib.X509_free.restype = None
    lib.X509_set_version.argtypes = [vp, cl]
    lib.X509_set_version.restype = ci
    lib.X509_get_serialNumber.argtypes = [vp]
    lib.X509_get_serialNumber.restype = vp
    lib.BN_bin2bn.argtypes = [cp, ci, vp]
    lib.BN_bin2bn.restype = vp
    lib.BN_to_ASN1_INTEGER.argtypes = [vp, vp]
    lib.BN_to_ASN1_INTEGER.restype = vp
    lib.BN_free.argtypes = [vp]
    lib.BN_free.restype = None

    lib.X509_getm_notBefore.argtypes = [vp]
    lib.X509_getm_notBefore.restype = vp
    lib.X509_getm_notAfter.argtypes = [vp]
    lib.X509_getm_notAfter.restype = vp
    lib.X509_gmtime_adj.argtypes = [vp, cl]
    lib.X509_gmtime_adj.restype = vp

    lib.X509_get_subject_name.argtypes = [vp]
    lib.X509_get_subject_name.restype = vp
    lib.X509_set_issuer_name.argtypes = [vp, vp]
    lib.X509_set_issuer_name.restype = ci
    lib.X509_NAME_add_entry_by_txt.argtypes = [vp, cp, ci, cp, ci, ci, ci]
    lib.X509_NAME_add_entry_by_txt.restype = ci
    lib.X509_set_pubkey.argtypes = [vp, vp]
    lib.X509_set_pubkey.restype = ci
    lib.X509_sign.argtypes = [vp, vp, vp]
    lib.X509_sign.restype = ci

    lib.X509V3_set_ctx.argtypes = [ctypes.POINTER(_X509V3Ctx), vp, vp, vp, vp, ci]
    lib.X509V3_set_ctx.restype = None
    lib.X509V3_EXT_conf.argtypes = [vp, ctypes.POINTER(_X509V3Ctx), cp, cp]
    lib.X509V3_EXT_conf.restype = vp
    lib.X509_add_ext.argtypes = [vp, vp, ci]
    lib.X509_add_ext.restype = ci
    lib.X509_EXTENSION_free.argtypes = [vp]
    lib.X509_EXTENSION_free.restype = None

    lib.BIO_s_mem.argtypes = []
    lib.BIO_s_mem.restype = vp
    lib.BIO_new.argtypes = [vp]
    lib.BIO_new.restype = vp
    lib.BIO_new_mem_buf.argtypes = [cp, ci]
    lib.BIO_new_mem_buf.restype = vp
    lib.BIO_read.argtypes = [vp, ctypes.c_char_p, ci]
    lib.BIO_read.restype = ci
    lib.BIO_free.argtypes = [vp]
    lib.BIO_free.restype = ci

    lib.PEM_write_bio_X509.argtypes = [vp, vp]
    lib.PEM_write_bio_X509.restype = ci
    lib.PEM_write_bio_PrivateKey.argtypes = [vp, vp, vp, vp, ci, vp, vp]
    lib.PEM_write_bio_PrivateKey.restype = ci
    lib.PEM_read_bio_X509.argtypes = [vp, vp, vp, vp]
    lib.PEM_read_bio_X509.restype = vp
    lib.PEM_read_bio_PrivateKey.argtypes = [vp, vp, vp, vp]
    lib.PEM_read_bio_PrivateKey.restype = vp

    _LIBCRYPTO = lib
    return lib


def _read_bio_all(lib: ctypes.CDLL, bio: Any) -> bytes:
    chunks: list[bytes] = []
    buf = ctypes.create_string_buffer(4096)
    while True:
        n = int(lib.BIO_read(bio, buf, len(buf)))
        if n <= 0:
            break
        chunks.append(buf.raw[:n])
    return b"".join(chunks)


def _dump_cert_pem(lib: ctypes.CDLL, cert: Any) -> bytes:
    bio = lib.BIO_new(lib.BIO_s_mem())
    if not bio:
        raise TlsError("Failed to allocate OpenSSL memory BIO for certificate")
    try:
        if lib.PEM_write_bio_X509(bio, cert) != 1:
            raise TlsError("Failed to serialize X.509 certificate to PEM")
        return _read_bio_all(lib, bio)
    finally:
        lib.BIO_free(bio)


def _dump_key_pem(lib: ctypes.CDLL, pkey: Any) -> bytes:
    bio = lib.BIO_new(lib.BIO_s_mem())
    if not bio:
        raise TlsError("Failed to allocate OpenSSL memory BIO for private key")
    try:
        if lib.PEM_write_bio_PrivateKey(bio, pkey, None, None, 0, None, None) != 1:
            raise TlsError("Failed to serialize private key to PEM")
        return _read_bio_all(lib, bio)
    finally:
        lib.BIO_free(bio)


def _load_cert_pem(lib: ctypes.CDLL, pem: bytes) -> Any:
    bio = lib.BIO_new_mem_buf(pem, len(pem))
    if not bio:
        raise TlsError("Failed to allocate OpenSSL BIO for reading certificate")
    try:
        cert = lib.PEM_read_bio_X509(bio, None, None, None)
        if not cert:
            raise TlsError("Invalid X.509 PEM certificate")
        return cert
    finally:
        lib.BIO_free(bio)


def _load_key_pem(lib: ctypes.CDLL, pem: bytes) -> Any:
    bio = lib.BIO_new_mem_buf(pem, len(pem))
    if not bio:
        raise TlsError("Failed to allocate OpenSSL BIO for reading private key")
    try:
        pkey = lib.PEM_read_bio_PrivateKey(bio, None, None, None)
        if not pkey:
            raise TlsError("Invalid PEM private key")
        return pkey
    finally:
        lib.BIO_free(bio)


def _set_random_serial(lib: ctypes.CDLL, cert: Any) -> None:
    raw = bytearray(secrets.token_bytes(16))
    raw[0] = (raw[0] & 0x7F) | 0x01  # Positive 127-bit serial number
    bn = lib.BN_bin2bn(bytes(raw), len(raw), None)
    if not bn:
        raise TlsError("Failed to generate certificate serial number")
    try:
        serial = lib.X509_get_serialNumber(cert)
        if not lib.BN_to_ASN1_INTEGER(bn, serial):
            raise TlsError("Failed to assign certificate serial number")
    finally:
        lib.BN_free(bn)


def _add_name_field(lib: ctypes.CDLL, name: Any, field: bytes, value: str) -> None:
    encoded = value.encode("utf-8")
    if lib.X509_NAME_add_entry_by_txt(name, field, _MBSTRING_UTF8, encoded, -1, -1, 0) != 1:
        raise TlsError(f"Failed to set X.509 subject field {field.decode('ascii')}")


def _add_extension(
    lib: ctypes.CDLL,
    cert: Any,
    issuer_cert: Any,
    name: bytes,
    value: str,
) -> None:
    ctx = _X509V3Ctx()
    lib.X509V3_set_ctx(ctypes.byref(ctx), issuer_cert, cert, None, None, 0)
    ext = lib.X509V3_EXT_conf(None, ctypes.byref(ctx), name, value.encode("ascii"))
    if not ext:
        raise TlsError(f"Failed to build X.509v3 extension {name.decode('ascii')}={value}")
    try:
        if lib.X509_add_ext(cert, ext, -1) != 1:
            raise TlsError(f"Failed to attach X.509v3 extension {name.decode('ascii')}")
    finally:
        lib.X509_EXTENSION_free(ext)


def _generate_ec_key(lib: ctypes.CDLL) -> Any:
    ctx = lib.EVP_PKEY_CTX_new_from_name(None, b"EC", None)
    if not ctx:
        raise TlsError("Failed to create OpenSSL EC keygen context")
    try:
        if lib.EVP_PKEY_keygen_init(ctx) != 1:
            raise TlsError("Failed to initialize EC key generation")
        if lib.EVP_PKEY_CTX_set_group_name(ctx, b"P-256") != 1:
            raise TlsError("Failed to select EC P-256 curve")
        pkey = ctypes.c_void_p()
        if lib.EVP_PKEY_generate(ctx, ctypes.byref(pkey)) != 1 or not pkey.value:
            raise TlsError("Failed to generate ECDSA P-256 private key")
        return pkey.value
    finally:
        lib.EVP_PKEY_CTX_free(ctx)


def _create_local_ca(lib: ctypes.CDLL) -> tuple[bytes, bytes]:
    pkey = _generate_ec_key(lib)
    cert = lib.X509_new()
    if not cert:
        lib.EVP_PKEY_free(pkey)
        raise TlsError("Failed to allocate CA certificate")
    try:
        if lib.X509_set_version(cert, 2) != 1:
            raise TlsError("Failed to set CA X.509 v3 version")
        _set_random_serial(lib, cert)
        lib.X509_gmtime_adj(lib.X509_getm_notBefore(cert), -300)
        lib.X509_gmtime_adj(lib.X509_getm_notAfter(cert), _CA_VALIDITY_DAYS * 86400)
        subject = lib.X509_get_subject_name(cert)
        _add_name_field(lib, subject, b"O", "Evidence RAG")
        _add_name_field(lib, subject, b"CN", "Evidence RAG Local LAN CA")
        if lib.X509_set_issuer_name(cert, subject) != 1:
            raise TlsError("Failed to set CA issuer name")
        if lib.X509_set_pubkey(cert, pkey) != 1:
            raise TlsError("Failed to set CA public key")
        _add_extension(lib, cert, cert, b"basicConstraints", "critical,CA:TRUE,pathlen:0")
        _add_extension(lib, cert, cert, b"keyUsage", "critical,keyCertSign,cRLSign")
        _add_extension(lib, cert, cert, b"subjectKeyIdentifier", "hash")
        if lib.X509_sign(cert, pkey, lib.EVP_sha256()) == 0:
            raise TlsError("Failed to self-sign local CA certificate")
        return _dump_cert_pem(lib, cert), _dump_key_pem(lib, pkey)
    finally:
        lib.X509_free(cert)
        lib.EVP_PKEY_free(pkey)


def _create_server_cert(
    lib: ctypes.CDLL,
    ca_cert_pem: bytes,
    ca_key_pem: bytes,
    *,
    dns_names: Sequence[str],
    ip_addresses: Sequence[str],
) -> tuple[bytes, bytes]:
    ca_cert = _load_cert_pem(lib, ca_cert_pem)
    ca_key = _load_key_pem(lib, ca_key_pem)
    server_key = _generate_ec_key(lib)
    server_cert = lib.X509_new()
    if not server_cert:
        lib.X509_free(ca_cert)
        lib.EVP_PKEY_free(ca_key)
        lib.EVP_PKEY_free(server_key)
        raise TlsError("Failed to allocate server certificate")
    try:
        if lib.X509_set_version(server_cert, 2) != 1:
            raise TlsError("Failed to set server X.509 v3 version")
        _set_random_serial(lib, server_cert)
        lib.X509_gmtime_adj(lib.X509_getm_notBefore(server_cert), -300)
        lib.X509_gmtime_adj(lib.X509_getm_notAfter(server_cert), _SERVER_VALIDITY_DAYS * 86400)
        subject = lib.X509_get_subject_name(server_cert)
        cn = dns_names[0] if dns_names else "localhost"
        _add_name_field(lib, subject, b"O", "Evidence RAG")
        _add_name_field(lib, subject, b"CN", cn)
        issuer_subject = lib.X509_get_subject_name(ca_cert)
        if lib.X509_set_issuer_name(server_cert, issuer_subject) != 1:
            raise TlsError("Failed to set server issuer name")
        if lib.X509_set_pubkey(server_cert, server_key) != 1:
            raise TlsError("Failed to set server public key")
        _add_extension(lib, server_cert, ca_cert, b"basicConstraints", "critical,CA:FALSE")
        _add_extension(lib, server_cert, ca_cert, b"keyUsage", "critical,digitalSignature")
        _add_extension(lib, server_cert, ca_cert, b"extendedKeyUsage", "serverAuth")
        _add_extension(lib, server_cert, ca_cert, b"subjectKeyIdentifier", "hash")
        _add_extension(
            lib, server_cert, ca_cert, b"authorityKeyIdentifier", "keyid:always,issuer"
        )
        san_entries = [f"DNS:{name}" for name in dns_names] + [f"IP:{ip}" for ip in ip_addresses]
        _add_extension(lib, server_cert, ca_cert, b"subjectAltName", ",".join(san_entries))
        if lib.X509_sign(server_cert, ca_key, lib.EVP_sha256()) == 0:
            raise TlsError("Failed to sign server certificate with local CA")
        return _dump_cert_pem(lib, server_cert), _dump_key_pem(lib, server_key)
    finally:
        lib.X509_free(server_cert)
        lib.EVP_PKEY_free(server_key)
        lib.EVP_PKEY_free(ca_key)
        lib.X509_free(ca_cert)


def _normalize_san(
    dns_names: Sequence[str],
    ip_addresses: Sequence[str],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    clean_dns: list[str] = ["localhost"]
    for raw in dns_names:
        name = raw.strip().lower()
        if not name or any(ch.isspace() or ch in ",;" for ch in name):
            continue
        try:
            ipaddress.ip_address(name)
            continue
        except ValueError:
            pass
        if name not in clean_dns:
            clean_dns.append(name)

    clean_ips: list[str] = ["127.0.0.1", "::1"]
    for raw in ip_addresses:
        candidate = raw.strip()
        if not candidate:
            continue
        try:
            normalized = str(ipaddress.ip_address(candidate))
        except ValueError:
            continue
        if normalized not in clean_ips:
            clean_ips.append(normalized)
    return tuple(clean_dns), tuple(clean_ips)


def _decode_cert_metadata(certfile: Path) -> dict[str, Any]:
    decode_fn = getattr(ssl, "_ssl", None)
    test_decode = getattr(decode_fn, "_test_decode_cert", None) if decode_fn is not None else None
    if callable(test_decode):
        decoded = test_decode(str(certfile))
        if isinstance(decoded, dict):
            return decoded
    return {}


def _cert_not_after(certfile: Path) -> datetime | None:
    meta = _decode_cert_metadata(certfile)
    raw = meta.get("notAfter")
    if not isinstance(raw, str):
        return None
    ts = ssl.cert_time_to_seconds(raw)
    return datetime.fromtimestamp(ts, tz=UTC)


def _cert_fingerprint_sha256(certfile: Path) -> str:
    der = ssl.PEM_cert_to_DER_cert(certfile.read_text(encoding="ascii"))
    return hashlib.sha256(der).hexdigest()


def validate_tls_pair(certfile: Path, keyfile: Path, *, min_valid_days: int = 0) -> str:
    """Verify PEM cert+key pair loads cleanly under TLS 1.2+ and is not expired."""

    if not certfile.is_file():
        raise TlsError(f"TLS_CERTFILE_NOT_FOUND: {certfile}")
    if not keyfile.is_file():
        raise TlsError(f"TLS_KEYFILE_NOT_FOUND: {keyfile}")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        ctx.load_cert_chain(certfile=str(certfile), keyfile=str(keyfile))
    except (ssl.SSLError, OSError) as exc:
        raise TlsError(f"TLS_CERT_KEY_INVALID: {exc}") from exc

    not_after = _cert_not_after(certfile)
    if not_after is not None:
        threshold = datetime.now(UTC) + timedelta(days=min_valid_days)
        if not_after <= threshold:
            raise TlsError(f"TLS_CERT_EXPIRED_OR_EXPIRING: {not_after.isoformat()}")
    try:
        return _cert_fingerprint_sha256(certfile)
    except Exception as exc:
        raise TlsError(f"TLS_CERT_DECODE_FAILED: {exc}") from exc


def _write_private_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    if os.name != "nt":
        os.chmod(tmp, 0o600)
    tmp.replace(path)


def _san_matches(
    meta_path: Path, dns_names: tuple[str, ...], ip_addresses: tuple[str, ...]
) -> bool:
    if not meta_path.is_file():
        return False
    try:
        saved = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return bool(
        isinstance(saved, dict)
        and saved.get("dns") == list(dns_names)
        and saved.get("ips") == list(ip_addresses)
    )


def ensure_lan_tls_material(
    tls_dir: Path,
    *,
    dns_names: Sequence[str] = (),
    ip_addresses: Sequence[str] = (),
    custom_cert: Path | None = None,
    custom_key: Path | None = None,
) -> TlsMaterial:
    """Validate custom TLS cert/key or provision a two-tier local LAN CA + server cert."""

    if custom_cert is not None or custom_key is not None:
        if custom_cert is None or custom_key is None:
            raise TlsError("Both EVIDENCE_TLS_CERTFILE and EVIDENCE_TLS_KEYFILE must be set.")
        fingerprint = validate_tls_pair(custom_cert, custom_key, min_valid_days=0)
        return TlsMaterial(
            certfile=custom_cert.resolve(),
            keyfile=custom_key.resolve(),
            ca_certfile=None,
            mode="custom",
            regenerated=False,
            san_dns=(),
            san_ips=(),
            fingerprint_sha256=fingerprint,
        )

    clean_dns, clean_ips = _normalize_san(dns_names, ip_addresses)
    tls_dir.mkdir(parents=True, exist_ok=True)
    ca_cert_path = tls_dir / "evidence-local-ca.crt"
    ca_key_path = tls_dir / "evidence-local-ca.key"
    server_cert_path = tls_dir / "server.crt"
    server_key_path = tls_dir / "server.key"
    san_meta_path = tls_dir / "server.san.json"

    lib = _load_libcrypto()
    ca_regenerated = False
    try:
        validate_tls_pair(ca_cert_path, ca_key_path, min_valid_days=_RENEW_BEFORE_DAYS)
    except TlsError:
        ca_cert_pem, ca_key_pem = _create_local_ca(lib)
        _write_private_file(ca_cert_path, ca_cert_pem)
        _write_private_file(ca_key_path, ca_key_pem)
        ca_regenerated = True

    server_regenerated = False
    if not ca_regenerated and _san_matches(san_meta_path, clean_dns, clean_ips):
        try:
            fingerprint = validate_tls_pair(
                server_cert_path, server_key_path, min_valid_days=_RENEW_BEFORE_DAYS
            )
            return TlsMaterial(
                certfile=server_cert_path.resolve(),
                keyfile=server_key_path.resolve(),
                ca_certfile=ca_cert_path.resolve(),
                mode="local_ca",
                regenerated=False,
                san_dns=clean_dns,
                san_ips=clean_ips,
                fingerprint_sha256=fingerprint,
            )
        except TlsError:
            pass

    server_cert_pem, server_key_pem = _create_server_cert(
        lib,
        ca_cert_path.read_bytes(),
        ca_key_path.read_bytes(),
        dns_names=clean_dns,
        ip_addresses=clean_ips,
    )
    _write_private_file(server_cert_path, server_cert_pem)
    _write_private_file(server_key_path, server_key_pem)
    fingerprint = validate_tls_pair(server_cert_path, server_key_path, min_valid_days=1)
    san_meta_path.write_text(
        json.dumps(
            {
                "dns": list(clean_dns),
                "ips": list(clean_ips),
                "fingerprint_sha256": fingerprint,
                "generated_at_utc": datetime.now(UTC).isoformat(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    server_regenerated = True
    return TlsMaterial(
        certfile=server_cert_path.resolve(),
        keyfile=server_key_path.resolve(),
        ca_certfile=ca_cert_path.resolve(),
        mode="local_ca",
        regenerated=ca_regenerated or server_regenerated,
        san_dns=clean_dns,
        san_ips=clean_ips,
        fingerprint_sha256=fingerprint,
    )


def probe_https(
    url: str,
    *,
    cafile: Path | None = None,
    timeout: float = 5.0,
) -> tuple[int, str]:
    """Perform a certificate-verified HTTPS GET request for launcher health checks."""

    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise TlsError("HTTPS URL is required for TLS probe")
    context = ssl.create_default_context(cafile=str(cafile) if cafile else None)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    port = parsed.port or 443
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    conn = http.client.HTTPSConnection(
        parsed.hostname,
        port,
        timeout=timeout,
        context=context,
    )
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", errors="replace")
        return resp.status, body
    finally:
        conn.close()


def _detect_local_hostname() -> str:
    try:
        return socket.gethostname()
    except OSError:
        return "localhost"


def _cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evidence RAG mandatory LAN TLS helper.")
    sub = parser.add_subparsers(dest="command", required=True)

    ensure_cmd = sub.add_parser("ensure", help="Ensure or validate TLS cert/key material.")
    ensure_cmd.add_argument("--tls-dir", required=True)
    ensure_cmd.add_argument("--host", action="append", default=[])
    ensure_cmd.add_argument("--ip", action="append", default=[])
    ensure_cmd.add_argument("--cert", default="")
    ensure_cmd.add_argument("--key", default="")

    probe_cmd = sub.add_parser("probe", help="Verify an HTTPS endpoint using the configured CA.")
    probe_cmd.add_argument("--url", required=True)
    probe_cmd.add_argument("--cafile", default="")
    probe_cmd.add_argument("--timeout", type=float, default=5.0)

    args = parser.parse_args(argv)
    try:
        if args.command == "ensure":
            hosts = list(args.host) or [_detect_local_hostname()]
            material = ensure_lan_tls_material(
                Path(args.tls_dir),
                dns_names=hosts,
                ip_addresses=list(args.ip),
                custom_cert=Path(args.cert) if args.cert else None,
                custom_key=Path(args.key) if args.key else None,
            )
            print(
                json.dumps(
                    {
                        "certfile": str(material.certfile),
                        "keyfile": str(material.keyfile),
                        "ca_certfile": str(material.ca_certfile) if material.ca_certfile else "",
                        "mode": material.mode,
                        "regenerated": material.regenerated,
                        "san_dns": list(material.san_dns),
                        "san_ips": list(material.san_ips),
                        "fingerprint_sha256": material.fingerprint_sha256,
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        if args.command == "probe":
            status_code, body = probe_https(
                args.url,
                cafile=Path(args.cafile) if args.cafile else None,
                timeout=args.timeout,
            )
            print(json.dumps({"status": status_code, "body": body}, ensure_ascii=False))
            return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(_cli())
