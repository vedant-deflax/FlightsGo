"""
Auth router.

Exposes:
    POST /api/v1/auth/register  - create a new user account
    POST /api/v1/auth/login     - authenticate and receive a JWT
    GET  /api/v1/auth/me        - fetch the currently authenticated user

Routes are intentionally thin: they translate HTTP <-> domain objects
and delegate all real logic to `app.services.auth_service`.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.user import Token, UserCreate, UserResponse
from app.services import auth_service
from app.utils.dependencies import get_current_user
from app.utils.security import create_access_token

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
)
def register(user_in: UserCreate, db: Session = Depends(get_db)) -> User:
    """Create a new user account and return the public user profile."""
    try:
        user = auth_service.register_user(db, user_in)
    except auth_service.EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc

    return user


@router.post(
    "/login",
    response_model=Token,
    summary="Authenticate and obtain a JWT access token",
)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> Token:
    """
    Authenticate a user and issue a JWT access token.

    Uses the standard OAuth2 "password" flow request form (fields:
    `username`, `password`) so this endpoint works out-of-the-box with
    Swagger UI's "Authorize" button and any standard OAuth2 client.
    Note: `username` is used to carry the user's email address.
    """
    try:
        user = auth_service.authenticate_user(
            db, email=form_data.username, password=form_data.password
        )
    except auth_service.InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    access_token = create_access_token(subject=user.id)
    return Token(access_token=access_token)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the currently authenticated user's profile",
)
def read_current_user(current_user: User = Depends(get_current_user)) -> User:
    """Return the profile of the user identified by the bearer token."""
    return current_user
