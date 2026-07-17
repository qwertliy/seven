from pydantic import BaseModel, Field


class StudentTodoCreateRequest(BaseModel):
    """Request body for creating one learner-side todo task from admin."""

    student_id: int = Field(alias="studentId", ge=1)
    order_id: int | None = Field(default=None, alias="orderId", ge=1)
    task_type: str = Field(alias="taskType", min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=2000)
    priority: str = Field(default="NORMAL", max_length=32)
    due_at: str | None = Field(default=None, alias="dueAt", max_length=64)
    source_module: str | None = Field(default=None, alias="sourceModule", max_length=64)
    source_biz_type: str | None = Field(default=None, alias="sourceBizType", max_length=64)
    source_biz_id: int | None = Field(default=None, alias="sourceBizId", ge=1)
    action_type: str | None = Field(default=None, alias="actionType", max_length=64)
    action_url: str | None = Field(default=None, alias="actionUrl", max_length=500)
    payload: dict | None = None
    remark: str | None = Field(default=None, max_length=1000)


class StudentTodoCancelRequest(BaseModel):
    """Request body for canceling one learner-side todo task."""

    reason: str | None = Field(default=None, max_length=1000)


class StudentTodoUrgeRequest(BaseModel):
    """Request body for urging one learner-side todo task."""

    content: str | None = Field(default=None, max_length=1000)


class StudentTodoSubmitRequest(BaseModel):
    """Request body for learner-side generic todo submission."""

    content: str | None = Field(default=None, max_length=1000)
    payload: dict | None = None


class StudentTodoConfirmRequest(BaseModel):
    """Request body for learner-side todo confirmation."""

    content: str | None = Field(default=None, max_length=1000)
    payload: dict | None = None

