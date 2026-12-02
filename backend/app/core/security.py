import uuid
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

_password_hash = PasswordHash.recommended()  # Argon2id

# Pre-computed hash used to keep login timing constant when the email does not exist.
_DUMMY_HASH = _password_hash.hash("nexora-timing-equalizer")


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        _password_hash.verify(password, _DUMMY_HASH)
        return False
    return _password_hash.verify(password, password_hash)


class InvalidToken(Exception):
    pass


def create_access_token(*, user_id: uuid.UUID, tenant_id: uuid.UUID) -> tuple[str, int]:
    settings = get_settings()
    ttl = timedelta(minutes=settings.access_token_ttl_minutes)
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "tid": str(tenant_id),
        "iat": now,
        "exp": now + ttl,
        "type": "access",
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, int(ttl.total_seconds())


def decode_access_token(token: str) -> tuple[uuid.UUID, uuid.UUID]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "tid", "exp", "type"]},
        )
        if payload["type"] != "access":
            raise InvalidToken("Wrong token type")
        return uuid.UUID(payload["sub"]), uuid.UUID(payload["tid"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise InvalidToken(str(exc)) from exc


VISITOR_TOKEN_TTL = timedelta(days=30)


def create_visitor_token(
    *, identity_id: uuid.UUID, tenant_id: uuid.UUID, widget_id: uuid.UUID
) -> str:
    """Anonymous WebChat session: grants access to one visitor identity, nothing else."""
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(identity_id),
        "tid": str(tenant_id),
        "wid": str(widget_id),
        "iat": now,
        "exp": now + VISITOR_TOKEN_TTL,
        "type": "visitor",
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_visitor_token(token: str) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """Returns (identity_id, tenant_id, widget_id). Staff tokens are rejected, and vice versa."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "tid", "wid", "exp", "type"]},
        )
        if payload["type"] != "visitor":
            raise InvalidToken("Wrong token type")
        return uuid.UUID(payload["sub"]), uuid.UUID(payload["tid"]), uuid.UUID(payload["wid"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise InvalidToken(str(exc)) from exc
