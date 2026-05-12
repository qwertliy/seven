from pydantic import BaseModel, Field


class ReminderTaskCreateRequest(BaseModel):
    """Request body for creating one generic reminder task."""

    biz_type: str = Field(alias="bizType", min_length=1, max_length=64)
    biz_id: int = Field(alias="bizId", ge=1)
    biz_title: str | None = Field(default=None, alias="bizTitle", max_length=255)
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=1000)
    reminder_time: str = Field(alias="reminderTime", min_length=1, max_length=64)
    receiver_id: int | None = Field(default=None, alias="receiverId")
    schedule_types: list[str] = Field(default_factory=list, alias="scheduleTypes")
    source_module: str | None = Field(default=None, alias="sourceModule", max_length=64)


class ReminderTaskUpdateRequest(BaseModel):
    """Request body for updating one generic reminder task."""

    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=1000)
    reminder_time: str = Field(alias="reminderTime", min_length=1, max_length=64)
    receiver_id: int | None = Field(default=None, alias="receiverId")
    schedule_types: list[str] = Field(default_factory=list, alias="scheduleTypes")


class ReminderTaskCancelRequest(BaseModel):
    """Request body for canceling one generic reminder task."""

    reason: str | None = Field(default=None, max_length=1000)
