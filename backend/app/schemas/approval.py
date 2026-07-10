from pydantic import BaseModel, Field


class ApprovalDefinitionCreateRequest(BaseModel):
    """Create one approval definition."""

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    biz_type: str = Field(alias="bizType", min_length=1, max_length=64)
    category: str = Field(min_length=1, max_length=64)
    description: str | None = None


class ApprovalDefinitionUpdateRequest(BaseModel):
    """Update one approval definition."""

    name: str = Field(min_length=1, max_length=128)
    category: str = Field(min_length=1, max_length=64)
    status: str = Field(default="DRAFT", max_length=32)
    description: str | None = None


class ApprovalDefinitionVersionCreateRequest(BaseModel):
    """Create a new draft approval version."""

    remark: str | None = None


class ApprovalDefinitionVersionSaveRequest(BaseModel):
    """Persist one approval DSL draft."""

    dsl_json: dict = Field(alias="dslJson")
    variables_schema: list[dict] = Field(default_factory=list, alias="variablesSchema")
    remark: str | None = None


class ApprovalDefinitionPublishRequest(BaseModel):
    """Publish one approval definition version."""

    remark: str | None = None


class ApprovalTriggerCreateRequest(BaseModel):
    """Create one approval trigger."""

    trigger_type: str = Field(alias="triggerType", min_length=1, max_length=32)
    trigger_action: str | None = Field(default=None, alias="triggerAction", max_length=64)
    trigger_status_from: str | None = Field(default=None, alias="triggerStatusFrom", max_length=32)
    trigger_status_to: str | None = Field(default=None, alias="triggerStatusTo", max_length=32)
    condition_group: dict | None = Field(default=None, alias="conditionGroup")
    enabled: bool = True
    sort: int = 0
    remark: str | None = None


class ApprovalTriggerUpdateRequest(ApprovalTriggerCreateRequest):
    """Update one approval trigger."""

    pass


class ApprovalTaskCommentRequest(BaseModel):
    """Carry one approval comment."""

    comment: str | None = None


class ApprovalInstanceCancelRequest(BaseModel):
    """Carry one approval instance cancellation reason."""

    comment: str = Field(min_length=1, max_length=500)


class ApprovalTaskBatchApproveRequest(BaseModel):
    """Carry one batch approval request."""

    task_ids: list[int] = Field(alias="taskIds", min_length=1)
    comment: str | None = None


class ApprovalTaskBatchRejectRequest(BaseModel):
    """Carry one batch rejection request."""

    task_ids: list[int] = Field(alias="taskIds", min_length=1)
    comment: str | None = None


class ApprovalTaskTransferRequest(BaseModel):
    """Transfer one task to a target user."""

    target_user_id: int = Field(alias="targetUserId")
    comment: str | None = None


class ApprovalBizSubmitRequest(BaseModel):
    """Submit one business record for approval."""

    definition_code: str | None = Field(default=None, alias="definitionCode", max_length=64)
    comment: str | None = None


class ApprovalFeishuCallbackRequest(BaseModel):
    """Accept normalized Feishu callback payload."""

    event_id: str | None = Field(default=None, alias="eventId")
    event_type: str | None = Field(default=None, alias="eventType")
    instance_code: str | None = Field(default=None, alias="instanceCode")
    task_key: str | None = Field(default=None, alias="taskKey")
    action: str | None = None
    operator_user_id: str | None = Field(default=None, alias="operatorUserId")
    comment: str | None = None
    payload: dict | None = None
