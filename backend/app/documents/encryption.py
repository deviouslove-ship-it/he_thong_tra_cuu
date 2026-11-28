"""Application-level AES-256-GCM envelope encryption for immutable document storage."""

from __future__ import annotations

import base64
import ctypes
import hashlib
import importlib
import os
import struct
import sys
from dataclasses import dataclass
from typing import Any, Protocol

ENVELOPE_MAGIC = b"EVENC1\x00\x01"
AES_KEY_LEN = 32
GCM_NONCE_LEN = 12
GCM_TAG_LEN = 16
_HEADER_STRUCT = struct.Struct(">HH")
_DEFAULT_KEY_ID = "local-kek-v1"

_CryptAESGCM: Any = None
try:  # Prefer cryptography when available, e.g. on Linux deployments.
    _aead_mod = importlib.import_module("cryptography.hazmat.primitives.ciphers.aead")
    _CryptAESGCM = getattr(_aead_mod, "AESGCM", None)
except ImportError:  # pragma: no cover - exercised on Windows runtime without cryptography
    _CryptAESGCM = None


class EnvelopeEncryptionError(ValueError):
    """Raised when an encrypted envelope or KEK cannot be decrypted/validated."""


class KeyProvider(Protocol):
    key_id: str

    def wrap_dek(self, dek: bytes, *, aad: bytes = b"") -> bytes: ...

    def unwrap_dek(self, key_id: str, wrapped: bytes, *, aad: bytes = b"") -> bytes: ...


@dataclass(frozen=True)
class EnvelopeMetadata:
    enc_version: int
    key_id: str
    wrapped_dek: bytes
    nonce: bytes


if sys.platform == "win32":
    from ctypes import wintypes

    _bcrypt = ctypes.WinDLL("bcrypt.dll")
    _BCRYPT_CHAIN_MODE_GCM = "ChainingModeGCM".encode("utf-16-le") + b"\x00\x00"
    _BCRYPT_CHAINING_MODE = "ChainingMode".encode("utf-16-le") + b"\x00\x00"
    _BCRYPT_OBJECT_LENGTH = "ObjectLength".encode("utf-16-le") + b"\x00\x00"
    _BCRYPT_AES_ALGORITHM = "AES".encode("utf-16-le") + b"\x00\x00"

    class _BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.ULONG),
            ("dwInfoVersion", wintypes.ULONG),
            ("pbNonce", ctypes.POINTER(ctypes.c_ubyte)),
            ("cbNonce", wintypes.ULONG),
            ("pbAuthData", ctypes.POINTER(ctypes.c_ubyte)),
            ("cbAuthData", wintypes.ULONG),
            ("pbTag", ctypes.POINTER(ctypes.c_ubyte)),
            ("cbTag", wintypes.ULONG),
            ("pbMacContext", ctypes.POINTER(ctypes.c_ubyte)),
            ("cbMacContext", wintypes.ULONG),
            ("cbAAD", wintypes.ULONG),
            ("cbData", ctypes.c_ulonglong),
            ("dwFlags", wintypes.ULONG),
        ]

    _bcrypt.BCryptOpenAlgorithmProvider.argtypes = [
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_wchar_p,
        ctypes.c_wchar_p,
        wintypes.ULONG,
    ]
    _bcrypt.BCryptOpenAlgorithmProvider.restype = ctypes.c_long
    _bcrypt.BCryptCloseAlgorithmProvider.argtypes = [ctypes.c_void_p, wintypes.ULONG]
    _bcrypt.BCryptCloseAlgorithmProvider.restype = ctypes.c_long
    _bcrypt.BCryptGetProperty.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.POINTER(wintypes.ULONG),
        wintypes.ULONG,
    ]
    _bcrypt.BCryptGetProperty.restype = ctypes.c_long
    _bcrypt.BCryptSetProperty.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.ULONG,
        wintypes.ULONG,
    ]
    _bcrypt.BCryptSetProperty.restype = ctypes.c_long
    _bcrypt.BCryptGenerateSymmetricKey.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.c_void_p,
        wintypes.ULONG,
        wintypes.ULONG,
    ]
    _bcrypt.BCryptGenerateSymmetricKey.restype = ctypes.c_long
    _bcrypt.BCryptDestroyKey.argtypes = [ctypes.c_void_p]
    _bcrypt.BCryptDestroyKey.restype = ctypes.c_long
    _bcrypt.BCryptEncrypt.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.POINTER(wintypes.ULONG),
        wintypes.ULONG,
    ]
    _bcrypt.BCryptEncrypt.restype = ctypes.c_long
    _bcrypt.BCryptDecrypt.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.POINTER(wintypes.ULONG),
        wintypes.ULONG,
    ]
    _bcrypt.BCryptDecrypt.restype = ctypes.c_long


def _ubyte_ptr(buf: bytes) -> tuple[Any, Any]:
    if not buf:
        return None, None
    arr = (ctypes.c_ubyte * len(buf)).from_buffer_copy(buf)
    return arr, ctypes.cast(arr, ctypes.POINTER(ctypes.c_ubyte))


def _win_cng_gcm(
    key: bytes,
    nonce: bytes,
    data: bytes,
    aad: bytes,
    *,
    encrypt: bool,
    tag: bytes | None = None,
) -> tuple[bytes, bytes]:
    alg = ctypes.c_void_p()
    status = _bcrypt.BCryptOpenAlgorithmProvider(ctypes.byref(alg), "AES", None, 0)
    if status != 0:
        raise EnvelopeEncryptionError("CNG_OPEN_FAILED")
    hkey = ctypes.c_void_p()
    try:
        prop_name = ctypes.create_string_buffer(_BCRYPT_CHAINING_MODE)
        prop_val = ctypes.create_string_buffer(_BCRYPT_CHAIN_MODE_GCM)
        if (
            _bcrypt.BCryptSetProperty(
                alg, prop_name, prop_val, len(_BCRYPT_CHAIN_MODE_GCM) - 2, 0
            )
            != 0
        ):
            raise EnvelopeEncryptionError("CNG_MODE_FAILED")

        obj_len = wintypes.ULONG(0)
        cb_result = wintypes.ULONG(0)
        obj_prop = ctypes.create_string_buffer(_BCRYPT_OBJECT_LENGTH)
        if (
            _bcrypt.BCryptGetProperty(
                alg,
                obj_prop,
                ctypes.byref(obj_len),
                ctypes.sizeof(obj_len),
                ctypes.byref(cb_result),
                0,
            )
            != 0
        ):
            raise EnvelopeEncryptionError("CNG_OBJLEN_FAILED")

        key_obj = (ctypes.c_ubyte * obj_len.value)()
        _key_arr, key_ptr = _ubyte_ptr(key)
        if (
            _bcrypt.BCryptGenerateSymmetricKey(
                alg, ctypes.byref(hkey), key_obj, obj_len.value, key_ptr, len(key), 0
            )
            != 0
        ):
            raise EnvelopeEncryptionError("CNG_KEY_FAILED")

        _nonce_arr, nonce_ptr = _ubyte_ptr(nonce)
        _aad_arr, aad_ptr = _ubyte_ptr(aad)
        if encrypt:
            tag_arr = (ctypes.c_ubyte * GCM_TAG_LEN)()
        else:
            if tag is None or len(tag) != GCM_TAG_LEN:
                raise EnvelopeEncryptionError("INVALID_GCM_TAG")
            tag_arr = (ctypes.c_ubyte * GCM_TAG_LEN).from_buffer_copy(tag)
        tag_ptr = ctypes.cast(tag_arr, ctypes.POINTER(ctypes.c_ubyte))

        auth_info = _BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO()
        auth_info.cbSize = ctypes.sizeof(_BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO)
        auth_info.dwInfoVersion = 1
        auth_info.pbNonce = nonce_ptr
        auth_info.cbNonce = len(nonce)
        auth_info.pbAuthData = aad_ptr
        auth_info.cbAuthData = len(aad)
        auth_info.pbTag = tag_ptr
        auth_info.cbTag = GCM_TAG_LEN

        _in_arr, in_ptr = _ubyte_ptr(data)
        out_arr = (ctypes.c_ubyte * max(len(data), 1))()
        out_len = wintypes.ULONG(0)

        fn = _bcrypt.BCryptEncrypt if encrypt else _bcrypt.BCryptDecrypt
        res = fn(
            hkey,
            in_ptr,
            len(data),
            ctypes.byref(auth_info),
            None,
            0,
            out_arr,
            len(data),
            ctypes.byref(out_len),
            0,
        )
        if res != 0:
            raise EnvelopeEncryptionError("DECRYPT_FAILED" if not encrypt else "ENCRYPT_FAILED")
        return bytes(out_arr[: out_len.value]), bytes(tag_arr)
    finally:
        if hkey.value:
            _bcrypt.BCryptDestroyKey(hkey)
        if alg.value:
            _bcrypt.BCryptCloseAlgorithmProvider(alg, 0)


def aes256_gcm_encrypt(key: bytes, nonce: bytes, plaintext: bytes, aad: bytes = b"") -> bytes:
    """Return ciphertext || 16-byte authentication tag."""
    if len(key) != AES_KEY_LEN or len(nonce) != GCM_NONCE_LEN:
        raise EnvelopeEncryptionError("INVALID_AES_PARAMS")
    if _CryptAESGCM is not None:
        return bytes(_CryptAESGCM(key).encrypt(nonce, plaintext, aad or None))
    if sys.platform != "win32":  # pragma: no cover
        raise EnvelopeEncryptionError("AES_GCM_BACKEND_UNAVAILABLE")
    ct, tag = _win_cng_gcm(key, nonce, plaintext, aad, encrypt=True)
    return ct + tag


def aes256_gcm_decrypt(
    key: bytes, nonce: bytes, ciphertext_and_tag: bytes, aad: bytes = b""
) -> bytes:
    """Verify tag and return plaintext."""
    if len(key) != AES_KEY_LEN or len(nonce) != GCM_NONCE_LEN:
        raise EnvelopeEncryptionError("INVALID_AES_PARAMS")
    if len(ciphertext_and_tag) < GCM_TAG_LEN:
        raise EnvelopeEncryptionError("INVALID_GCM_PAYLOAD")
    if _CryptAESGCM is not None:
        try:
            return bytes(_CryptAESGCM(key).decrypt(nonce, ciphertext_and_tag, aad or None))
        except Exception as exc:  # noqa: BLE001
            raise EnvelopeEncryptionError("DECRYPT_FAILED") from exc
    if sys.platform != "win32":  # pragma: no cover
        raise EnvelopeEncryptionError("AES_GCM_BACKEND_UNAVAILABLE")
    ct = ciphertext_and_tag[:-GCM_TAG_LEN]
    tag = ciphertext_and_tag[-GCM_TAG_LEN:]
    plaintext, _ = _win_cng_gcm(key, nonce, ct, aad, encrypt=False, tag=tag)
    return plaintext


class LocalEnvelopeKeyProvider:
    """KEK provider wrapping per-document DEKs via AES-256-GCM."""

    def __init__(self, kek: bytes, *, key_id: str = _DEFAULT_KEY_ID) -> None:
        if len(kek) != AES_KEY_LEN:
            raise EnvelopeEncryptionError("INVALID_KEK_LENGTH")
        cleaned = key_id.strip()
        if not cleaned:
            raise EnvelopeEncryptionError("INVALID_KEY_ID")
        self.key_id = cleaned
        self._kek = kek

    @classmethod
    def from_secret(cls, secret: str, *, key_id: str = _DEFAULT_KEY_ID) -> LocalEnvelopeKeyProvider:
        raw = secret.strip()
        if not raw:
            raise EnvelopeEncryptionError("EMPTY_KEK_SECRET")
        if raw.startswith("hex:"):
            kek = bytes.fromhex(raw[4:].strip())
        elif raw.startswith("base64:"):
            kek = base64.b64decode(raw[7:].strip(), validate=True)
        else:
            kek = hashlib.sha256(b"evidence-rag-kek-v1:" + raw.encode("utf-8")).digest()
        return cls(kek, key_id=key_id)

    def wrap_dek(self, dek: bytes, *, aad: bytes = b"") -> bytes:
        nonce = os.urandom(GCM_NONCE_LEN)
        wrap_aad = b"dek:" + self.key_id.encode("utf-8") + aad
        ct_tag = aes256_gcm_encrypt(self._kek, nonce, dek, wrap_aad)
        return nonce + ct_tag

    def unwrap_dek(self, key_id: str, wrapped: bytes, *, aad: bytes = b"") -> bytes:
        if key_id != self.key_id:
            raise EnvelopeEncryptionError("UNKNOWN_KEY_ID")
        if len(wrapped) < GCM_NONCE_LEN + GCM_TAG_LEN:
            raise EnvelopeEncryptionError("INVALID_WRAPPED_DEK")
        nonce = wrapped[:GCM_NONCE_LEN]
        ct_tag = wrapped[GCM_NONCE_LEN:]
        wrap_aad = b"dek:" + key_id.encode("utf-8") + aad
        return aes256_gcm_decrypt(self._kek, nonce, ct_tag, wrap_aad)


def is_encrypted_envelope(data: bytes) -> bool:
    return data.startswith(ENVELOPE_MAGIC)


def encrypt_envelope(
    plaintext: bytes,
    provider: KeyProvider,
    *,
    aad: bytes = b"",
) -> tuple[bytes, EnvelopeMetadata]:
    """Encrypt bytes with a fresh per-object 256-bit DEK and return (blob, metadata)."""
    dek = os.urandom(AES_KEY_LEN)
    nonce = os.urandom(GCM_NONCE_LEN)
    ct_tag = aes256_gcm_encrypt(dek, nonce, plaintext, aad)
    wrapped_dek = provider.wrap_dek(dek, aad=aad)
    key_id_bytes = provider.key_id.encode("utf-8")
    blob = (
        ENVELOPE_MAGIC
        + _HEADER_STRUCT.pack(len(key_id_bytes), len(wrapped_dek))
        + key_id_bytes
        + wrapped_dek
        + nonce
        + ct_tag
    )
    meta = EnvelopeMetadata(
        enc_version=1,
        key_id=provider.key_id,
        wrapped_dek=wrapped_dek,
        nonce=nonce,
    )
    return blob, meta


def decrypt_envelope(
    blob: bytes,
    provider: KeyProvider | None,
    *,
    aad: bytes = b"",
) -> bytes:
    """Decrypt an ``EVENC1`` envelope blob using ``provider``."""
    if not is_encrypted_envelope(blob):
        raise EnvelopeEncryptionError("NOT_AN_ENVELOPE")
    if provider is None:
        raise EnvelopeEncryptionError("DOCUMENT_KEY_UNAVAILABLE")
    offset = len(ENVELOPE_MAGIC)
    if len(blob) < offset + _HEADER_STRUCT.size + GCM_NONCE_LEN + GCM_TAG_LEN:
        raise EnvelopeEncryptionError("CORRUPT_ENVELOPE_HEADER")
    key_id_len, wrapped_len = _HEADER_STRUCT.unpack_from(blob, offset)
    offset += _HEADER_STRUCT.size
    header_end = offset + key_id_len + wrapped_len + GCM_NONCE_LEN
    if len(blob) < header_end + GCM_TAG_LEN:
        raise EnvelopeEncryptionError("CORRUPT_ENVELOPE_BODY")
    try:
        key_id = blob[offset : offset + key_id_len].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise EnvelopeEncryptionError("CORRUPT_ENVELOPE_KEY_ID") from exc
    offset += key_id_len
    wrapped_dek = blob[offset : offset + wrapped_len]
    offset += wrapped_len
    nonce = blob[offset : offset + GCM_NONCE_LEN]
    ct_tag = blob[offset + GCM_NONCE_LEN :]
    dek = provider.unwrap_dek(key_id, wrapped_dek, aad=aad)
    return aes256_gcm_decrypt(dek, nonce, ct_tag, aad)


def configured_key_provider(
    settings: Any = None,
    *,
    secret: str | None = None,
    enabled: bool | None = None,
) -> LocalEnvelopeKeyProvider | None:
    """Build LocalEnvelopeKeyProvider when encryption is enabled and a KEK secret is set."""
    is_enabled = (
        enabled
        if enabled is not None
        else (
            bool(settings.document_encryption_enabled)
            if settings is not None
            else os.getenv("EVIDENCE_DOCUMENT_ENCRYPTION_ENABLED", "true")
            .strip()
            .lower()
            not in {"0", "false", "no"}
        )
    )
    if not is_enabled:
        return None
    raw_secret = (
        secret
        if secret is not None
        else (
            settings.document_kek_secret
            if settings is not None
            else os.getenv("EVIDENCE_DOCUMENT_KEK") or None
        )
    )
    if not raw_secret:
        return None
    return LocalEnvelopeKeyProvider.from_secret(raw_secret)
