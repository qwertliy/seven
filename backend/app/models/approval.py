from sqlalchemy import Boolean, ForeignKey, Integer, JSON, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import String

from app.db.base import AuditMixin, Base


class ApprovalDefinition(AuditMixin, Base):
    """Store one approval scenario definition."""

    __tablename__ = "approval_definitions"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    biz_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    current_version_id: Mapped[int | None] = mapped_column(Integer)
    feishu_approval_code: Mapped[str | None] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ApprovalDefinitionVersion(AuditMixin, Base):
    """Store one versioned approval DSL."""

    __tablename__ = "approval_definition_versions"
    __table_args__ = (
        UniqueConstraint("definition_id", "version_no", name="uq_approval_definition_versions_definition_version"),
    )

    definition_id: Mapped[int] = mapped_column(ForeignKey("approval_definitions.id"), index=True, nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    dsl_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    variables_schema: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    published_at: Mapped[str | None] = mapped_column(String(64))
    published_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ApprovalTrigger(AuditMixin, Base):
    """Store auto/manual approval trigger rules."""

    __tablename__ = "approval_triggers"

    definition_id: Mapped[int] = mapped_column(ForeignKey("approval_definitions.id"), index=True, nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger_action: Mapped[str | None] = mapped_column(String(64))
    trigger_status_from: Mapped[str | None] = mapped_column(String(32))
    trigger_status_to: Mapped[str | None] = mapped_column(String(32))
    condition_group: Mapped[dict | None] = mapped_column(JSON)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ApprovalInstance(AuditMixin, Base):
    """Store one approval runtime instance."""

    __tablename__ = "approval_instances"

    instance_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    definition_id: Mapped[int] = mapped_column(ForeignKey("approval_definitions.id"), index=True, nullable=False)
    version_id: Mapped[int] = mapped_column(
        ForeignKey("approval_definition_versions.id"),
        index=True,
        nullable=False,
    )
    biz_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    biz_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    biz_code: Mapped[str | None] = mapped_column(String(128))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="RUNNING", nullable=False)
    current_node_key: Mapped[str | None] = mapped_column(String(64))
    current_node_name: Mapped[str | None] = mapped_column(String(128))
    applicant_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    applicant_department_id: Mapped[int | None] = mapped_column(Integer)
    submit_source: Mapped[str] = mapped_column(String(32), nullable=False)
    snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    variables_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    latest_action: Mapped[str | None] = mapped_column(String(32))
    latest_action_at: Mapped[str | None] = mapped_column(String(64))
    feishu_approval_code: Mapped[str | None] = mapped_column(String(128))
    feishu_instance_code: Mapped[str | None] = mapped_column(String(128), index=True)
    feishu_instance_link: Mapped[str | None] = mapped_column(String(512))
    submitted_at: Mapped[str | None] = mapped_column(String(64))
    finished_at: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ApprovalTask(AuditMixin, Base):
    """Store runtime tasks assigned to one approver."""

    __tablename__ = "approval_tasks"

    instance_id: Mapped[int] = mapped_column(ForeignKey("approval_instances.id"), index=True, nullable=False)
    node_key: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    node_name: Mapped[str] = mapped_column(String(128), nullable=False)
    assignee_type: Mapped[str] = mapped_column(String(32), nullable=False)
    assignee_id: Mapped[int | None] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    transfer_from_user_id: Mapped[int | None] = mapped_column(Integer)
    action_comment: Mapped[str | None] = mapped_column(Text)
    acted_at: Mapped[str | None] = mapped_column(String(64))
    due_at: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ApprovalCcRecord(AuditMixin, Base):
    """Store users copied on one approval instance."""

    __tablename__ = "approval_cc_records"

    instance_id: Mapped[int] = mapped_column(ForeignKey("approval_instances.id"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="UNREAD", nullable=False)
    read_at: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ApprovalActionLog(AuditMixin, Base):
    """Store normalized approval actions for timeline reconstruction."""

    __tablename__ = "approval_action_logs"

    instance_id: Mapped[int] = mapped_column(ForeignKey("approval_instances.id"), index=True, nullable=False)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("approval_tasks.id"))
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    operator_id: Mapped[int | None] = mapped_column(Integer)
    operator_name: Mapped[str | None] = mapped_column(String(64))
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str | None] = mapped_column(String(32))
    comment: Mapped[str | None] = mapped_column(Text)
    extra_json: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ApprovalSyncLog(AuditMixin, Base):
    """Store sync payloads exchanged with Feishu."""

    __tablename__ = "approval_sync_logs"

    instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    direction: Mapped[str] = mapped_column(String(32), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    request_payload: Mapped[dict | None] = mapped_column(JSON)
    response_payload: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="SUCCESS", nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    external_request_id: Mapped[str | None] = mapped_column(String(128))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class UserFeishuBinding(AuditMixin, Base):
    """Store Feishu user mapping used during approval sync."""

    __tablename__ = "user_feishu_bindings"
    __table_args__ = (
        UniqueConstraint("user_id", "tenant_key", name="uq_user_feishu_bindings_user_tenant"),
    )

    user_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    feishu_user_id: Mapped[str | None] = mapped_column(String(128))
    feishu_open_id: Mapped[str | None] = mapped_column(String(128))
    tenant_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    last_synced_at: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
