"""Auth request/response schemas."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, model_validator


class UserRegisterRequest(BaseModel):
    model_config = {"extra": "forbid"}
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    role: Literal["client"] = "client"
    phone: str | None = Field(default=None, max_length=20)


class UserLoginRequest(BaseModel):
    model_config = {"extra": "forbid"}
    identifier: str | None = Field(default=None, min_length=3, max_length=255)
    email: EmailStr | None = None
    password: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def require_identifier(self):
        if bool(self.identifier) == bool(self.email):
            raise ValueError("提供手机号或邮箱作为登录标识")
        return self

    @property
    def login_identifier(self) -> str:
        return self.identifier or str(self.email)


class UserResponse(BaseModel):
    id: int
    email: str | None = None
    name: str
    role: str
    phone: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class AuthErrorResponse(BaseModel):
    code: str
    message: str
    detail: str | dict[str, Any]
