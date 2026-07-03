"""
Auth service layer.

Contains the business logic for user registration and authentication.
Routers stay "thin" (HTTP concerns only) and delegate actual work here,
which keeps the logic reusable, unit-testable, and independent of the
web framework.
"""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.user import UserCreate
from app.utils.security import hash_password, verify_password


class AuthError(Exception):
    """Base exception for auth-related failures raised by the service layer.

    Routers catch this and translate it into the appropriate HTTP
    response, keeping HTTP status codes out of the service layer.
    """


class EmailAlreadyRegisteredError(AuthError):
    """Raised when attempting to register an email that already exists."""


class InvalidCredentialsError(AuthError):
    """Raised when login credentials don't match any active user."""


def register_user(db: Session, user_in: UserCreate) -> User:
    """
    Create a new user account.

    Raises:
        EmailAlreadyRegisteredError: if the email is already in use.
    """
    new_user = User(
        email=user_in.email.lower(),
        full_name=user_in.full_name,
        hashed_password=hash_password(user_in.password),
    )

    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:
        # Most likely the unique constraint on `email` was violated.
        # We roll back to keep the session usable and surface a clean
        # domain-level error instead of leaking a raw DB exception.
        db.rollback()
        raise EmailAlreadyRegisteredError(
            f"A user with email '{user_in.email}' is already registered."
        ) from None

    db.refresh(new_user)
    return new_user


def authenticate_user(db: Session, email: str, password: str) -> User:
    """
    Verify a user's credentials.

    Raises:
        InvalidCredentialsError: if the email doesn't exist, the password
            is wrong, or the account is inactive. We intentionally use a
            single generic error for all three cases to avoid leaking
            which part of the credentials was wrong (prevents user
            enumeration attacks).
    """
    user = db.query(User).filter(User.email == email.lower()).first()

    if user is None or not verify_password(password, user.hashed_password):
        raise InvalidCredentialsError("Incorrect email or password.")

    if not user.is_active:
        raise InvalidCredentialsError("Incorrect email or password.")

    return user
