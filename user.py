"""
Pydantic schemas for the User domain.

These define the request/response "contracts" for the API and are kept
separate from the SQLAlchemy models (app/models/user.py) so that the
database schema and the public API shape can evolve independently.

Naming convention:
    - `*Create`   -> input schema for creating a resource
    - `*Login`    -> input schema for authentication
    - `*Response` / `*Out` -> output schema returned to clients
    - `*Base`     -> shared fields reused across schemas
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserBase(BaseModel):
    """Fields shared between create and response schemas."""

    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)


class UserCreate(UserBase):
    """Payload for POST /auth/register."""

    # min_length=8 enforces a basic password strength floor at the API
    # boundary; stronger policy (complexity rules) can be layered in the
    # service layer later if desired.
    password: str = Field(min_length=8, max_length=128)


class UserLogin(BaseModel):
    """Payload for POST /auth/login."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserResponse(UserBase):
    """
    Public-facing representation of a user.

    Notably excludes `hashed_password` - this schema defines exactly
    what is safe to return to API clients.
    """

    id: str
    is_active: bool
    is_admin: bool
    created_at: datetime

    # Allows Pydantic to build this schema directly from a SQLAlchemy
    # ORM instance (i.e. UserResponse.model_validate(user_orm_obj)).
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    """Response schema returned after successful login/registration."""

    access_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    """
    Shape of the data encoded inside the JWT.

    `sub` (subject) holds the user's ID, following standard JWT claim
    naming conventions. `exp` is the standard expiry claim.
    """

    sub: str | None = None
    exp: int | None = None
