"""AES-256-GCM envelope encryption with key versioning."""

from __future__ import annotations

import base64
import os
from typing import Tuple

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings


class CryptoError(ValueError):
    pass


def _decode_key(raw: str) -> bytes:
    if not raw:
        raise CryptoError("encryption key is not configured")
    try:
        key = base64.b64decode(raw, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise CryptoError("encryption key must be base64") from exc
    if len(key) != 32:
        raise CryptoError("encryption key must decode to 32 bytes")
    return key


def _key_for_version(version: int) -> bytes:
    settings = get_settings()
    mapping = {1: settings.encryption_key_v1, 2: settings.encryption_key_v2}
    material = mapping.get(version, "")
    return _decode_key(material)


def current_key_version() -> int:
    return int(get_settings().encryption_key_version)


def encrypt_secret(plaintext: str, version: int | None = None) -> str:
    if plaintext is None:
        raise CryptoError("plaintext required")
    ver = version or current_key_version()
    key = _key_for_version(ver)
    nonce = os.urandom(12)
    aes = AESGCM(key)
    ct = aes.encrypt(nonce, plaintext.encode("utf-8"), associated_data=f"v{ver}".encode())
    blob = base64.b64encode(nonce + ct).decode("ascii")
    return f"v{ver}:{blob}"


def decrypt_secret(token: str) -> str:
    if not token or ":" not in token:
        raise CryptoError("malformed ciphertext")
    prefix, blob = token.split(":", 1)
    if not prefix.startswith("v"):
        raise CryptoError("missing key version")
    try:
        ver = int(prefix[1:])
    except ValueError as exc:
        raise CryptoError("invalid key version") from exc
    raw = base64.b64decode(blob)
    if len(raw) < 13:
        raise CryptoError("ciphertext too short")
    nonce, ct = raw[:12], raw[12:]
    key = _key_for_version(ver)
    aes = AESGCM(key)
    pt = aes.decrypt(nonce, ct, associated_data=f"v{ver}".encode())
    return pt.decode("utf-8")


def rotate_secret(token: str) -> Tuple[str, int]:
    plaintext = decrypt_secret(token)
    new_ver = current_key_version()
    return encrypt_secret(plaintext, version=new_ver), new_ver
