"""Şifre özetleme (scrypt) ve CSRF token üretimi."""

import hashlib
import hmac
import os
import secrets

# scrypt parametreleri: n=2**14, r=8, p=1 (yaklaşık 16 MB bellek kullanır).
_N, _R, _P, _DKLEN = 2**14, 8, 1, 32


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=_DKLEN)


def hash_password(password: str) -> str:
    """'salt$özet' biçiminde (ikisi de hex) döner. Her şifre için yeni rastgele salt."""
    salt = os.urandom(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex, hash_hex = stored.split("$")
    candidate = _scrypt(password, bytes.fromhex(salt_hex))
    # compare_digest: süreyi eşleşen bayt sayısına bağlı olmayan karşılaştırma.
    return hmac.compare_digest(candidate, bytes.fromhex(hash_hex))


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)
