"""Separate platform codes and limited-purpose, one-use account confirmation proofs."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

CONSENT_VERSION = "client-account-v1"
PlatformCode = Annotated[
    str,
    Field(strict=True, min_length=8, max_length=512, pattern=r"^[A-Za-z0-9_+/=-]+$", repr=False),
]
ProofToken = Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9_-]{43}$", repr=False)]


class WechatErrorResponse(BaseModel):
    code: str
    message: str
    detail: str | dict[str, Any]


class WechatPhoneLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone_code: PlatformCode = Field(description="getPhoneNumber callback code; not wx.login code")
    login_code: PlatformCode = Field(description="A separate, fresh wx.login code")

    @model_validator(mode="after")
    def separate_codes(self):
        if self.phone_code == self.login_code:
            raise ValueError("Two distinct platform credentials are required")
        return self


class WechatLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login_code: PlatformCode = Field(
        description="A fresh wx.login code; never a phone authorization code"
    )


class WechatConfirmationRequired(BaseModel):
    next_step: Literal["registration_required", "link_required"]
    proof_token: ProofToken
    expires_in: Literal[300] = 300
    consent_version: Literal["client-account-v1"] = CONSENT_VERSION


class WechatRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proof_token: ProofToken
    name: str | None = Field(default=None, strict=True, min_length=1, max_length=100)
    accept_terms: Literal[True]
    consent_version: Literal["client-account-v1"]

    @field_validator("name")
    @classmethod
    def meaningful_name(cls, value):
        if value is None:
            return None
        if not value.strip():
            raise ValueError("Name must not be blank")
        return value.strip()

    @field_validator("accept_terms", mode="before")
    @classmethod
    def explicit_consent(cls, value):
        if value is not True:
            raise ValueError("Explicit boolean consent required")
        return value


class WechatLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proof_token: ProofToken
    identifier: str | None = Field(default=None, strict=True, min_length=3, max_length=255, repr=False)
    email: EmailStr | None = Field(default=None, description="Legacy explicit-link compatibility only")
    password: str = Field(strict=True, min_length=1, max_length=128, repr=False)
    accept_link: Literal[True]
    consent_version: Literal["client-account-v1"]

    @model_validator(mode="after")
    def one_account_identifier(self):
        if (self.identifier is None) == (self.email is None):
            raise ValueError("Provide exactly one account identifier")
        if self.identifier is not None and not self.identifier.strip():
            raise ValueError("Account identifier must not be blank")
        return self

    @field_validator("accept_link", mode="before")
    @classmethod
    def explicit_link(cls, value):
        if value is not True:
            raise ValueError("Explicit boolean consent required")
        return value


class WechatBindRequest(BaseModel):
    """Explicit existing-session binding, including SMS-only accounts without passwords."""

    model_config = ConfigDict(extra="forbid")
    proof_token: ProofToken
    accept_link: Literal[True]
    consent_version: Literal["client-account-v1"]

    @field_validator("accept_link", mode="before")
    @classmethod
    def explicit_link(cls, value):
        if value is not True:
            raise ValueError("Explicit boolean confirmation required")
        return value
