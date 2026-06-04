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


class AiPhoneCustomerLead(AuditMixin, Base):
    __tablename__ = "ai_phone_customer_leads"
    __table_args__ = (UniqueConstraint("ai_customer_id", name="uq_ai_phone_customer_leads_ai_customer_id"),)

    ai_customer_id: Mapped[int] = mapped_column(ForeignKey("ai_phone_customers.id"), index=True, nullable=False, comment="AI客户ID")
    lead_no: Mapped[str | None] = mapped_column(String(32), index=True, comment="AI手机客户线索编号")
    lead_status: Mapped[str] = mapped_column(String(32), default="UNASSIGNED", nullable=False, index=True, comment="线索状态")
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="负责人ID")
    owner_name: Mapped[str | None] = mapped_column(String(128), comment="负责人姓名快照")
    assigned_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="分配时间")
    assigned_by: Mapped[int | None] = mapped_column(Integer, index=True, comment="分配人ID")
    in_public_pool: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, index=True, comment="是否在公海池")
    recycled_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="回收时间")
    recycled_by: Mapped[int | None] = mapped_column(Integer, index=True, comment="回收人ID")
    recycle_reason: Mapped[str | None] = mapped_column(String(500), comment="回收原因")
    claimed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="领取时间")
    claimed_by: Mapped[int | None] = mapped_column(Integer, index=True, comment="领取人ID")
    claim_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="领取次数")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, index=True, comment="是否删除")


class AiPhoneCustomerSyncLog(AuditMixin, Base):
    __tablename__ = "ai_phone_customer_sync_logs"

    sync_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="同步类型")
    trigger_type: Mapped[str] = mapped_column(String(32), default="MANUAL", nullable=False, index=True, comment="触发类型")
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="同步状态")
    operator_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="操作人ID")
    operator_name: Mapped[str | None] = mapped_column(String(128), comment="操作人姓名")
    started_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, index=True, comment="开始时间")
    finished_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="结束时间")
    duration_ms: Mapped[int | None] = mapped_column(Integer, comment="耗时毫秒")
    window_start: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="同步窗口开始")
    window_end: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="同步窗口结束")
    latest_local_created_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="同步前本地最新三方创建时间")
    scanned_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="扫描数量")
    queued_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="入队数量")
    success_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="成功数量")
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="失败数量")
    fetched_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="拉取数量")
    created_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="新增数量")
    updated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="更新数量")
    third_party_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="三方总数")
    local_total_before: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="同步前本地总数")
    local_total_after: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="同步后本地总数")
    remaining_diff_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="剩余差异数量")
    total_check_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True, comment="总数校验是否通过")
    total_check_message: Mapped[str | None] = mapped_column(String(500), comment="总数校验说明")
    page_fetch_requested_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="请求分页数")
    page_fetch_success_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="成功分页数")
    page_fetch_failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="失败分页数")
    basic_detail_target_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="基础详情目标数")
    basic_detail_synced_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="基础详情成功数")
    basic_detail_failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="基础详情失败数")
    follow_detail_target_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="跟进详情目标数")
    follow_detail_synced_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="跟进详情成功数")
    follow_detail_failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="跟进详情失败数")
    has_more: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True, comment="是否仍有更多")
    request_payload: Mapped[dict | None] = mapped_column(JSON, comment="请求参数")
    response_summary: Mapped[dict | None] = mapped_column(JSON, comment="响应摘要")
    response_snapshot: Mapped[dict | None] = mapped_column(JSON, comment="响应快照")
    error_message: Mapped[str | None] = mapped_column(Text, comment="错误信息")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, index=True, comment="是否删除")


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


class AiPhoneCustomerField(AuditMixin, Base):
    __tablename__ = "ai_phone_customer_fields"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_customer_fields_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False, comment="三方字段ID")
    field_name: Mapped[str | None] = mapped_column(String(128), index=True, comment="字段名称")
    field_key: Mapped[str | None] = mapped_column(String(128), index=True, comment="字段标识")
    field_type: Mapped[str | None] = mapped_column(String(64), index=True, comment="字段类型")
    field_category: Mapped[str | None] = mapped_column(String(64), index=True, comment="字段分类")
    is_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否必填")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True, comment="启用状态")
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序")
    options: Mapped[list | dict | None] = mapped_column(JSON, comment="字段选项")
    third_updated_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="三方更新时间")
    raw_payload: Mapped[dict | None] = mapped_column(JSON, comment="三方原始数据")
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="最后同步时间")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, index=True, comment="是否删除")


class AiPhoneCustomerLifecycleGroup(AuditMixin, Base):
    __tablename__ = "ai_phone_customer_lifecycle_groups"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_customer_lifecycle_groups_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False, comment="三方生命周期分组ID")
    group_name: Mapped[str | None] = mapped_column(String(128), index=True, comment="生命周期分组名称")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否默认分组")
    departments: Mapped[list | None] = mapped_column(JSON, comment="应用部门列表")
    statuses: Mapped[list | None] = mapped_column(JSON, comment="生命周期状态列表")
    third_created_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="三方创建时间")
    third_updated_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="三方更新时间")
    raw_payload: Mapped[dict | None] = mapped_column(JSON, comment="三方原始数据")
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="最后同步时间")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, index=True, comment="是否删除")


class AiPhoneCustomerGroup(AuditMixin, Base):
    __tablename__ = "ai_phone_customer_groups"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_customer_groups_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False, comment="三方客户分组ID")
    group_name: Mapped[str | None] = mapped_column(String(128), index=True, comment="分组名称")
    group_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False, index=True, comment="分组级别")
    group_type: Mapped[int] = mapped_column(Integer, default=0, nullable=False, index=True, comment="分组类型")
    customer_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="客户数量")
    description: Mapped[str | None] = mapped_column(String(500), comment="描述")
    third_created_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="三方创建时间")
    third_updated_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="三方更新时间")
    raw_payload: Mapped[dict | None] = mapped_column(JSON, comment="三方原始数据")
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="最后同步时间")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, index=True, comment="是否删除")


class AiPhoneCustomerChannel(AuditMixin, Base):
    __tablename__ = "ai_phone_customer_channels"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_customer_channels_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False, comment="三方渠道ID")
    channel_name: Mapped[str | None] = mapped_column(String(128), index=True, comment="渠道名称")
    channel_code: Mapped[str | None] = mapped_column(String(64), index=True, comment="渠道编码")
    channel_type: Mapped[int] = mapped_column(Integer, default=0, nullable=False, index=True, comment="渠道类型")
    customer_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="客户数量")
    can_delete: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True, comment="是否可管理")
    status: Mapped[int] = mapped_column(Integer, default=0, nullable=False, index=True, comment="状态")
    third_created_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="三方创建时间")
    third_updated_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="三方更新时间")
    raw_payload: Mapped[dict | None] = mapped_column(JSON, comment="三方原始数据")
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="最后同步时间")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, index=True, comment="是否删除")


class AiPhoneCustomerTag(AuditMixin, Base):
    __tablename__ = "ai_phone_customer_tags"
    __table_args__ = (UniqueConstraint("external_id", name="uq_ai_phone_customer_tags_external_id"),)

    external_id: Mapped[str] = mapped_column(String(128), nullable=False, comment="三方标签ID")
    tag_name: Mapped[str | None] = mapped_column(String(128), index=True, comment="标签名称")
    tag_type: Mapped[int] = mapped_column(Integer, default=0, nullable=False, index=True, comment="标签类型")
    tag_type_text: Mapped[str | None] = mapped_column(String(64), comment="标签类型文本")
    object_type: Mapped[int] = mapped_column(Integer, default=0, nullable=False, index=True, comment="标签对象类型")
    customer_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="客户数量")
    description: Mapped[str | None] = mapped_column(String(500), comment="描述")
    departments: Mapped[list | None] = mapped_column(JSON, comment="可见部门列表")
    creator_external_id: Mapped[str | None] = mapped_column(String(128), index=True, comment="三方创建人ID")
    creator_name: Mapped[str | None] = mapped_column(String(128), comment="三方创建人名称")
    third_created_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="三方创建时间")
    third_updated_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="三方更新时间")
    raw_payload: Mapped[dict | None] = mapped_column(JSON, comment="三方原始数据")
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="最后同步时间")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, index=True, comment="是否删除")
