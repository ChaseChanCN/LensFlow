"""Account-security inputs; none can select or elevate a role."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class EmailBindingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email", mode="after")
    @classmethod
    def normalize(cls, value: str) -> str:
        return value.casefold()


class EmailBindingVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge_id: str = Field(pattern=r"^[a-f0-9]{32}$", strict=True)
    code: str = Field(pattern=r"^[0-9]{6}$", strict=True)
    password: str = Field(min_length=1, max_length=128)


class EmailUnbindRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=128)


class EmailBindingStatus(BaseModel):
    email: str | None = None
    verified: bool = False
    verified_at: datetime | None = None
    delivery_available: bool = False


class EmailBindingChallengeResponse(BaseModel):
    challenge_id: str
    expires_in: int
    resend_after: int
    delivery_status: Literal["accepted", "mock"]
