from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class ScheduledJob(AuditMixin, Base):
    """Global scheduled job configuration table."""

    __tablename__ = "scheduled_jobs"
    __table_args__ = (UniqueConstraint("job_code", name="uq_scheduled_jobs_job_code"),)

    job_code: Mapped[str] = mapped_column(String(64), nullable=False)
    job_name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    handler_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    schedule_type: Mapped[str] = mapped_column(String(32), default="INTERVAL", nullable=False)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    lookback_minutes: Mapped[int] = mapped_column(Integer, default=35, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    running_status: Mapped[str] = mapped_column(String(32), default="IDLE", nullable=False, index=True)
    last_run_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    next_run_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_success_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    last_run_status: Mapped[str | None] = mapped_column(String(32), index=True)
    last_run_summary: Mapped[dict | None] = mapped_column(JSON)
    max_concurrency: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    batch_size: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=120, nullable=False)
    settings: Mapped[dict | None] = mapped_column(JSON)
    last_run_snapshot: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class ScheduledJobRun(AuditMixin, Base):
    """Global scheduled job execution record."""

    __tablename__ = "scheduled_job_runs"

    job_id: Mapped[int] = mapped_column(ForeignKey("scheduled_jobs.id"), nullable=False, index=True)
    job_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    job_name: Mapped[str] = mapped_column(String(128), nullable=False)
    handler_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    operator_id: Mapped[int | None] = mapped_column(Integer, index=True)
    started_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    finished_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(32), default="RUNNING", nullable=False, index=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    scanned_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    queued_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    success_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    request_payload: Mapped[dict | None] = mapped_column(JSON)
    response_summary: Mapped[dict | None] = mapped_column(JSON)
    response_snapshot: Mapped[dict | None] = mapped_column(JSON)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class ScheduledJobRunLog(AuditMixin, Base):
    """Global scheduled job execution log."""

    __tablename__ = "scheduled_job_run_logs"

    run_id: Mapped[int] = mapped_column(ForeignKey("scheduled_job_runs.id"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("scheduled_jobs.id"), nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    detail: Mapped[dict | list | str | None] = mapped_column(JSON)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class ScheduledJobCheckpoint(AuditMixin, Base):
    """Checkpoint state for resumable scheduled jobs."""

    __tablename__ = "scheduled_job_checkpoints"
    __table_args__ = (
        UniqueConstraint("job_code", "sync_type", "cursor_type", name="uq_scheduled_job_checkpoints_cursor"),
    )

    job_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sync_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    cursor_type: Mapped[str] = mapped_column(String(64), default="PAGE", nullable=False, index=True)
    cursor_value: Mapped[str | None] = mapped_column(String(255))
    last_page_no: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_business_time: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    checkpoint_status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True)
    last_success_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_error: Mapped[str | None] = mapped_column(Text)
    extra_state: Mapped[dict | None] = mapped_column(JSON)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)
