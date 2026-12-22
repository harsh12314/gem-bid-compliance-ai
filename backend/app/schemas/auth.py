from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr

UserRole = Literal["officer", "reviewer", "admin"]


class LoginRequest(BaseModel):
    """Credentials payload for POST /api/v1/auth/login."""

    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """Response payload for POST /api/v1/auth/login."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    role: UserRole


class UserResponse(BaseModel):
    """Response payload for GET /api/v1/auth/me."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    role: UserRole
    created_at: datetime
