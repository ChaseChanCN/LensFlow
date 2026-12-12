"""Shared B2B2C contract. No caller-controlled global or founder privileges."""

import unicodedata
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from app.schemas.auth import UserResponse
from app.schemas.sms_auth import SmsLoginRequest

CompanyStatus = Literal["pending", "approved", "rejected", "suspended"]
MemberRole = Literal["company_admin", "photographer", "staff"]
MemberStatus = Literal["pending", "active", "rejected", "disabled"]
Identifier = int


class CompanyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    contact_phone: str | None = Field(default=None, max_length=20, pattern=r"^[+0-9 ()-]{5,20}$")

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = " ".join(unicodedata.normalize("NFKC", value).split())
        if not 2 <= len(value) <= 100:
            raise ValueError("公司名称须为2–100个字符")
        return value


class BusinessRegister(SmsLoginRequest):
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)
    mode: Literal["create", "join"]
    company: CompanyCreate | None = None
    company_id: int | None = Field(default=None, gt=0, le=2**31 - 1)

    @model_validator(mode="after")
    def company_choice(self):
        if self.mode == "create" and (self.company is None or self.company_id is not None):
            raise ValueError("创建公司需要company，不接受company_id")
        if self.mode == "join" and (self.company_id is None or self.company is not None):
            raise ValueError("加入公司需要company_id，不接受company")
        if not self.name.strip():
            raise ValueError("姓名不能为空")
        return self


class JoinCompany(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company_id: int = Field(gt=0, le=2**31 - 1)


class CompanyPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None = None
    contact_phone: str | None = None


class CompanyResponse(CompanyPublic):
    status: CompanyStatus
    founder_user_id: int
    reviewed_by: int | None = None
    reviewed_at: datetime | None = None
    review_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class MemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    company_id: int
    user_id: int
    role: MemberRole
    status: MemberStatus
    is_photographer: bool
    is_bookable: bool
    name: str
    created_at: datetime
    approved_at: datetime | None = None


class BusinessSession(BaseModel):
    user: UserResponse
    company: CompanyResponse | None = None
    membership: MemberResponse | None = None
    legacy_access_available: bool = False


class ReviewCompany(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["approved", "rejected", "suspended"]
    expected_status: CompanyStatus
    reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def rejection_reason(self):
        if self.status == "rejected" and not (self.reason or "").strip():
            raise ValueError("拒绝申请须填写原因")
        return self


class ReviewMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["active", "rejected", "disabled"]
    role: Literal["photographer", "staff"]
    is_bookable: bool = False

    @model_validator(mode="after")
    def bookable_role(self):
        if self.is_bookable and (self.role != "photographer" or self.status != "active"):
            raise ValueError("仅启用的摄影师可预约")
        return self


class PhotographerPublic(BaseModel):
    id: int
    name: str


class UpdateBookability(BaseModel):
    """Availability only; never changes a member's identity or activation."""

    model_config = ConfigDict(extra="forbid")
    is_bookable: StrictBool


class UpdatePhotographerCapability(BaseModel):
    """A manager can opt into photography without replacing the management role."""

    model_config = ConfigDict(extra="forbid")
    is_photographer: StrictBool
