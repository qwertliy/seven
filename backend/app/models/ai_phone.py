from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class AiPhoneEmployee(AuditMixin, Base):
    __tablename__ = "ai_phone_employees"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_employees_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    employee_name: Mapped[str | None] = mapped_column(String(128), index=True)
    app_account: Mapped[str | None] = mapped_column(String(128), index=True)
    app_nick_name: Mapped[str | None] = mapped_column(String(128))
    mobile: Mapped[str | None] = mapped_column(String(32), index=True)
    normalized_mobile: Mapped[str | None] = mapped_column(String(32), index=True)
    department: Mapped[str | None] = mapped_column(String(500))
    position: Mapped[str | None] = mapped_column(String(500))
    employee_status: Mapped[str | None] = mapped_column(String(32), index=True)
    employee_status_text: Mapped[str | None] = mapped_column(String(64))
    local_user_id: Mapped[int | None] = mapped_column(Integer, index=True)
    bind_status: Mapped[str] = mapped_column(String(32), default="UNBOUND", nullable=False, index=True)
    bind_reason: Mapped[str | None] = mapped_column(String(255))
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, index=True)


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
    peer_normalized_phone: Mapped[str | None] = mapped_column(String(32), index=True)
    call_type: Mapped[str | None] = mapped_column(String(32), index=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    recording_url: Mapped[str | None] = mapped_column(String(1000))
    detail_synced: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    transcript_status: Mapped[str | None] = mapped_column(String(32))
    insight_status: Mapped[str | None] = mapped_column(String(32))
    bind_status: Mapped[str | None] = mapped_column(String(32), index=True)
    bind_reason: Mapped[str | None] = mapped_column(String(255))
    matched_customer_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matched_lead_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    auto_created_lead_id: Mapped[int | None] = mapped_column(Integer, index=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)


class AiPhoneCallRecordMatch(AuditMixin, Base):
    __tablename__ = "ai_phone_call_record_matches"
    __table_args__ = (
        UniqueConstraint(
            "call_record_id",
            "target_type",
            "target_id",
            name="uq_ai_phone_call_record_matches_target",
        ),
    )

    call_record_id: Mapped[int] = mapped_column(ForeignKey("ai_phone_call_records.id"), index=True, nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    target_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    target_name: Mapped[str | None] = mapped_column(String(128))
    target_phone: Mapped[str | None] = mapped_column(String(32), index=True)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    match_type: Mapped[str] = mapped_column(String(32), default="PHONE", nullable=False)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    raw_snapshot: Mapped[dict | None] = mapped_column(JSON)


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


class AiPhoneCustomer(AuditMixin, Base):
    __tablename__ = "ai_phone_customers"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_customers_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    customer_name: Mapped[str | None] = mapped_column(String(128), index=True)
    customer_phone: Mapped[str | None] = mapped_column(String(32), index=True)
    normalized_phone: Mapped[str | None] = mapped_column(String(32), index=True)
    customer_status: Mapped[str | None] = mapped_column(String(64), index=True)
    source: Mapped[str | None] = mapped_column(String(128), index=True)
    tags: Mapped[list | None] = mapped_column(JSON)
    interest_items: Mapped[list | None] = mapped_column(JSON)
    creator_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    creator_name: Mapped[str | None] = mapped_column(String(128), index=True)
    creator_local_user_id: Mapped[int | None] = mapped_column(Integer, index=True)
    employee_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    employee_name: Mapped[str | None] = mapped_column(String(128), index=True)
    local_user_id: Mapped[int | None] = mapped_column(Integer, index=True)
    department_external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    department_name: Mapped[str | None] = mapped_column(String(128))
    assigned_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    third_created_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    basic_detail_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    follow_detail_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, index=True)


class AiPhoneCustomerBasicDetail(AuditMixin, Base):
    __tablename__ = "ai_phone_customer_basic_details"
    __table_args__ = (UniqueConstraint("customer_id", name="uq_ai_phone_customer_basic_details_customer_id"),)

    customer_id: Mapped[int] = mapped_column(ForeignKey("ai_phone_customers.id"), index=True, nullable=False)
    external_customer_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    profile_payload: Mapped[dict | None] = mapped_column(JSON)
    summary: Mapped[str | None] = mapped_column(Text)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)


class AiPhoneCustomerFollowRecord(AuditMixin, Base):
    __tablename__ = "ai_phone_customer_follow_records"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_customer_follow_records_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("ai_phone_customers.id"), index=True, nullable=False)
    external_customer_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    follow_type: Mapped[str | None] = mapped_column(String(64), index=True)
    follow_content: Mapped[str | None] = mapped_column(Text)
    follow_user_name: Mapped[str | None] = mapped_column(String(128))
    follow_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
