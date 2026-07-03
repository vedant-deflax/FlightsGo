"""
Reusable FastAPI dependencies.

`get_current_user` is the core auth dependency: any route that requires
a logged-in user simply declares

    current_user: User = Depends(get_current_user)

and FastAPI handles extracting/validating the bearer token before the
route function ever runs.
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.utils.security import decode_access_token

# `tokenUrl` points Swagger UI's "Authorize" button at our login endpoint
# so the interactive docs can obtain and attach tokens automatically.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Resolve the currently authenticated user from a bearer JWT.

    Raises:
        HTTPException(401): if the token is missing/invalid/expired, or
                             if the encoded user no longer exists.
        HTTPException(403): if the user account has been deactivated.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception

    user_id: str | None = payload.get("sub")
    if user_id is None:
        raise credentials_exception

    user = db.get(User, user_id)
    if user is None:
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account",
        )

    return user


def get_current_admin_user(current_user: User = Depends(get_current_user)) -> User:
    """
    Authorization dependency for admin-only routes.

    Builds on top of `get_current_user` (so authentication is checked
    first), then additionally enforces that the user has admin
    privileges. Use this on routes like flight creation/update/deletion:

        @router.post("/flights")
        def create_flight(..., admin: User = Depends(get_current_admin_user)):
            ...
    """
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action requires administrator privileges.",
        )
    return current_user
