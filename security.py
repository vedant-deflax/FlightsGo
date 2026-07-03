"""
Security utilities.

Encapsulates all password hashing and JWT encoding/decoding logic in
one place. Nothing outside this module should touch `jose` or `passlib`
directly - this keeps the crypto/security surface area small and easy
to audit.
"""

from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import settings

# bcrypt is the industry-standard choice for password hashing: it's
# slow-by-design (resists brute force) and includes a built-in salt.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password for storage."""
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check a plain-text password against its stored bcrypt hash."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    subject: str, expires_delta: timedelta | None = None
) -> str:
    """
    Create a signed JWT access token.

    Args:
        subject: The value to embed in the `sub` claim - here, the user's
                 ID. This is what we look up on subsequent requests to
                 identify the authenticated user.
        expires_delta: Optional override for token lifetime; defaults to
                 `ACCESS_TOKEN_EXPIRE_MINUTES` from settings.

    Returns:
        The encoded JWT as a string.
    """
    expire = datetime.now(timezone.utc) + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    to_encode: dict[str, Any] = {"sub": subject, "exp": expire}

    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any] | None:
    """
    Decode and validate a JWT.

    Returns the decoded payload dict if the token is valid and not
    expired, or `None` if decoding/validation fails for any reason
    (invalid signature, malformed token, expired, etc.).

    Callers should treat `None` as "unauthenticated" and respond with
    a 401, rather than exposing the underlying JWT error details.
    """
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        return payload
    except JWTError:
        return None
