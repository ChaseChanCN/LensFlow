from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.image_edit import AnyEditParameters


class RetryRendition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: Annotated[int, Field(strict=True, ge=1, le=2147483646)]
    expected_source_sha256: Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]


class SaveRendition(RetryRendition):
    model_config = ConfigDict(extra="forbid")
    request_id: Annotated[
        str,
        Field(
            strict=True,
            pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
        ),
    ]


class RenditionResponse(BaseModel):
    id: int
    order_id: int
    photo_id: int
    version_no: int
    draft_revision: int
    parameters: AnyEditParameters
    source_sha256: str
    state: Literal["queued", "generating", "storing", "ready", "failed"]
    sha256: str | None
    size_bytes: int | None
    width: int | None
    height: int | None
    mime: str
    failure_code: str | None
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def utc(cls, value):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
