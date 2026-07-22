from datetime import datetime

from pydantic import BaseModel, Field


class TrueExamTaskSaveRequest(BaseModel):
    """Create or update an independent true-exam task."""

    task_name: str = Field(alias="taskName", min_length=1, max_length=200)
    paper_id: int = Field(alias="paperId", gt=0)
    scope_name: str = Field(alias="scopeName", min_length=1, max_length=200)
    start_at: datetime | None = Field(default=None, alias="startAt")
    end_at: datetime | None = Field(default=None, alias="endAt")
    assigned_count: int = Field(default=0, alias="assignedCount", ge=0)
    submitted_count: int = Field(default=0, alias="submittedCount", ge=0)
    average_score: float | None = Field(default=None, alias="averageScore", ge=0, le=100)
    pass_rate: float | None = Field(default=None, alias="passRate", ge=0, le=100)
    status: str = Field(default="DRAFT", max_length=32)
    remark: str | None = Field(default=None, max_length=500)


class TrueExamTaskQuery(BaseModel):
    """Filter fields for the true-exam task list."""

    keyword: str | None = None
    paper_id: int | None = Field(default=None, alias="paperId")
    status: str | None = None
    scope_name: str | None = Field(default=None, alias="scopeName")
