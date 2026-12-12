"""Retouch schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

RETOUCH_REVIEW_TASK_LIMIT = 100


class RetouchVersionRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: StrictInt = Field(gt=0, le=2**31 - 1)
    version_id: StrictInt = Field(gt=0, le=2**31 - 1)


class RetouchConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_versions: list[RetouchVersionRef] = Field(
        min_length=1, max_length=RETOUCH_REVIEW_TASK_LIMIT
    )

    @model_validator(mode="after")
    def unique_tasks(self):
        if len({v.task_id for v in self.expected_versions}) != len(self.expected_versions):
            raise ValueError("Duplicate task")
        return self


class ReviewDecision(RetouchConfirmationRequest):
    action: Literal["confirm", "feedback"]
    task_id: StrictInt | None = Field(default=None, gt=0, le=2**31 - 1)
    content: str | None = Field(default=None, min_length=1, max_length=2000)

    @model_validator(mode="after")
    def precise(self):
        if self.action == "feedback" and (
            self.task_id is None or not self.content or not self.content.strip()
        ):
            raise ValueError("Feedback requires a task and content")
        if self.action == "confirm" and {"task_id", "content"} & self.model_fields_set:
            raise ValueError("Confirmation cannot contain feedback fields")
        return self


class RetouchTaskResponse(BaseModel):
    id: int
    order_id: int
    photo_id: int
    status: str
    due_date: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class RetouchVersionResponse(BaseModel):
    id: int
    retouch_task_id: int
    storage_key: str
    version_no: int
    uploaded_at: datetime

    model_config = {"from_attributes": True}


class RetouchFeedbackCreateRequest(RetouchConfirmationRequest):
    content: str = Field(min_length=1, max_length=2000)
    expected_versions: list[RetouchVersionRef] = Field(
        default_factory=list, min_length=1, max_length=RETOUCH_REVIEW_TASK_LIMIT
    )

    @model_validator(mode="after")
    def nonblank_content(self):
        if not self.content.strip():
            raise ValueError("Feedback content cannot be blank")
        return self


class RetouchFeedbackResponse(BaseModel):
    id: int
    retouch_task_id: int
    version_id: int | None = None
    content: str
    author_id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class RetouchTaskStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["pending", "in_progress", "preview_uploaded", "confirmed", "rejected"]
