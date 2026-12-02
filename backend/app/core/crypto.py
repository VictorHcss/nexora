"""Symmetric encryption for secrets stored in the database (provider tokens, webhook secrets).

Fernet = AES-128-CBC + HMAC-SHA256 with a random IV, so equal plaintexts encrypt differently
and tampering is detected. The key lives only in the environment (`ENCRYPTION_KEY`).
"""

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class DecryptionError(RuntimeError):
    pass


@lru_cache
def _fernet() -> Fernet:
    return Fernet(get_settings().encryption_key.encode())


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise DecryptionError("Could not decrypt secret (wrong ENCRYPTION_KEY?)") from exc


def mask(secret: str, visible: int = 4) -> str:
    """`sk_live_abc123xyz` -> `sk_live_…3xyz`, for display without leaking the value."""
    prefix = secret.split("_")
    head = "_".join(prefix[:2]) + "_" if len(prefix) > 2 else ""
    return f"{head}…{secret[-visible:]}" if len(secret) > visible else "…"
