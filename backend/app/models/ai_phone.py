from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class AiPhoneDepartment(AuditMixin, Base):
    __tablename__ = "ai_phone_departments"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_departments_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    parent_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    department_name: Mapped[str] = mapped_column(String(128), nullable=False)
    department_path: Mapped[str | None] = mapped_column(String(500))
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class AiPhoneSyncJob(AuditMixin, Base):
    __tablename__ = "ai_phone_sync_jobs"
    __table_args__ = (UniqueConstraint("job_code", name="uq_ai_phone_sync_jobs_job_code"),)

    job_code: Mapped[str] = mapped_column(String(64), nullable=False)
    job_name: Mapped[str] = mapped_column(String(128), nullable=False)
    sync_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    handler_key: Mapped[str | None] = mapped_column(String(64), index=True)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    lookback_minutes: Mapped[int] = mapped_column(Integer, default=35, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    last_run_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    next_run_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_success_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    settings: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class AiPhoneSyncRun(AuditMixin, Base):
    __tablename__ = "ai_phone_sync_runs"

    job_id: Mapped[int | None] = mapped_column(ForeignKey("ai_phone_sync_jobs.id"), index=True)
    sync_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    window_start: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    finished_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="RUNNING", index=True, nullable=False)
    fetched_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    request_payload: Mapped[dict | None] = mapped_column(JSON)
    response_summary: Mapped[dict | None] = mapped_column(JSON)


class AiPhoneSyncRunLog(AuditMixin, Base):
    __tablename__ = "ai_phone_sync_run_logs"

    run_id: Mapped[int] = mapped_column(ForeignKey("ai_phone_sync_runs.id"), index=True, nullable=False)
    stage: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    level: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    detail: Mapped[dict | list | str | None] = mapped_column(JSON)


class AiPhoneCallRecord(AuditMixin, Base):
    __tablename__ = "ai_phone_call_records"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_call_records_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    employee_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    employee_name: Mapped[str | None] = mapped_column(String(128))
    department_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    department_name: Mapped[str | None] = mapped_column(String(128))
    local_user_id: Mapped[int | None] = mapped_column(Integer, index=True)
    customer_name: Mapped[str | None] = mapped_column(String(128))
    self_number: Mapped[str | None] = mapped_column(String(32), index=True)
    peer_number: Mapped[str | None] = mapped_column(String(32), index=True)
    call_type: Mapped[str | None] = mapped_column(String(32), index=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    recording_url: Mapped[str | None] = mapped_column(String(1000))
    detail_synced: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    transcript_status: Mapped[str | None] = mapped_column(String(32))
    insight_status: Mapped[str | None] = mapped_column(String(32))
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)


class AiPhoneCallRecordDetail(AuditMixin, Base):
    __tablename__ = "ai_phone_call_record_details"
    __table_args__ = (
        UniqueConstraint("call_record_id", name="uq_ai_phone_call_record_details_call_record_id"),
    )

    call_record_id: Mapped[int] = mapped_column(ForeignKey("ai_phone_call_records.id"), index=True, nullable=False)
    external_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    transcript_segments: Mapped[list[dict] | None] = mapped_column(JSON)
    transcript_text: Mapped[str | None] = mapped_column(Text)
    ai_insight: Mapped[str | None] = mapped_column(Text)
    ai_insight_json: Mapped[dict | list | None] = mapped_column(JSON)
    generated_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)


class AiPhoneSmsRecord(AuditMixin, Base):
    __tablename__ = "ai_phone_sms_records"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_sms_records_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    employee_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    employee_name: Mapped[str | None] = mapped_column(String(128))
    department_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    department_name: Mapped[str | None] = mapped_column(String(128))
    local_user_id: Mapped[int | None] = mapped_column(Integer, index=True)
    sender_number: Mapped[str | None] = mapped_column(String(32), index=True)
    receiver_number: Mapped[str | None] = mapped_column(String(32), index=True)
    content: Mapped[str | None] = mapped_column(Text)
    direction: Mapped[str | None] = mapped_column(String(32), index=True)
    sent_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)


class AiPhoneWechatCallRecord(AuditMixin, Base):
    __tablename__ = "ai_phone_wechat_call_records"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_wechat_call_records_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    employee_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    employee_name: Mapped[str | None] = mapped_column(String(128))
    department_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    department_name: Mapped[str | None] = mapped_column(String(128))
    local_user_id: Mapped[int | None] = mapped_column(Integer, index=True)
    wechat_nickname: Mapped[str | None] = mapped_column(String(255))
    wechat_account: Mapped[str | None] = mapped_column(String(128), index=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    recording_url: Mapped[str | None] = mapped_column(String(1000))
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)


class AiPhoneVisitRecord(AuditMixin, Base):
    __tablename__ = "ai_phone_visit_records"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_visit_records_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    employee_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    employee_name: Mapped[str | None] = mapped_column(String(128))
    department_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    department_name: Mapped[str | None] = mapped_column(String(128))
    local_user_id: Mapped[int | None] = mapped_column(Integer, index=True)
    customer_name: Mapped[str | None] = mapped_column(String(128))
    customer_phone: Mapped[str | None] = mapped_column(String(32), index=True)
    checkin_status: Mapped[str | None] = mapped_column(String(32), index=True)
    bind_status: Mapped[str | None] = mapped_column(String(32), index=True)
    started_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    start_location: Mapped[str | None] = mapped_column(String(500))
    ended_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    end_location: Mapped[str | None] = mapped_column(String(500))
    face_image_url: Mapped[str | None] = mapped_column(String(1000))
    audio_items: Mapped[list[dict] | None] = mapped_column(JSON)
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
