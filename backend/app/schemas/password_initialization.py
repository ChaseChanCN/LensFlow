"""One-time password initialization, never password replacement or account merge."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.sms_auth import ChallengeId, Code, SmsCodeResponse


class PasswordInitializationStatus(BaseModel):
    has_password: bool
    can_initialize: bool
    sms_available: bool
    masked_phone: str | None


class InitializationCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class InitializationCodeResponse(SmsCodeResponse):
    action_proof: str = Field(pattern=r"^[a-f0-9]{64}$")


class PasswordInitializationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge_id: ChallengeId
    code: Code = Field(repr=False)
    action_proof: Annotated[str, Field(strict=True, pattern=r"^[a-f0-9]{64}$", repr=False)]
    new_password: str = Field(strict=True, min_length=8, max_length=72, repr=False)
    confirm_password: str = Field(strict=True, min_length=8, max_length=72, repr=False)

    @field_validator("new_password", "confirm_password")
    @classmethod
    def bcrypt_input(cls, value: str) -> str:
        # bcrypt's limit is UTF-8 bytes, not Unicode code points. Never truncate.
        if "\0" in value or len(value.encode("utf-8")) > 72:
            raise ValueError("Password must contain no NUL and at most 72 UTF-8 bytes")
        return value

    @model_validator(mode="after")
    def matching_passwords(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords must match")
        return self


class PasswordInitializationResponse(BaseModel):
    initialized: Literal[True] = True
