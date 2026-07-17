from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class Customer(AuditMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (
        Index(
            "ux_customers_external_source_id",
            "external_source",
            "external_id",
            unique=True,
            postgresql_where=text("external_source IS NOT NULL AND external_id IS NOT NULL"),
        ),
    )

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    external_source: Mapped[str | None] = mapped_column(String(64), index=True)
    external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    customer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    customer_type: Mapped[str | None] = mapped_column(String(64))
    owner_id: Mapped[int | None] = mapped_column(Integer)
    phone: Mapped[str | None] = mapped_column(String(32))
    id_card_no: Mapped[str | None] = mapped_column(String(32), index=True, comment="身份证号")
    sex: Mapped[str | None] = mapped_column(String(16))
    age: Mapped[int | None] = mapped_column(Integer)
    wechat: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[list[str] | None] = mapped_column(JSON)
    phone_location: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(500))
    qq: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(128))
    company_name: Mapped[str | None] = mapped_column(String(200))
    education: Mapped[str | None] = mapped_column(String(64))
    lifecycle_stage: Mapped[str | None] = mapped_column(String(64))
    tags: Mapped[list | None] = mapped_column(JSON)
    last_follow_time: Mapped[str | None] = mapped_column(String(64))
    next_follow_time: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    source_code: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class Lead(AuditMixin, Base):
    __tablename__ = "leads"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    lead_name: Mapped[str] = mapped_column(String(128), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    sex: Mapped[str | None] = mapped_column(String(16))
    age: Mapped[int | None] = mapped_column(Integer)
    education: Mapped[str | None] = mapped_column(String(64))
    wechat: Mapped[str | None] = mapped_column(String(100))
    customer_type: Mapped[str | None] = mapped_column(String(64))
    city: Mapped[list[str] | None] = mapped_column(JSON)
    phone_location: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(500))
    qq: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(128))
    company_name: Mapped[str | None] = mapped_column(String(200))
    certificate_id: Mapped[int | None] = mapped_column(Integer, index=True)
    certificate_ids: Mapped[list[int] | None] = mapped_column(JSON)
    profession: Mapped[str | None] = mapped_column(String(255))
    clue_level: Mapped[str | None] = mapped_column(String(64))
    source_code: Mapped[str | None] = mapped_column(String(64))
    channel: Mapped[str | None] = mapped_column(String(64))
    channel_detail: Mapped[str | None] = mapped_column(String(128))
    stage: Mapped[str | None] = mapped_column(String(64))
    owner_id: Mapped[int | None] = mapped_column(Integer)
    assign_status: Mapped[str | None] = mapped_column(String(32))
    assign_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    assign_time: Mapped[str | None] = mapped_column(String(64))
    intention_level: Mapped[int | None] = mapped_column(Integer)
    in_public_pool: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pool_method: Mapped[str | None] = mapped_column(String(64))
    last_pool_time: Mapped[str | None] = mapped_column(String(64))
    return_reason: Mapped[str | None] = mapped_column(Text)
    receive_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    recycle_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    conversion_status: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    follow_status: Mapped[str | None] = mapped_column(String(32))
    follow_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    call_status: Mapped[str | None] = mapped_column(String(32))
    latest_owner_id: Mapped[int | None] = mapped_column(Integer)
    media_source: Mapped[str | None] = mapped_column(String(128))
    import_mark: Mapped[str | None] = mapped_column(String(255))
    tags: Mapped[list | None] = mapped_column(JSON)
    ad_info: Mapped[dict | None] = mapped_column(JSON)
    last_follow_time: Mapped[str | None] = mapped_column(String(64))
    next_follow_time: Mapped[str | None] = mapped_column(String(64))
    reminder_content: Mapped[str | None] = mapped_column(Text)
    converted_customer_id: Mapped[int | None] = mapped_column(Integer)
    converted_at: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class LeadAssignmentRecord(AuditMixin, Base):
    __tablename__ = "lead_assignment_records"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"), index=True, nullable=False)
    action_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    from_owner_id: Mapped[int | None] = mapped_column(Integer)
    to_owner_id: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str | None] = mapped_column(Text)
    operator_id: Mapped[int | None] = mapped_column(Integer)
    operator_name: Mapped[str | None] = mapped_column(String(128))
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class ReminderTask(AuditMixin, Base):
    __tablename__ = "reminder_tasks"
    __table_args__ = (UniqueConstraint("task_no", name="uq_reminder_tasks_task_no"),)

    task_no: Mapped[str] = mapped_column(String(64), nullable=False)
    biz_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    biz_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    biz_title: Mapped[str | None] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    reminder_time: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    receiver_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    creator_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    done_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    canceled_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    source_module: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ReminderTaskSchedule(AuditMixin, Base):
    __tablename__ = "reminder_task_schedules"
    __table_args__ = (UniqueConstraint("reminder_task_id", "trigger_type", name="uq_reminder_task_schedule_type"),)

    reminder_task_id: Mapped[int] = mapped_column(ForeignKey("reminder_tasks.id"), index=True, nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger_time: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    site_notification_id: Mapped[int | None] = mapped_column(Integer)
    feishu_notification_id: Mapped[int | None] = mapped_column(Integer)
    sent_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)


class Notification(AuditMixin, Base):
    __tablename__ = "notifications"

    message_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    receiver_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    sender_id: Mapped[int | None] = mapped_column(Integer)
    biz_type: Mapped[str | None] = mapped_column(String(64), index=True)
    biz_id: Mapped[int | None] = mapped_column(Integer, index=True)
    link_url: Mapped[str | None] = mapped_column(String(500))
    read_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="UNREAD", index=True, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class NotificationDeliveryLog(AuditMixin, Base):
    __tablename__ = "notification_delivery_logs"

    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id"), index=True, nullable=False)
    channel: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    send_status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    receiver_id: Mapped[int | None] = mapped_column(Integer, index=True)
    external_receiver: Mapped[str | None] = mapped_column(String(255))
    payload: Mapped[dict | None] = mapped_column(JSON)
    response: Mapped[dict | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class OperationNotification(AuditMixin, Base):
    __tablename__ = "operation_notifications"
    __table_args__ = (
        UniqueConstraint("notice_no", name="uq_operation_notifications_notice_no"),
        {"comment": "运营消息通知任务表"},
    )

    notice_no: Mapped[str] = mapped_column(String(64), nullable=False, comment="消息编号")
    title: Mapped[str] = mapped_column(String(255), nullable=False, comment="消息标题")
    message_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False, comment="消息类型")
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="消息内容")
    target_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="发送对象类型")
    target_user_ids: Mapped[list[int] | None] = mapped_column(JSON, comment="指定接收用户ID列表")
    target_summary: Mapped[str] = mapped_column(String(255), nullable=False, comment="发送对象摘要")
    recipient_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="应发送人数")
    status: Mapped[str] = mapped_column(String(32), index=True, default="DRAFT", nullable=False, comment="发送状态")
    sent_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="发送时间")
    sender_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="发送人ID")
    link_url: Mapped[str | None] = mapped_column(String(500), comment="跳转链接")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")


class OperationCoupon(AuditMixin, Base):
    __tablename__ = "operation_coupons"
    __table_args__ = (
        UniqueConstraint("coupon_no", name="uq_operation_coupons_coupon_no"),
        {"comment": "运营优惠券表"},
    )

    coupon_no: Mapped[str] = mapped_column(String(64), nullable=False, comment="优惠券编号")
    coupon_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False, comment="优惠券名称")
    coupon_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False, comment="优惠券类型")
    discount_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="优惠方式")
    amount_value: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, comment="优惠金额或折扣")
    threshold_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="使用门槛类型")
    threshold_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), comment="使用门槛金额")
    issued_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="发放数量")
    used_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="已使用数量")
    status: Mapped[str] = mapped_column(String(32), index=True, default="IN_PROGRESS", nullable=False, comment="优惠券状态")
    valid_start: Mapped[DateTime] = mapped_column(DateTime(timezone=True), index=True, nullable=False, comment="有效期开始时间")
    valid_end: Mapped[DateTime] = mapped_column(DateTime(timezone=True), index=True, nullable=False, comment="有效期结束时间")
    rule_config: Mapped[dict | None] = mapped_column(JSON, comment="优惠券规则配置")
    description: Mapped[str | None] = mapped_column(Text, comment="优惠券描述")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")


class FeishuDealSuccessNotification(AuditMixin, Base):
    __tablename__ = "feishu_deal_success_notifications"
    __table_args__ = (UniqueConstraint("event_key", name="uq_feishu_deal_success_notifications_event_key"),)

    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    order_no: Mapped[str] = mapped_column(String(64), nullable=False)
    event_key: Mapped[str] = mapped_column(String(128), nullable=False)
    trigger_scene: Mapped[str] = mapped_column(String(64), nullable=False)
    chat_id: Mapped[str | None] = mapped_column(String(255))
    template_id: Mapped[str | None] = mapped_column(String(128))
    template_version: Mapped[str | None] = mapped_column(String(64))
    send_status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSON)
    response: Mapped[dict | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FieldDefinition(AuditMixin, Base):
    __tablename__ = "field_definitions"
    __table_args__ = (UniqueConstraint("field_code", name="uq_field_definitions_field_code"),)

    field_code: Mapped[str] = mapped_column(String(64), nullable=False)
    field_name: Mapped[str] = mapped_column(String(128), nullable=False)
    biz_type: Mapped[str] = mapped_column(String(64), default="crm_c", nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FieldOption(AuditMixin, Base):
    __tablename__ = "field_options"
    __table_args__ = (UniqueConstraint("field_definition_id", "option_value", name="uq_field_options_definition_value"),)

    field_definition_id: Mapped[int] = mapped_column(ForeignKey("field_definitions.id"), index=True, nullable=False)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    option_value: Mapped[str] = mapped_column(String(128), nullable=False)
    option_label: Mapped[str] = mapped_column(String(128), nullable=False)
    color: Mapped[str | None] = mapped_column(String(32))
    extra: Mapped[dict | None] = mapped_column(JSON)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CrmLeadRule(AuditMixin, Base):
    __tablename__ = "crm_lead_rules"

    rule_key: Mapped[str] = mapped_column(String(64), unique=True, default="GLOBAL", nullable=False)
    auto_assign_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auto_assign_strategy: Mapped[str] = mapped_column(String(32), default="ROUND_ROBIN", nullable=False)
    recycle_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    no_follow_recycle_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    no_follow_recycle_reason: Mapped[str | None] = mapped_column(String(128))
    max_claim_per_day: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    max_owned_leads: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    claim_cooldown_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notify_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_before_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    settings: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CContractTemplate(AuditMixin, Base):
    __tablename__ = "c_contract_templates"

    template_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    template_name: Mapped[str] = mapped_column(String(128), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    variables_schema: Mapped[list[dict] | None] = mapped_column(JSON)
    version_no: Mapped[str | None] = mapped_column(String(32))
    published_at: Mapped[str | None] = mapped_column(String(64))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CContractTemplateVersion(AuditMixin, Base):
    __tablename__ = "c_contract_template_versions"

    template_id: Mapped[int] = mapped_column(ForeignKey("c_contract_templates.id"), index=True, nullable=False)
    version_no: Mapped[str] = mapped_column(String(32), nullable=False)
    template_name: Mapped[str] = mapped_column(String(128), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    variables_schema: Mapped[list[dict] | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    published_at: Mapped[str | None] = mapped_column(String(64))
    published_by: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class COrder(AuditMixin, Base):
    __tablename__ = "c_orders"

    order_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("unified_companies.id"), index=True, comment="成交归属公司ID")
    company_name_snapshot: Mapped[str | None] = mapped_column(String(128), comment="成交归属公司名称快照")
    site_id: Mapped[int | None] = mapped_column(ForeignKey("education_sites.id"), index=True, comment="成交归属站点ID")
    site_name_snapshot: Mapped[str | None] = mapped_column(String(128), comment="成交归属站点名称快照")
    customer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    course_name: Mapped[str | None] = mapped_column(String(200))
    certificate_type: Mapped[str | None] = mapped_column(String(128))
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True)
    certificate_name: Mapped[str | None] = mapped_column(String(200))
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    paid_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    revenue_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    commission_base_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    payment_status: Mapped[str] = mapped_column(String(32), default="UNPAID", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING_PAY", nullable=False)
    deal_pay_method: Mapped[str | None] = mapped_column(String(32))
    deposit_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否启用定金支付")
    deposit_amount: Mapped[float | None] = mapped_column(Numeric(18, 2), comment="定金金额")
    payment_business_subject_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="支付主体ID")
    payment_business_subject_name: Mapped[str | None] = mapped_column(String(128), comment="支付主体名称")
    payment_business_subject_snapshot: Mapped[dict | None] = mapped_column(JSON, comment="支付主体快照")
    receipt_account_id: Mapped[int | None] = mapped_column(Integer, index=True)
    receipt_account_snapshot: Mapped[dict | None] = mapped_column(JSON)
    fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    fund_ledger_approval_status: Mapped[str | None] = mapped_column(String(32), index=True)
    fund_ledger_approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    fund_ledger_snapshot: Mapped[dict | None] = mapped_column(JSON)
    free_service_approval_status: Mapped[str | None] = mapped_column(String(32), index=True)
    free_service_approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    service_first: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    service_first_approval_status: Mapped[str | None] = mapped_column(String(32), index=True)
    service_first_approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    service_first_approved_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    service_first_reason: Mapped[str | None] = mapped_column(Text)
    service_first_attachment_files: Mapped[list[dict] | None] = mapped_column(JSON, comment="先服务后收费申请附件")
    source_type: Mapped[str | None] = mapped_column(String(32))
    source_id: Mapped[int | None] = mapped_column(Integer)
    legacy_student_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    legacy_student_num: Mapped[str | None] = mapped_column(String(64))
    legacy_class_id: Mapped[int | None] = mapped_column(Integer, index=True)
    enrollment_status: Mapped[str | None] = mapped_column(String(32), index=True)
    student_order_type: Mapped[str | None] = mapped_column(String(32))
    exam_status: Mapped[str | None] = mapped_column(String(32), index=True)
    exam_next_action: Mapped[str | None] = mapped_column(String(32), index=True)
    certificate_status: Mapped[str | None] = mapped_column(String(32))
    certificate_receiver_type: Mapped[str | None] = mapped_column(String(32))
    certificate_received_at: Mapped[str | None] = mapped_column(String(64))
    certificate_receive_file: Mapped[dict | list | None] = mapped_column(JSON)
    receivable_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    unpaid_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    refunded_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    paid_at: Mapped[str | None] = mapped_column(String(64))
    invoice_status: Mapped[str | None] = mapped_column(String(32))
    refund_status: Mapped[str | None] = mapped_column(String(32))
    order_effect_status: Mapped[str] = mapped_column(String(32), default="VALID", nullable=False)
    order_effect_reason: Mapped[str | None] = mapped_column(String(32))
    expire_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="订单过期时间")
    canceled_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="订单取消时间")
    cancel_reason: Mapped[str | None] = mapped_column(Text, comment="订单取消原因")
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("system_order_channels.id"), index=True)
    channel_assigned_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    channel_assigned_by: Mapped[int | None] = mapped_column(Integer)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("system_suppliers.id"), index=True)
    supplier_product_price_id: Mapped[int | None] = mapped_column(ForeignKey("system_supplier_product_prices.id"), index=True)
    supplier_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    supplier_product_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    supplier_price_snapshot: Mapped[float | None] = mapped_column(Numeric(18, 2))
    supplier_price_unit_snapshot: Mapped[str | None] = mapped_column(String(32))
    supplier_bound_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    supplier_bound_by: Mapped[int | None] = mapped_column(Integer)
    source_owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    teacher_id: Mapped[int | None] = mapped_column(Integer)
    recruiter_id: Mapped[int | None] = mapped_column(Integer)
    teaching_class_id: Mapped[int | None] = mapped_column(Integer)
    apply_time: Mapped[str | None] = mapped_column(String(64))
    certificate_number: Mapped[str | None] = mapped_column(String(100))
    student_material_snapshot: Mapped[dict | None] = mapped_column(JSON)
    legacy_payload: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class COrderEvent(AuditMixin, Base):
    """Store append-only business events for one C-end order timeline."""

    __tablename__ = "c_order_events"
    __table_args__ = (
        Index("ix_c_order_events_order_time", "order_id", "occurred_at", "id"),
        Index("ix_c_order_events_order_type", "order_id", "event_type"),
        {"comment": "订单事件流水表"},
    )

    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), nullable=False, index=True, comment="订单ID")
    order_no: Mapped[str] = mapped_column(String(64), nullable=False, index=True, comment="订单编号")
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True, comment="学员ID")
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True, comment="客户ID")
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True, comment="事件类型")
    title: Mapped[str] = mapped_column(String(128), nullable=False, comment="事件标题")
    content: Mapped[str | None] = mapped_column(Text, comment="事件内容")
    from_status: Mapped[str | None] = mapped_column(String(32), comment="变更前订单状态")
    to_status: Mapped[str | None] = mapped_column(String(32), comment="变更后订单状态")
    from_payment_status: Mapped[str | None] = mapped_column(String(32), comment="变更前支付状态")
    to_payment_status: Mapped[str | None] = mapped_column(String(32), comment="变更后支付状态")
    from_refund_status: Mapped[str | None] = mapped_column(String(32), comment="变更前退费状态")
    to_refund_status: Mapped[str | None] = mapped_column(String(32), comment="变更后退费状态")
    operator_type: Mapped[str] = mapped_column(String(32), default="SYSTEM", nullable=False, comment="操作人类型")
    operator_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="操作人ID")
    operator_name: Mapped[str | None] = mapped_column(String(128), comment="操作人姓名")
    source: Mapped[str | None] = mapped_column(String(64), index=True, comment="事件来源")
    source_table: Mapped[str | None] = mapped_column(String(64), comment="来源表")
    source_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="来源ID")
    source_no: Mapped[str | None] = mapped_column(String(64), comment="来源编号")
    change_summary: Mapped[dict | None] = mapped_column(JSON, comment="变更摘要")
    snapshot: Mapped[dict | None] = mapped_column(JSON, comment="订单快照")
    occurred_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, index=True, comment="事件发生时间")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")


class COrderSkuItem(AuditMixin, Base):
    __tablename__ = "c_order_sku_items"
    __table_args__ = (
        Index(
            "uq_c_order_sku_items_order_sku_active",
            "order_id",
            "sku_id",
            unique=True,
            postgresql_where=text("is_deleted IS FALSE"),
            sqlite_where=text("is_deleted = 0"),
        ),
        {"comment": "订单SKU明细快照表"},
    )

    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False, comment="订单ID")
    sku_id: Mapped[int] = mapped_column(ForeignKey("course_skus.id"), index=True, nullable=False, comment="SKU ID")
    sku_code_snapshot: Mapped[str] = mapped_column(String(64), nullable=False, comment="SKU编码快照")
    sku_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False, comment="SKU名称快照")
    category_snapshot: Mapped[str] = mapped_column(String(32), nullable=False, comment="SKU品类快照")
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True, comment="证书ID")
    certificate_name_snapshot: Mapped[str | None] = mapped_column(String(200), comment="证书名称快照")
    delivery_template_snapshot: Mapped[str | None] = mapped_column(String(32), comment="交付模板快照")
    activation_rule_type_snapshot: Mapped[str | None] = mapped_column(String(32), comment="开通规则类型快照")
    activation_rule_snapshot: Mapped[dict | None] = mapped_column(JSON, comment="开通规则配置快照")
    resource_refs_snapshot: Mapped[list | None] = mapped_column(JSON, comment="资源引用快照")
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False, comment="数量")
    unit_price: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, comment="单价")
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, comment="应收金额")
    paid_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False, comment="已付金额")
    refunded_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False, comment="已退金额")
    entitlement_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, comment="权益状态")
    activated_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="权益开通时间")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, comment="状态")
    snapshot_json: Mapped[dict | None] = mapped_column(JSON, comment="扩展快照")
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="负责人ID")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class CrmBusinessEnrollmentStatistic(AuditMixin, Base):
    __tablename__ = "crm_business_enrollment_statistics"
    __table_args__ = (
        UniqueConstraint("stat_year", "stat_month", "teacher_id", name="uq_crm_business_enrollment_statistics_month_teacher"),
        Index("ix_crm_business_enrollment_statistics_month", "stat_year", "stat_month"),
    )

    stat_year: Mapped[int] = mapped_column(Integer, nullable=False, comment="统计年份")
    stat_month: Mapped[int] = mapped_column(Integer, nullable=False, comment="统计月份")
    statistic_month: Mapped[str] = mapped_column(String(7), nullable=False, comment="统计年月")
    department_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="团队ID")
    department_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="团队名称")
    group_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="业务小组ID")
    group_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="业务小组名称")
    teacher_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="招生老师ID")
    teacher_name: Mapped[str] = mapped_column(String(64), nullable=False, comment="招生老师姓名")
    intermediate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="中消人数")
    senior_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="高消人数")
    registered_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="注消人数")
    electrician_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="电工人数")
    venue_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="合场人数")
    venue_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False, comment="合场金额")
    student_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="招生人数")
    order_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="订单数量")
    performance_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False, comment="业绩合计")
    refund_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False, comment="当月退费")
    after_refund_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False, comment="退费后业绩合计")
    target_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False, comment="招生目标金额")
    source_order_ids: Mapped[list[int] | None] = mapped_column(JSON, comment="来源订单ID列表")
    synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="同步时间")
    synced_by: Mapped[int | None] = mapped_column(Integer, comment="同步人ID")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class CrmRecruitmentTarget(AuditMixin, Base):
    __tablename__ = "crm_recruitment_targets"
    __table_args__ = (
        UniqueConstraint("stat_year", "stat_month", "target_key", name="uq_crm_recruitment_targets_month_key"),
        Index("ix_crm_recruitment_targets_month", "stat_year", "stat_month"),
    )

    stat_year: Mapped[int] = mapped_column(Integer, nullable=False, comment="目标年份")
    stat_month: Mapped[int] = mapped_column(Integer, nullable=False, comment="目标月份")
    statistic_month: Mapped[str] = mapped_column(String(7), nullable=False, comment="目标年月")
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="目标范围类型")
    target_key: Mapped[str] = mapped_column(String(64), nullable=False, comment="目标唯一键")
    department_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="部门ID")
    department_name: Mapped[str | None] = mapped_column(String(128), comment="部门名称")
    group_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="小组ID")
    group_name: Mapped[str | None] = mapped_column(String(128), comment="小组名称")
    user_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="人员ID")
    user_name: Mapped[str | None] = mapped_column(String(64), comment="人员姓名")
    target_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False, comment="招生目标金额")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class SystemReceiptAccount(AuditMixin, Base):
    __tablename__ = "system_receipt_accounts"

    business_subject_id: Mapped[int | None] = mapped_column(ForeignKey("system_business_subjects.id"), index=True)
    business_subject_name: Mapped[str | None] = mapped_column(String(128))
    business_subject_snapshot: Mapped[dict | None] = mapped_column(JSON)
    account_name: Mapped[str] = mapped_column(String(128), nullable=False)
    bank_name: Mapped[str | None] = mapped_column(String(128))
    account_no: Mapped[str] = mapped_column(String(128), nullable=False)
    account_no_masked: Mapped[str | None] = mapped_column(String(64))
    account_type: Mapped[str] = mapped_column(String(32), default="BANK", nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class SystemTagGroup(AuditMixin, Base):
    __tablename__ = "system_tag_groups"
    __table_args__ = (UniqueConstraint("group_name", "module", name="uq_system_tag_groups_name_module"),)

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    group_name: Mapped[str] = mapped_column(String(128), nullable=False)
    module: Mapped[str] = mapped_column(String(32), default="CUSTOMER", index=True, nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class SystemTag(AuditMixin, Base):
    __tablename__ = "system_tags"
    __table_args__ = (UniqueConstraint("tag_group_id", "tag_name", name="uq_system_tags_group_name"),)

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    tag_group_id: Mapped[int] = mapped_column(ForeignKey("system_tag_groups.id"), index=True, nullable=False)
    tag_name: Mapped[str] = mapped_column(String(128), nullable=False)
    color: Mapped[str] = mapped_column(String(32), default="#3D96FF", nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class SystemBusinessSubject(AuditMixin, Base):
    __tablename__ = "system_business_subjects"
    __table_args__ = (
        UniqueConstraint("subject_code", name="uq_system_business_subjects_code"),
        {"comment": "经营主体表"},
    )

    subject_code: Mapped[str] = mapped_column(String(64), nullable=False)
    subject_name: Mapped[str] = mapped_column(String(128), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(64))
    legal_person: Mapped[str | None] = mapped_column(String(64))
    business_license_no: Mapped[str | None] = mapped_column(String(64))
    registered_address: Mapped[str | None] = mapped_column(String(300))
    registered_phone: Mapped[str | None] = mapped_column(String(64))
    bank_name: Mapped[str | None] = mapped_column(String(200))
    bank_account: Mapped[str | None] = mapped_column(String(128))
    bank_account_name: Mapped[str | None] = mapped_column(String(128))
    seller_tax_no: Mapped[str] = mapped_column(String(64), nullable=False)
    tax_user_name: Mapped[str | None] = mapped_column(String(64))
    org_code: Mapped[str | None] = mapped_column(String(64))
    business_code: Mapped[str | None] = mapped_column(String(64))
    normal_invoice_type_code: Mapped[str] = mapped_column(String(8), default="02", nullable=False)
    special_invoice_type_code: Mapped[str] = mapped_column(String(8), default="01", nullable=False)
    default_tax_rate: Mapped[float] = mapped_column(Numeric(8, 4), nullable=False)
    goods_code: Mapped[str] = mapped_column(String(64), nullable=False)
    invoice_terminal_code: Mapped[str | None] = mapped_column(String(64))
    tax_disk_no: Mapped[str | None] = mapped_column(String(64))
    drawer: Mapped[str | None] = mapped_column(String(128))
    checker: Mapped[str | None] = mapped_column(String(128))
    payee: Mapped[str | None] = mapped_column(String(128))
    seller_address: Mapped[str | None] = mapped_column(String(300))
    seller_phone: Mapped[str | None] = mapped_column(String(64))
    seller_bank_name: Mapped[str | None] = mapped_column(String(200))
    seller_bank_account: Mapped[str | None] = mapped_column(String(128))
    paper_invoice_flag: Mapped[str] = mapped_column(String(2), default="N", nullable=False)
    auto_send_pdf_to_student: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


SystemInvoiceSubject = SystemBusinessSubject


class SystemPaymentChannelConfig(AuditMixin, Base):
    __tablename__ = "system_payment_channel_configs"
    __table_args__ = (UniqueConstraint("config_code", name="uq_system_payment_channel_configs_code"),)

    business_subject_id: Mapped[int] = mapped_column(ForeignKey("system_business_subjects.id"), index=True, nullable=False)
    receipt_account_id: Mapped[int | None] = mapped_column(ForeignKey("system_receipt_accounts.id"), index=True, comment="关联收款账户ID")
    receipt_account_snapshot: Mapped[dict | None] = mapped_column(JSON, comment="关联收款账户快照")
    config_code: Mapped[str] = mapped_column(String(64), nullable=False)
    config_name: Mapped[str] = mapped_column(String(128), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(32), default="CHINAUMS_BILLS_QR", nullable=False)
    merchant_no: Mapped[str | None] = mapped_column(String(128))
    terminal_no: Mapped[str | None] = mapped_column(String(128))
    msg_src_id: Mapped[str | None] = mapped_column(String(128))
    notify_url: Mapped[str | None] = mapped_column(String(500))
    return_url: Mapped[str | None] = mapped_column(String(500))
    settings: Mapped[dict | None] = mapped_column(JSON)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class SystemOrderChannel(AuditMixin, Base):
    __tablename__ = "system_order_channels"
    __table_args__ = (UniqueConstraint("channel_code", name="uq_system_order_channels_channel_code"),)

    entity_id: Mapped[int | None] = mapped_column(ForeignKey("contract_entities.id"), index=True)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    channel_code: Mapped[str] = mapped_column(String(64), nullable=False)
    channel_name: Mapped[str] = mapped_column(String(128), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(32), default="NORMAL", nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="MANUAL", nullable=False)
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class SystemOrderChannelProductPrice(AuditMixin, Base):
    __tablename__ = "system_order_channel_product_prices"
    __table_args__ = (UniqueConstraint("channel_id", "product_id", name="uq_system_order_channel_product_prices_channel_product"),)

    channel_id: Mapped[int] = mapped_column(ForeignKey("system_order_channels.id"), index=True, nullable=False)
    entity_id: Mapped[int | None] = mapped_column(ForeignKey("contract_entities.id"), index=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id"), index=True)
    contract_product_id: Mapped[int | None] = mapped_column(ForeignKey("contract_products.id"), index=True)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("course_products.id"), index=True, nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    base_price: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="MANUAL", nullable=False)
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class COrderFeeItem(AuditMixin, Base):
    __tablename__ = "c_order_fee_items"
    __table_args__ = (
        Index(
            "uq_c_order_fee_items_order_component",
            "order_id",
            "source_component_id",
            unique=True,
            postgresql_where=text("is_deleted IS FALSE AND source_component_id IS NOT NULL"),
            sqlite_where=text("is_deleted = 0 AND source_component_id IS NOT NULL"),
        ),
    )

    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    source_component_id: Mapped[int | None] = mapped_column(ForeignKey("course_product_fee_components.id"), index=True)
    component_code: Mapped[str] = mapped_column(String(64), nullable=False)
    component_name: Mapped[str] = mapped_column(String(100), nullable=False)
    component_type: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    paid_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    refunded_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    revenue_included: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    commission_included: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    refundable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    payable_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    payable_type: Mapped[str] = mapped_column(String(32), default="NONE", nullable=False)
    payable_status: Mapped[str] = mapped_column(String(32), default="NONE", nullable=False)
    payable_biz_type: Mapped[str | None] = mapped_column(String(64))
    payable_biz_id: Mapped[int | None] = mapped_column(Integer, index=True)
    payout_limit: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payout_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    payout_status: Mapped[str] = mapped_column(String(32), default="NONE", nullable=False)
    last_appraisal_application_id: Mapped[int | None] = mapped_column(Integer, index=True)
    last_paid_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    payee_type: Mapped[str | None] = mapped_column(String(32))
    payee_id: Mapped[int | None] = mapped_column(Integer)
    payee_name: Mapped[str | None] = mapped_column(String(200))
    payee_snapshot: Mapped[dict | None] = mapped_column(JSON)
    snapshot_json: Mapped[dict | None] = mapped_column(JSON)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class ContractEntity(AuditMixin, Base):
    __tablename__ = "contract_entities"
    __table_args__ = (UniqueConstraint("entity_code", name="uq_contract_entities_entity_code"),)

    entity_code: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    entity_name: Mapped[str] = mapped_column(String(200), nullable=False)
    enterprise_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_customers.id"), index=True)
    person_name: Mapped[str | None] = mapped_column(String(64))
    person_phone: Mapped[str | None] = mapped_column(String(32), index=True)
    person_id_type: Mapped[str | None] = mapped_column(String(32))
    person_id_no: Mapped[str | None] = mapped_column(String(64))
    organization_name: Mapped[str | None] = mapped_column(String(200))
    organization_credit_code: Mapped[str | None] = mapped_column(String(64), index=True)
    contact_name: Mapped[str | None] = mapped_column(String(64))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    source_type: Mapped[str] = mapped_column(String(32), default="CRM_CONTRACT", nullable=False)
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_channel_id: Mapped[int | None] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class SystemOrderChannelChangeRequest(AuditMixin, Base):
    __tablename__ = "system_order_channel_change_requests"
    __table_args__ = (UniqueConstraint("request_no", name="uq_system_order_channel_change_requests_no"),)

    request_no: Mapped[str] = mapped_column(String(64), nullable=False)
    request_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("system_order_channels.id"), index=True)
    channel_payload: Mapped[dict | None] = mapped_column(JSON)
    product_prices_payload: Mapped[list[dict] | None] = mapped_column(JSON)
    approval_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    applied_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    applicant_id: Mapped[int | None] = mapped_column(Integer, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class SystemSupplier(AuditMixin, Base):
    __tablename__ = "system_suppliers"
    __table_args__ = (UniqueConstraint("supplier_code", name="uq_system_suppliers_supplier_code"),)

    supplier_code: Mapped[str] = mapped_column(String(64), nullable=False)
    supplier_name: Mapped[str] = mapped_column(String(200), nullable=False)
    supplier_type: Mapped[str] = mapped_column(String(32), default="OUTSOURCED_TRAINING", nullable=False)
    unified_social_credit_code: Mapped[str | None] = mapped_column(String(64))
    contact_name: Mapped[str | None] = mapped_column(String(64))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    address: Mapped[str | None] = mapped_column(String(500))
    settlement_cycle: Mapped[str | None] = mapped_column(String(32))
    payment_account_snapshot: Mapped[dict | None] = mapped_column(JSON)
    qualification_files: Mapped[list[dict] | None] = mapped_column(JSON)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class SystemSupplierPaymentAccount(AuditMixin, Base):
    __tablename__ = "system_supplier_payment_accounts"

    supplier_id: Mapped[int] = mapped_column(ForeignKey("system_suppliers.id"), index=True, nullable=False)
    account_name: Mapped[str] = mapped_column(String(128), nullable=False)
    taxpayer_no: Mapped[str | None] = mapped_column(String(64))
    account_no: Mapped[str] = mapped_column(String(128), nullable=False)
    bank_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class SystemSupplierProductPrice(AuditMixin, Base):
    __tablename__ = "system_supplier_product_prices"
    __table_args__ = (
        UniqueConstraint("supplier_id", "product_id", "effective_start_at", name="uq_system_supplier_product_prices_supplier_product_start"),
    )

    supplier_id: Mapped[int] = mapped_column(ForeignKey("system_suppliers.id"), index=True, nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("course_products.id"), index=True, nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    supply_price: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    price_unit: Mapped[str | None] = mapped_column(String(32))
    effective_start_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    effective_end_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class Student(AuditMixin, Base):
    __tablename__ = "students"
    __table_args__ = (
        UniqueConstraint("student_no", name="uq_students_student_no"),
        UniqueConstraint("phone", name="uq_students_phone"),
    )

    student_no: Mapped[str] = mapped_column(String(64), nullable=False)
    student_name: Mapped[str] = mapped_column(String(64), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    avatar: Mapped[str | None] = mapped_column(String(255), comment="头像地址")
    email: Mapped[str | None] = mapped_column(String(128), comment="邮箱")
    id_card_no: Mapped[str | None] = mapped_column(String(32))
    gender: Mapped[str] = mapped_column(String(16), default="0", nullable=False)
    age: Mapped[int | None] = mapped_column(Integer)
    wechat: Mapped[str | None] = mapped_column(String(128))
    education_level: Mapped[str | None] = mapped_column(String(64))
    region: Mapped[str | None] = mapped_column(String(255))
    nation: Mapped[str | None] = mapped_column(String(32))
    household_region: Mapped[dict | None] = mapped_column(JSON)
    id_card_address: Mapped[str | None] = mapped_column(String(255))
    id_card_valid_period: Mapped[str | None] = mapped_column(String(64))
    id_card_front_file: Mapped[dict | None] = mapped_column(JSON)
    id_card_back_file: Mapped[dict | None] = mapped_column(JSON)
    id_card_ocr_status: Mapped[str | None] = mapped_column(String(32))
    id_card_ocr_raw: Mapped[dict | None] = mapped_column(JSON)
    id_card_ocr_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    school_name: Mapped[str | None] = mapped_column(String(128))
    graduation_date: Mapped[str | None] = mapped_column(String(32))
    education_certificate_file: Mapped[dict | None] = mapped_column(JSON)
    education_certificate_ocr_status: Mapped[str | None] = mapped_column(String(32))
    education_certificate_ocr_raw: Mapped[dict | None] = mapped_column(JSON)
    education_certificate_ocr_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    candidate_photo_file: Mapped[dict | None] = mapped_column(JSON, comment="考生照片附件")
    is_employed: Mapped[bool | None] = mapped_column(Boolean)
    company_name: Mapped[str | None] = mapped_column(String(128))
    company_post: Mapped[str | None] = mapped_column(String(128))
    contact_address: Mapped[str | None] = mapped_column(String(255))
    student_status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True, nullable=False)
    latest_order_id: Mapped[int | None] = mapped_column(Integer, index=True)
    first_enrolled_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    last_enrolled_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    order_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    recruiter_id: Mapped[int | None] = mapped_column(Integer)
    source_owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_type: Mapped[str | None] = mapped_column(String(64))
    source_detail: Mapped[str | None] = mapped_column(String(255))
    legacy_primary_student_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_student_ids: Mapped[list[int] | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class StudentTodoTask(AuditMixin, Base):
    """Store one learner-side actionable todo task."""

    __tablename__ = "student_todo_tasks"
    __table_args__ = (
        UniqueConstraint("task_no", name="uq_student_todo_tasks_task_no"),
        Index("ix_student_todo_tasks_student_status_created", "student_id", "status", "created_at"),
        Index("ix_student_todo_tasks_order_status_type", "order_id", "status", "task_type"),
        Index("ix_student_todo_tasks_source_type_id_type", "source_biz_type", "source_biz_id", "task_type"),
        Index("ix_student_todo_tasks_status_due", "status", "due_at"),
    )

    task_no: Mapped[str] = mapped_column(String(64), nullable=False, comment="待办编号")
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True, nullable=False, comment="学员ID")
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True, comment="订单ID")
    task_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False, comment="待办类型")
    title: Mapped[str] = mapped_column(String(255), nullable=False, comment="待办标题")
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="待办内容")
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False, comment="待办状态")
    priority: Mapped[str] = mapped_column(String(32), default="NORMAL", index=True, nullable=False, comment="优先级")
    due_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="截止时间")
    source_module: Mapped[str | None] = mapped_column(String(64), comment="来源模块")
    source_biz_type: Mapped[str | None] = mapped_column(String(64), index=True, comment="来源业务类型")
    source_biz_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="来源业务ID")
    action_type: Mapped[str | None] = mapped_column(String(64), comment="办理动作类型")
    action_url: Mapped[str | None] = mapped_column(String(500), comment="办理跳转地址")
    payload: Mapped[dict | None] = mapped_column(JSON, comment="扩展数据")
    read_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="查看时间")
    submitted_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="提交时间")
    completed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="完成时间")
    canceled_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="取消时间")
    expired_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="逾期时间")
    cancel_reason: Mapped[str | None] = mapped_column(Text, comment="取消原因")
    last_urged_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="最近催办时间")
    urge_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="催办次数")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class StudentTodoEvent(AuditMixin, Base):
    """Store one state or operation event for a learner todo task."""

    __tablename__ = "student_todo_events"

    task_id: Mapped[int] = mapped_column(ForeignKey("student_todo_tasks.id"), index=True, nullable=False, comment="待办任务ID")
    event_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False, comment="事件类型")
    from_status: Mapped[str | None] = mapped_column(String(32), comment="变更前状态")
    to_status: Mapped[str | None] = mapped_column(String(32), comment="变更后状态")
    actor_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False, comment="操作人类型")
    actor_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="操作人ID")
    actor_name: Mapped[str | None] = mapped_column(String(128), comment="操作人名称")
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="事件内容")
    payload: Mapped[dict | None] = mapped_column(JSON, comment="扩展数据")


class StudentTodoDeliveryLog(AuditMixin, Base):
    """Store one delivery attempt for a learner todo task."""

    __tablename__ = "student_todo_delivery_logs"

    task_id: Mapped[int] = mapped_column(ForeignKey("student_todo_tasks.id"), index=True, nullable=False, comment="待办任务ID")
    channel: Mapped[str] = mapped_column(String(32), index=True, nullable=False, comment="投递渠道")
    send_status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, comment="发送状态")
    receiver_student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True, nullable=False, comment="接收学员ID")
    external_receiver: Mapped[str | None] = mapped_column(String(255), comment="外部接收人")
    payload: Mapped[dict | None] = mapped_column(JSON, comment="请求报文")
    response: Mapped[dict | None] = mapped_column(JSON, comment="响应报文")
    error_message: Mapped[str | None] = mapped_column(Text, comment="错误信息")
    sent_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="发送时间")
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="重试次数")


class StudentChangeApplication(AuditMixin, Base):
    """Store one pending or finished student profile change approval."""

    __tablename__ = "student_change_applications"
    __table_args__ = (UniqueConstraint("application_no", name="uq_student_change_applications_no"),)

    application_no: Mapped[str] = mapped_column(String(64), nullable=False)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True, nullable=False)
    student_no_snapshot: Mapped[str | None] = mapped_column(String(64))
    student_name_snapshot: Mapped[str | None] = mapped_column(String(64))
    phone_snapshot: Mapped[str | None] = mapped_column(String(32))
    id_card_no_snapshot: Mapped[str | None] = mapped_column(String(32))
    application_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    before_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    after_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    diff_items: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    change_reason: Mapped[str] = mapped_column(Text, nullable=False)
    conflict_reason: Mapped[str | None] = mapped_column(Text)
    applied_at: Mapped[str | None] = mapped_column(String(64))
    approved_at: Mapped[str | None] = mapped_column(String(64))
    rejected_at: Mapped[str | None] = mapped_column(String(64))
    canceled_at: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CContract(AuditMixin, Base):
    __tablename__ = "c_contracts"

    contract_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    contract_name: Mapped[str] = mapped_column(String(200), nullable=False)
    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True, nullable=False)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id"), index=True)
    template_id: Mapped[int | None] = mapped_column(ForeignKey("c_contract_templates.id"))
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    standard_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    has_special_terms: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    special_terms: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(128))
    sign_method: Mapped[str] = mapped_column(String(32), default="E_SIGN", nullable=False)
    sign_status: Mapped[str] = mapped_column(String(32), default="UNSIGNED", nullable=False)
    sign_token_hash: Mapped[str | None] = mapped_column(String(128), index=True)
    sign_url_expires_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    sign_initiated_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    approved_at: Mapped[str | None] = mapped_column(String(64))
    signed_at: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CContractSignature(AuditMixin, Base):
    __tablename__ = "c_contract_signatures"

    contract_id: Mapped[int] = mapped_column(ForeignKey("c_contracts.id"), index=True, nullable=False)
    signer_type: Mapped[str] = mapped_column(String(32), default="STUDENT", nullable=False)
    signer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    signer_phone: Mapped[str | None] = mapped_column(String(32), index=True)
    signature_type: Mapped[str] = mapped_column(String(32), default="HANDWRITING", nullable=False)
    signature_text: Mapped[str | None] = mapped_column(String(128))
    signature_image_url: Mapped[str | None] = mapped_column(String(2000))
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    read_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    signed_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    sign_ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(1000))


class CContractAccessLog(AuditMixin, Base):
    __tablename__ = "c_contract_access_logs"

    contract_id: Mapped[int] = mapped_column(ForeignKey("c_contracts.id"), index=True, nullable=False)
    access_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    access_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(1000))
    extra: Mapped[dict | None] = mapped_column(JSON)


class CContractFile(AuditMixin, Base):
    __tablename__ = "c_contract_files"

    contract_id: Mapped[int] = mapped_column(ForeignKey("c_contracts.id"), index=True, nullable=False)
    file_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(32), default="QINIU", nullable=False)
    bucket_type: Mapped[str] = mapped_column(String(32), default="PRIVATE", nullable=False)
    file_key: Mapped[str | None] = mapped_column(String(500))
    file_url: Mapped[str | None] = mapped_column(String(500))
    file_hash: Mapped[str | None] = mapped_column(String(128))
    created_by: Mapped[int | None] = mapped_column(Integer)


class CPaymentRecord(AuditMixin, Base):
    __tablename__ = "c_payment_records"

    payment_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    target_type: Mapped[str | None] = mapped_column(String(32), index=True)
    target_id: Mapped[int | None] = mapped_column(Integer, index=True)
    target_no: Mapped[str | None] = mapped_column(String(64))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True, nullable=False)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("c_contracts.id"), index=True)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    pay_method: Mapped[str | None] = mapped_column(String(32))
    transaction_no: Mapped[str | None] = mapped_column(String(128))
    paid_at: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="PAID", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CPaymentOrder(AuditMixin, Base):
    __tablename__ = "c_payment_orders"
    __table_args__ = (
        UniqueConstraint("payment_no", name="uq_c_payment_orders_payment_no"),
        UniqueConstraint("bill_no", name="uq_c_payment_orders_bill_no"),
        UniqueConstraint("qr_code_id", name="uq_c_payment_orders_qr_code_id"),
        UniqueConstraint("notify_id", name="uq_c_payment_orders_notify_id"),
    )

    payment_no: Mapped[str] = mapped_column(String(64), nullable=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    target_type: Mapped[str | None] = mapped_column(String(32), index=True)
    target_id: Mapped[int | None] = mapped_column(Integer, index=True)
    target_no: Mapped[str | None] = mapped_column(String(64))
    business_subject_id: Mapped[int | None] = mapped_column(ForeignKey("system_business_subjects.id"), index=True)
    business_subject_name: Mapped[str | None] = mapped_column(String(128))
    business_subject_snapshot: Mapped[dict | None] = mapped_column(JSON)
    payment_config_id: Mapped[int | None] = mapped_column(ForeignKey("system_payment_channel_configs.id"), index=True)
    payment_config_snapshot: Mapped[dict | None] = mapped_column(JSON)
    provider: Mapped[str] = mapped_column(String(32), default="CHINAUMS", nullable=False)
    channel: Mapped[str] = mapped_column(String(32), default="BILLS_QR", nullable=False)
    bill_no: Mapped[str] = mapped_column(String(64), nullable=False)
    bill_date: Mapped[str] = mapped_column(String(32), nullable=False)
    qr_code_id: Mapped[str] = mapped_column(String(64), nullable=False)
    bill_qrcode: Mapped[str | None] = mapped_column(Text)
    amount_cent: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="INIT", index=True, nullable=False)
    expire_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    notify_id: Mapped[str | None] = mapped_column(String(64))
    seq_id: Mapped[str | None] = mapped_column(String(64))
    pay_seq_id: Mapped[str | None] = mapped_column(String(64))
    target_order_id: Mapped[str | None] = mapped_column(String(64))
    target_sys: Mapped[str | None] = mapped_column(String(32))
    request_payload: Mapped[dict | None] = mapped_column(JSON)
    response_payload: Mapped[dict | None] = mapped_column(JSON)
    notify_payload: Mapped[dict | None] = mapped_column(JSON)
    closed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CPaymentNotification(AuditMixin, Base):
    __tablename__ = "c_payment_notifications"
    __table_args__ = (UniqueConstraint("notify_id", name="uq_c_payment_notifications_notify_id"),)

    payment_order_id: Mapped[int | None] = mapped_column(ForeignKey("c_payment_orders.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="CHINAUMS", nullable=False)
    notify_id: Mapped[str] = mapped_column(String(64), nullable=False)
    bill_no: Mapped[str | None] = mapped_column(String(64), index=True)
    sign_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    process_status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    bill_status: Mapped[str | None] = mapped_column(String(32), index=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class HanlianAcademyStudentSyncRecord(AuditMixin, Base):
    """Store one Hanlian Academy paid-student synchronization attempt."""

    __tablename__ = "hanlian_academy_student_sync_records"

    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    order_no: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    student_name: Mapped[str | None] = mapped_column(String(128))
    phone: Mapped[str | None] = mapped_column(String(32), index=True)
    sync_scene: Mapped[str] = mapped_column(String(32), default="PAID_ORDER", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    endpoint_url: Mapped[str | None] = mapped_column(String(500))
    request_payload: Mapped[dict | None] = mapped_column(JSON)
    response_payload: Mapped[dict | None] = mapped_column(JSON)
    response_code: Mapped[str | None] = mapped_column(String(64))
    response_message: Mapped[str | None] = mapped_column(String(500))
    student_sync_success: Mapped[bool | None] = mapped_column(Boolean, default=None, comment="学员信息是否同步成功")
    product_sync_success: Mapped[bool | None] = mapped_column(Boolean, default=None, comment="产品信息是否同步成功")
    last_error: Mapped[str | None] = mapped_column(Text)
    last_synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CPaymentRefund(AuditMixin, Base):
    __tablename__ = "c_payment_refunds"
    __table_args__ = (UniqueConstraint("refund_no", name="uq_c_payment_refunds_refund_no"),)

    payment_order_id: Mapped[int] = mapped_column(ForeignKey("c_payment_orders.id"), index=True, nullable=False)
    refund_no: Mapped[str] = mapped_column(String(64), nullable=False)
    refund_amount_cent: Mapped[int] = mapped_column(Integer, nullable=False)
    refund_status: Mapped[str] = mapped_column(String(32), default="INIT", index=True, nullable=False)
    refund_reason: Mapped[str | None] = mapped_column(Text)
    bill_no: Mapped[str | None] = mapped_column(String(64), index=True)
    refund_bill_no: Mapped[str | None] = mapped_column(String(64))
    request_payload: Mapped[dict | None] = mapped_column(JSON)
    response_payload: Mapped[dict | None] = mapped_column(JSON)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceFundLedger(AuditMixin, Base):
    __tablename__ = "finance_fund_ledgers"
    __table_args__ = (UniqueConstraint("ledger_no", name="uq_finance_fund_ledgers_ledger_no"),)

    ledger_no: Mapped[str] = mapped_column(String(64), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    occurred_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    biz_type: Mapped[str | None] = mapped_column(String(64))
    source_table: Mapped[str | None] = mapped_column(String(64))
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_no: Mapped[str | None] = mapped_column(String(64))
    counterparty_type: Mapped[str | None] = mapped_column(String(32))
    counterparty_id: Mapped[int | None] = mapped_column(Integer)
    counterparty_name: Mapped[str | None] = mapped_column(String(200))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    enterprise_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_customers.id"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("c_contracts.id"), index=True)
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("system_order_channels.id"), index=True)
    pay_method: Mapped[str | None] = mapped_column(String(32))
    pay_channel: Mapped[str | None] = mapped_column(String(64))
    account_name: Mapped[str | None] = mapped_column(String(128))
    account_no_masked: Mapped[str | None] = mapped_column(String(64))
    transaction_no: Mapped[str | None] = mapped_column(String(128), index=True)
    match_status: Mapped[str] = mapped_column(String(32), default="UNMATCHED", index=True, nullable=False)
    confirm_status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    settled_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    unsettled_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    reversal_of_id: Mapped[int | None] = mapped_column(Integer, index=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceReceivable(AuditMixin, Base):
    __tablename__ = "finance_receivables"
    __table_args__ = (UniqueConstraint("receivable_no", name="uq_finance_receivables_receivable_no"),)

    receivable_no: Mapped[str] = mapped_column(String(64), nullable=False)
    receivable_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_table: Mapped[str | None] = mapped_column(String(64))
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_no: Mapped[str | None] = mapped_column(String(64))
    payer_type: Mapped[str | None] = mapped_column(String(32))
    payer_id: Mapped[int | None] = mapped_column(Integer)
    payer_name: Mapped[str | None] = mapped_column(String(200))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    enterprise_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_customers.id"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("c_contracts.id"), index=True)
    total_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    received_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    outstanding_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    due_date: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    last_received_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    close_reason: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    payment_method: Mapped[str | None] = mapped_column(String(32), index=True)
    approval_instance_id: Mapped[int | None] = mapped_column(Integer, index=True)
    fund_ledger_id: Mapped[int | None] = mapped_column(Integer, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceFundLedgerAllocation(AuditMixin, Base):
    __tablename__ = "finance_fund_ledger_allocations"
    __table_args__ = (
        UniqueConstraint(
            "fund_ledger_id",
            "target_type",
            "target_id",
            "allocation_source_type",
            "allocation_source_id",
            name="uq_finance_fund_ledger_allocations_source",
        ),
    )

    fund_ledger_id: Mapped[int] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True, nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    target_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    target_no: Mapped[str | None] = mapped_column(String(64))
    allocated_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    allocated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    allocated_by: Mapped[int | None] = mapped_column(Integer, index=True)
    allocation_source_type: Mapped[str] = mapped_column(String(64), default="DIRECT", index=True, nullable=False)
    allocation_source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    ledger_amount_snapshot: Mapped[float | None] = mapped_column(Numeric(18, 2))
    ledger_unsettled_before: Mapped[float | None] = mapped_column(Numeric(18, 2))
    ledger_unsettled_after: Mapped[float | None] = mapped_column(Numeric(18, 2))
    target_outstanding_before: Mapped[float | None] = mapped_column(Numeric(18, 2))
    target_outstanding_after: Mapped[float | None] = mapped_column(Numeric(18, 2))
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceInvoiceApprovalRequest(AuditMixin, Base):
    __tablename__ = "finance_invoice_approval_requests"
    __table_args__ = (UniqueConstraint("request_no", name="uq_finance_invoice_approval_requests_no"),)

    request_no: Mapped[str] = mapped_column(String(64), nullable=False)
    application_mode: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    batch_invoice_mode: Mapped[str | None] = mapped_column(String(32))
    source_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    source_table: Mapped[str | None] = mapped_column(String(64))
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_no: Mapped[str | None] = mapped_column(String(64))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id"), index=True)
    fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    enterprise_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_customers.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    invoice_title: Mapped[str] = mapped_column(String(200), nullable=False)
    title_type: Mapped[str] = mapped_column(String(32), default="PERSONAL", nullable=False)
    tax_no: Mapped[str | None] = mapped_column(String(64))
    person_id_no: Mapped[str | None] = mapped_column(String(64))
    invoice_type: Mapped[str] = mapped_column(String(32), nullable=False)
    buyer_address: Mapped[str | None] = mapped_column(String(300))
    buyer_phone: Mapped[str | None] = mapped_column(String(64))
    buyer_bank_name: Mapped[str | None] = mapped_column(String(200))
    buyer_bank_account: Mapped[str | None] = mapped_column(String(128))
    buyer_email: Mapped[str | None] = mapped_column(String(200))
    buyer_mobile: Mapped[str | None] = mapped_column(String(64))
    invoice_subject_id: Mapped[int | None] = mapped_column(ForeignKey("system_business_subjects.id"), index=True)
    invoice_subject_name: Mapped[str | None] = mapped_column(String(200))
    invoice_subject_snapshot: Mapped[dict | None] = mapped_column(JSON)
    seller_tax_no_snapshot: Mapped[str | None] = mapped_column(String(64))
    seller_address_snapshot: Mapped[str | None] = mapped_column(String(300))
    seller_phone_snapshot: Mapped[str | None] = mapped_column(String(64))
    seller_bank_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    seller_bank_account_snapshot: Mapped[str | None] = mapped_column(String(128))
    received_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    issued_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    approving_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    available_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    requested_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    advance_invoice: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    advance_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    advance_reason: Mapped[str | None] = mapped_column(Text)
    approval_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    application_id: Mapped[int | None] = mapped_column(Integer, index=True)
    applicant_id: Mapped[int | None] = mapped_column(Integer, index=True)
    applied_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    converted_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceInvoiceApprovalRequestItem(AuditMixin, Base):
    __tablename__ = "finance_invoice_approval_request_items"

    request_id: Mapped[int] = mapped_column(ForeignKey("finance_invoice_approval_requests.id"), index=True, nullable=False)
    item_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    source_table: Mapped[str | None] = mapped_column(String(64))
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_no: Mapped[str | None] = mapped_column(String(64))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    order_no: Mapped[str | None] = mapped_column(String(64))
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id"), index=True)
    contract_no: Mapped[str | None] = mapped_column(String(64))
    fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    ledger_no: Mapped[str | None] = mapped_column(String(64))
    allocation_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledger_allocations.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    student_name_snapshot: Mapped[str | None] = mapped_column(String(128))
    phone_snapshot: Mapped[str | None] = mapped_column(String(32))
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    customer_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    enterprise_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_customers.id"), index=True)
    enterprise_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    product_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    received_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    issued_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    approving_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    available_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    requested_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceInvoiceApplication(AuditMixin, Base):
    __tablename__ = "finance_invoice_applications"
    __table_args__ = (UniqueConstraint("application_no", name="uq_finance_invoice_applications_no"),)

    application_no: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[int] = mapped_column(ForeignKey("finance_invoice_approval_requests.id"), index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    application_mode: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    batch_invoice_mode: Mapped[str | None] = mapped_column(String(32))
    source_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    source_table: Mapped[str | None] = mapped_column(String(64))
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_no: Mapped[str | None] = mapped_column(String(64))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id"), index=True)
    fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    enterprise_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_customers.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    invoice_title: Mapped[str] = mapped_column(String(200), nullable=False)
    title_type: Mapped[str] = mapped_column(String(32), default="PERSONAL", nullable=False)
    tax_no: Mapped[str | None] = mapped_column(String(64))
    person_id_no: Mapped[str | None] = mapped_column(String(64))
    invoice_type: Mapped[str] = mapped_column(String(32), nullable=False)
    buyer_address: Mapped[str | None] = mapped_column(String(300))
    buyer_phone: Mapped[str | None] = mapped_column(String(64))
    buyer_bank_name: Mapped[str | None] = mapped_column(String(200))
    buyer_bank_account: Mapped[str | None] = mapped_column(String(128))
    buyer_email: Mapped[str | None] = mapped_column(String(200))
    buyer_mobile: Mapped[str | None] = mapped_column(String(64))
    invoice_subject_id: Mapped[int | None] = mapped_column(ForeignKey("system_business_subjects.id"), index=True)
    invoice_subject_name: Mapped[str | None] = mapped_column(String(200))
    invoice_subject_snapshot: Mapped[dict | None] = mapped_column(JSON)
    seller_tax_no_snapshot: Mapped[str | None] = mapped_column(String(64))
    seller_address_snapshot: Mapped[str | None] = mapped_column(String(300))
    seller_phone_snapshot: Mapped[str | None] = mapped_column(String(64))
    seller_bank_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    seller_bank_account_snapshot: Mapped[str | None] = mapped_column(String(128))
    invoice_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    issued_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING_ISSUE", index=True, nullable=False)
    invoice_no: Mapped[str | None] = mapped_column(String(128), index=True)
    invoice_code: Mapped[str | None] = mapped_column(String(128))
    issued_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    issuer_id: Mapped[int | None] = mapped_column(Integer, index=True)
    invoice_files: Mapped[list[dict] | None] = mapped_column(JSON)
    external_platform: Mapped[str | None] = mapped_column(String(32))
    external_serial_no: Mapped[str | None] = mapped_column(String(64), index=True)
    external_request_id: Mapped[str | None] = mapped_column(String(64), index=True)
    external_status: Mapped[str] = mapped_column(String(32), default="NOT_SUBMITTED", index=True, nullable=False)
    external_error_code: Mapped[str | None] = mapped_column(String(128))
    external_error_message: Mapped[str | None] = mapped_column(Text)
    e_invoice_url: Mapped[str | None] = mapped_column(Text)
    invoice_qr_code: Mapped[str | None] = mapped_column(Text)
    pdf_status: Mapped[str] = mapped_column(String(32), default="NOT_REQUESTED", index=True, nullable=False)
    pdf_fetched_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    student_mobile_snapshot: Mapped[str | None] = mapped_column(String(64))
    red_confirm_uuid: Mapped[str | None] = mapped_column(String(64))
    red_info_no: Mapped[str | None] = mapped_column(String(128))
    red_issue_reason: Mapped[str | None] = mapped_column(String(16))
    red_flushed_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    red_flush_status: Mapped[str | None] = mapped_column(String(32), index=True)
    red_flush_reason: Mapped[str | None] = mapped_column(Text)
    red_flush_invoice_no: Mapped[str | None] = mapped_column(String(128))
    red_flush_files: Mapped[list[dict] | None] = mapped_column(JSON)
    red_flushed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    red_flushed_by: Mapped[int | None] = mapped_column(Integer)
    voided_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(Text)
    voided_by: Mapped[int | None] = mapped_column(Integer)
    exception_reason: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceInvoiceApplicationItem(AuditMixin, Base):
    __tablename__ = "finance_invoice_application_items"

    application_id: Mapped[int] = mapped_column(ForeignKey("finance_invoice_applications.id"), index=True, nullable=False)
    request_item_id: Mapped[int | None] = mapped_column(ForeignKey("finance_invoice_approval_request_items.id"), index=True)
    item_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    source_table: Mapped[str | None] = mapped_column(String(64))
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_no: Mapped[str | None] = mapped_column(String(64))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    order_no: Mapped[str | None] = mapped_column(String(64))
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id"), index=True)
    contract_no: Mapped[str | None] = mapped_column(String(64))
    fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    ledger_no: Mapped[str | None] = mapped_column(String(64))
    allocation_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledger_allocations.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    student_name_snapshot: Mapped[str | None] = mapped_column(String(128))
    phone_snapshot: Mapped[str | None] = mapped_column(String(32))
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    customer_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    enterprise_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_customers.id"), index=True)
    enterprise_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    product_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    invoice_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    issued_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    red_flushed_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceInvoiceAdjustmentRecord(AuditMixin, Base):
    __tablename__ = "finance_invoice_adjustment_records"
    __table_args__ = (UniqueConstraint("adjustment_no", name="uq_finance_invoice_adjustment_records_no"),)

    application_id: Mapped[int] = mapped_column(ForeignKey("finance_invoice_applications.id"), index=True, nullable=False)
    adjustment_no: Mapped[str] = mapped_column(String(64), nullable=False)
    adjustment_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(32), default="MANUAL", index=True, nullable=False)
    trigger_source_table: Mapped[str | None] = mapped_column(String(64))
    trigger_source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    trigger_source_no: Mapped[str | None] = mapped_column(String(64))
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    original_invoice_no: Mapped[str | None] = mapped_column(String(128))
    adjustment_invoice_no: Mapped[str | None] = mapped_column(String(128))
    reason: Mapped[str | None] = mapped_column(Text)
    files: Mapped[list[dict] | None] = mapped_column(JSON)
    external_serial_no: Mapped[str | None] = mapped_column(String(64), index=True)
    external_request_id: Mapped[str | None] = mapped_column(String(64), index=True)
    external_status: Mapped[str] = mapped_column(String(32), default="NOT_SUBMITTED", index=True, nullable=False)
    external_error_code: Mapped[str | None] = mapped_column(String(128))
    external_error_message: Mapped[str | None] = mapped_column(Text)
    red_confirm_uuid: Mapped[str | None] = mapped_column(String(64))
    red_info_no: Mapped[str | None] = mapped_column(String(128))
    red_issue_reason: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(32), default="DONE", index=True, nullable=False)
    processed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    processed_by: Mapped[int | None] = mapped_column(Integer, index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceInvoiceExternalRecord(AuditMixin, Base):
    __tablename__ = "finance_invoice_external_records"

    application_id: Mapped[int] = mapped_column(ForeignKey("finance_invoice_applications.id"), index=True, nullable=False)
    adjustment_id: Mapped[int | None] = mapped_column(ForeignKey("finance_invoice_adjustment_records.id"), index=True)
    operation_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    external_platform: Mapped[str] = mapped_column(String(32), default="FAPIAOYUN", nullable=False)
    serial_no: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    request_payload: Mapped[dict | None] = mapped_column(JSON)
    response_payload: Mapped[dict | None] = mapped_column(JSON)
    callback_payload: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(128))
    error_message: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    submitted_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceSupplierExpense(AuditMixin, Base):
    __tablename__ = "finance_supplier_expenses"
    __table_args__ = (UniqueConstraint("source_table", "source_id", name="uq_finance_supplier_expenses_source"),)

    expense_no: Mapped[str] = mapped_column(String(64), nullable=False)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("finance_supplier_expense_applications.id"), index=True)
    application_item_id: Mapped[int | None] = mapped_column(ForeignKey("finance_supplier_expense_application_items.id"), index=True)
    source_table: Mapped[str] = mapped_column(String(64), default="c_orders", nullable=False)
    source_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    source_no: Mapped[str | None] = mapped_column(String(64))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    order_no: Mapped[str | None] = mapped_column(String(64))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    student_name_snapshot: Mapped[str | None] = mapped_column(String(128))
    phone_snapshot: Mapped[str | None] = mapped_column(String(32))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    product_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("system_suppliers.id"), index=True)
    supplier_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    supplier_product_price_id: Mapped[int | None] = mapped_column(ForeignKey("system_supplier_product_prices.id"), index=True)
    payee_account_id: Mapped[int | None] = mapped_column(ForeignKey("system_supplier_payment_accounts.id"), index=True)
    payee_account_snapshot: Mapped[dict | None] = mapped_column(JSON)
    default_payable_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    actual_payable_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    paid_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    payment_status: Mapped[str] = mapped_column(String(32), default="PENDING_PAYMENT", index=True, nullable=False)
    paid_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    processor_id: Mapped[int | None] = mapped_column(Integer, index=True)
    fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceSupplierExpenseApplication(AuditMixin, Base):
    __tablename__ = "finance_supplier_expense_applications"
    __table_args__ = (UniqueConstraint("application_no", name="uq_finance_supplier_expense_applications_no"),)

    application_no: Mapped[str] = mapped_column(String(64), nullable=False)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("system_suppliers.id"), index=True, nullable=False)
    supplier_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    payee_account_id: Mapped[int | None] = mapped_column(ForeignKey("system_supplier_payment_accounts.id"), index=True)
    payee_account_snapshot: Mapped[dict | None] = mapped_column(JSON)
    order_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    payment_status: Mapped[str] = mapped_column(String(32), default="PENDING_PAYMENT", index=True, nullable=False)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceSupplierExpenseApplicationItem(AuditMixin, Base):
    __tablename__ = "finance_supplier_expense_application_items"

    application_id: Mapped[int] = mapped_column(ForeignKey("finance_supplier_expense_applications.id"), index=True, nullable=False)
    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    order_no: Mapped[str] = mapped_column(String(64), nullable=False)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    student_name_snapshot: Mapped[str | None] = mapped_column(String(128))
    phone_snapshot: Mapped[str | None] = mapped_column(String(32))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    product_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    supplier_product_price_id: Mapped[int | None] = mapped_column(ForeignKey("system_supplier_product_prices.id"), index=True)
    default_payable_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    actual_payable_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    expense_id: Mapped[int | None] = mapped_column(ForeignKey("finance_supplier_expenses.id"), index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceRefundApplication(AuditMixin, Base):
    __tablename__ = "finance_refund_applications"
    __table_args__ = (UniqueConstraint("application_no", name="uq_finance_refund_applications_no"),)

    application_no: Mapped[str] = mapped_column(String(64), nullable=False)
    refund_biz_type: Mapped[str | None] = mapped_column(String(32))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    order_no: Mapped[str | None] = mapped_column(String(64))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    refund_source_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    refund_method: Mapped[str] = mapped_column(String(32), nullable=False)
    refund_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    refundable_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    paid_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    refund_sku_items: Mapped[list[dict] | None] = mapped_column(JSON)
    refund_reason: Mapped[str] = mapped_column(Text, nullable=False)
    original_invoice_no: Mapped[str | None] = mapped_column(String(128), comment="原始发票号码")
    attachment_files: Mapped[list[dict] | None] = mapped_column(JSON, comment="退款申请附件")
    convert_to_refund_student: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    refund_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    payment_status: Mapped[str] = mapped_column(String(32), default="PENDING_PAYMENT", index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    payment_order_id: Mapped[int | None] = mapped_column(Integer, index=True)
    payment_refund_id: Mapped[int | None] = mapped_column(Integer, index=True)
    fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("system_suppliers.id"), index=True)
    supplier_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    supplier_expense_id: Mapped[int | None] = mapped_column(ForeignKey("finance_supplier_expenses.id"), index=True)
    supplier_refund_receivable_id: Mapped[int | None] = mapped_column(ForeignKey("finance_receivables.id"), index=True)
    supplier_price_snapshot: Mapped[float | None] = mapped_column(Numeric(18, 2))
    supplier_refund_default_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    supplier_refund_actual_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    supplier_refund_confirmed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    supplier_refund_processor_id: Mapped[int | None] = mapped_column(Integer)
    unable_recover_rebate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否无法追回返费")
    unable_recover_rebate_files: Mapped[list[dict] | None] = mapped_column(JSON, comment="无法追回返费特殊说明文件")
    rebate_recovery_receivable_id: Mapped[int | None] = mapped_column(ForeignKey("finance_receivables.id"), index=True, comment="返费追回应收ID")
    finance_processed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    finance_processor_id: Mapped[int | None] = mapped_column(Integer)
    finance_remark: Mapped[str | None] = mapped_column(Text)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


COrderRefundApplication = FinanceRefundApplication


class COrderProductChangeApplication(AuditMixin, Base):
    __tablename__ = "c_order_product_change_applications"
    __table_args__ = (UniqueConstraint("application_no", name="uq_c_order_product_change_applications_no"),)

    application_no: Mapped[str] = mapped_column(String(64), nullable=False)
    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    order_no: Mapped[str] = mapped_column(String(64), nullable=False)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    source_product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    source_product_name: Mapped[str | None] = mapped_column(String(200))
    source_certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True)
    source_certificate_name: Mapped[str | None] = mapped_column(String(200))
    target_product_id: Mapped[int] = mapped_column(ForeignKey("course_products.id"), index=True, nullable=False)
    target_product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    target_certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True)
    target_certificate_name: Mapped[str | None] = mapped_column(String(200))
    source_fee_items_snapshot: Mapped[list[dict] | None] = mapped_column(JSON)
    target_fee_items_snapshot: Mapped[list[dict] | None] = mapped_column(JSON)
    fee_diff_items: Mapped[list[dict] | None] = mapped_column(JSON)
    source_total_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    target_total_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    deal_price: Mapped[float | None] = mapped_column(Numeric(18, 2))
    total_diff_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    revenue_diff_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    commission_diff_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    refundable_diff_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    extra_payment_before_discount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    discount_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    discount_reason: Mapped[str | None] = mapped_column(Text)
    discount_snapshot: Mapped[dict | None] = mapped_column(JSON)
    extra_payment_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    refund_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    actual_refundable_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    blocked_refund_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    performance_base_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    risk_flags: Mapped[list[str] | None] = mapped_column(JSON)
    risk_snapshot: Mapped[dict | None] = mapped_column(JSON)
    internal_referrer_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True)
    internal_referrer_name_snapshot: Mapped[str | None] = mapped_column(String(100))
    internal_referrer_department_id: Mapped[int | None] = mapped_column(Integer)
    internal_referrer_department_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    special_approval_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    change_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    extra_payment_order_id: Mapped[int | None] = mapped_column(ForeignKey("c_payment_orders.id"), index=True)
    extra_fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    refund_application_id: Mapped[int | None] = mapped_column(ForeignKey("finance_refund_applications.id"), index=True)
    target_order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True, comment="产品变更生成的新订单ID")
    target_order_no: Mapped[str | None] = mapped_column(String(64), comment="产品变更生成的新订单编号")
    applied_mode: Mapped[str | None] = mapped_column(String(32), comment="产品变更生效模式")
    deal_pay_method: Mapped[str | None] = mapped_column(String(32), comment="产品变更补款支付方式")
    payment_business_subject_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="产品变更在线支付主体ID")
    payment_business_subject_name: Mapped[str | None] = mapped_column(String(128), comment="产品变更在线支付主体名称")
    payment_business_subject_snapshot: Mapped[dict | None] = mapped_column(JSON, comment="产品变更在线支付主体快照")
    receipt_account_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="产品变更对公转账到账账户ID")
    receipt_account_snapshot: Mapped[dict | None] = mapped_column(JSON, comment="产品变更对公转账到账账户快照")
    payment_refund_id: Mapped[int | None] = mapped_column(Integer, index=True)
    applied_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    applied_by: Mapped[int | None] = mapped_column(Integer)
    change_reason: Mapped[str] = mapped_column(Text, nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class COrderStudentReplacementApplication(AuditMixin, Base):
    """Store one C-order student replacement approval application."""

    __tablename__ = "c_order_student_replacement_applications"
    __table_args__ = (UniqueConstraint("application_no", name="uq_c_order_student_replacement_applications_no"),)

    application_no: Mapped[str] = mapped_column(String(64), nullable=False)
    source_order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    source_order_no: Mapped[str] = mapped_column(String(64), nullable=False)
    source_student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    source_student_name_snapshot: Mapped[str | None] = mapped_column(String(128))
    source_phone_snapshot: Mapped[str | None] = mapped_column(String(32))
    target_order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    target_student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    target_student_name: Mapped[str] = mapped_column(String(64), nullable=False)
    target_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id_card_no: Mapped[str] = mapped_column(String(32), nullable=False)
    target_gender: Mapped[str] = mapped_column(String(16), default="0", nullable=False)
    target_age: Mapped[int | None] = mapped_column(Integer)
    target_wechat: Mapped[str | None] = mapped_column(String(128))
    target_education_level: Mapped[str | None] = mapped_column(String(64))
    target_region: Mapped[str | None] = mapped_column(String(255))
    target_is_employed: Mapped[bool | None] = mapped_column(Boolean)
    target_company_name: Mapped[str | None] = mapped_column(String(128))
    target_company_post: Mapped[str | None] = mapped_column(String(128))
    target_contact_address: Mapped[str | None] = mapped_column(String(255))
    application_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    before_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    after_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    replacement_reason: Mapped[str] = mapped_column(Text, nullable=False)
    conflict_reason: Mapped[str | None] = mapped_column(Text)
    applied_at: Mapped[str | None] = mapped_column(String(64))
    approved_at: Mapped[str | None] = mapped_column(String(64))
    rejected_at: Mapped[str | None] = mapped_column(String(64))
    canceled_at: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class COrderPerformanceAttribution(AuditMixin, Base):
    __tablename__ = "c_order_performance_attributions"
    __table_args__ = (
        UniqueConstraint(
            "source_type",
            "source_id",
            "attribution_role",
            "user_id",
            "reversal_of_id",
            name="uq_c_order_performance_attributions_source_user",
        ),
    )

    attribution_no: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    order_no: Mapped[str] = mapped_column(String(64), nullable=False)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    source_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    source_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    source_no: Mapped[str | None] = mapped_column(String(64))
    attribution_role: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("unified_users.id"), index=True, nullable=False)
    user_name_snapshot: Mapped[str | None] = mapped_column(String(100))
    department_id_snapshot: Mapped[int | None] = mapped_column(Integer)
    department_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    product_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    amount_base: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    signed_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    effective_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True, nullable=False)
    reversal_of_id: Mapped[int | None] = mapped_column(Integer, index=True)
    snapshot_json: Mapped[dict | None] = mapped_column(JSON)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceRebateApplication(AuditMixin, Base):
    __tablename__ = "finance_rebate_applications"
    __table_args__ = (UniqueConstraint("application_no", name="uq_finance_rebate_applications_no"),)

    application_no: Mapped[str] = mapped_column(String(64), nullable=False)
    rebate_type: Mapped[str | None] = mapped_column(String(32))
    source_biz_type: Mapped[str | None] = mapped_column(String(64))
    source_table: Mapped[str | None] = mapped_column(String(64))
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_no: Mapped[str | None] = mapped_column(String(64))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    enterprise_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_customers.id"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("c_contracts.id"), index=True)
    payee_type: Mapped[str | None] = mapped_column(String(32))
    payee_id: Mapped[int | None] = mapped_column(Integer)
    payee_name: Mapped[str | None] = mapped_column(String(200))
    payee_account_snapshot: Mapped[dict | None] = mapped_column(JSON)
    base_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    rebate_rate: Mapped[float | None] = mapped_column(Numeric(8, 4))
    rebate_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    rebate_reason: Mapped[str | None] = mapped_column(Text)
    approval_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    payment_status: Mapped[str] = mapped_column(String(32), default="PENDING_PAYMENT", index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    paid_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    paid_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    processor_id: Mapped[int | None] = mapped_column(Integer)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    finance_processed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    finance_processor_id: Mapped[int | None] = mapped_column(Integer)
    finance_remark: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceRebateApplicationItem(AuditMixin, Base):
    __tablename__ = "finance_rebate_application_items"

    application_id: Mapped[int] = mapped_column(ForeignKey("finance_rebate_applications.id"), index=True, nullable=False)
    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    order_no: Mapped[str] = mapped_column(String(64), nullable=False)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    student_name_snapshot: Mapped[str | None] = mapped_column(String(128))
    phone_snapshot: Mapped[str | None] = mapped_column(String(32))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    product_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    order_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("system_order_channels.id"), index=True)
    channel_base_price_snapshot: Mapped[float | None] = mapped_column(Numeric(18, 2))
    default_rebate_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    rebate_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    amount_modified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    amount_remark: Mapped[str | None] = mapped_column(Text)
    invoice_files: Mapped[list[dict] | None] = mapped_column(JSON)
    transfer_screenshot_files: Mapped[list[dict] | None] = mapped_column(JSON)
    validation_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    validation_message: Mapped[str | None] = mapped_column(Text)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceAppraisalFeeApplication(AuditMixin, Base):
    __tablename__ = "finance_appraisal_fee_applications"
    __table_args__ = (UniqueConstraint("application_no", name="uq_finance_appraisal_fee_applications_no"),)

    application_no: Mapped[str] = mapped_column(String(64), nullable=False)
    source_type: Mapped[str | None] = mapped_column(String(32), index=True)
    source_batch_id: Mapped[int | None] = mapped_column(Integer, index=True)
    fee_type: Mapped[str | None] = mapped_column(String(32))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    student_name: Mapped[str | None] = mapped_column(String(64))
    student_phone: Mapped[str | None] = mapped_column(String(32))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    order_no: Mapped[str | None] = mapped_column(String(64))
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True)
    certificate_name: Mapped[str | None] = mapped_column(String(200))
    appraisal_org_id: Mapped[int | None] = mapped_column(Integer)
    appraisal_org_name: Mapped[str | None] = mapped_column(String(200))
    business_subject_id: Mapped[int | None] = mapped_column(ForeignKey("system_business_subjects.id"), index=True)
    business_subject_name: Mapped[str | None] = mapped_column(String(128))
    payee_type: Mapped[str | None] = mapped_column(String(32))
    payee_id: Mapped[int | None] = mapped_column(Integer)
    payee_name: Mapped[str | None] = mapped_column(String(200))
    payee_account_snapshot: Mapped[dict | None] = mapped_column(JSON)
    fee_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    total_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    item_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    apply_reason: Mapped[str | None] = mapped_column(Text)
    approval_status: Mapped[str] = mapped_column(String(32), default="PENDING_APPROVAL", index=True, nullable=False)
    payment_status: Mapped[str] = mapped_column(String(32), default="PENDING_PAYMENT", index=True, nullable=False)
    approval_instance_id: Mapped[int | None] = mapped_column(ForeignKey("approval_instances.id"), index=True)
    fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    paid_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    paid_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    processor_id: Mapped[int | None] = mapped_column(Integer)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceAppraisalFeeAdvancePayment(AuditMixin, Base):
    __tablename__ = "finance_appraisal_fee_advance_payments"
    __table_args__ = (UniqueConstraint("advance_no", name="uq_finance_appraisal_fee_advance_payments_no"),)

    advance_no: Mapped[str] = mapped_column(String(64), nullable=False)
    source_order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    source_order_no: Mapped[str] = mapped_column(String(64), nullable=False)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    student_name_snapshot: Mapped[str | None] = mapped_column(String(128))
    phone_snapshot: Mapped[str | None] = mapped_column(String(32))
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True)
    certificate_name: Mapped[str | None] = mapped_column(String(200))
    exam_arrangement_id: Mapped[int | None] = mapped_column(ForeignKey("education_exam_arrangements.id"), index=True)
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    paid_amount: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    payment_status: Mapped[str] = mapped_column(String(32), default="UNPAID", index=True, nullable=False)
    payout_status: Mapped[str] = mapped_column(String(32), default="WAIT_PAYMENT", index=True, nullable=False)
    payout_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    payout_limit: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payment_order_id: Mapped[int | None] = mapped_column(ForeignKey("c_payment_orders.id"), index=True)
    payment_record_id: Mapped[int | None] = mapped_column(ForeignKey("c_payment_records.id"), index=True)
    fund_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("finance_fund_ledgers.id"), index=True)
    last_appraisal_application_id: Mapped[int | None] = mapped_column(ForeignKey("finance_appraisal_fee_applications.id"), index=True)
    paid_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    last_paid_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    owner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FinanceAppraisalFeeApplicationItem(AuditMixin, Base):
    __tablename__ = "finance_appraisal_fee_application_items"

    application_id: Mapped[int] = mapped_column(ForeignKey("finance_appraisal_fee_applications.id"), index=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="ORDER_FEE_ITEM", index=True, nullable=False)
    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), index=True, nullable=False)
    order_no: Mapped[str] = mapped_column(String(64), nullable=False)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    student_name_snapshot: Mapped[str | None] = mapped_column(String(128))
    phone_snapshot: Mapped[str | None] = mapped_column(String(32))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True)
    product_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    order_fee_item_id: Mapped[int | None] = mapped_column(ForeignKey("c_order_fee_items.id"), index=True)
    advance_payment_id: Mapped[int | None] = mapped_column(ForeignKey("finance_appraisal_fee_advance_payments.id"), index=True)
    fee_component_code: Mapped[str | None] = mapped_column(String(64))
    fee_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    payout_round_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    appraisal_org_name: Mapped[str | None] = mapped_column(String(200))
    exam_arrangement_id: Mapped[int | None] = mapped_column(ForeignKey("education_exam_arrangements.id"), index=True)
    validation_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    validation_message: Mapped[str | None] = mapped_column(Text)
    payment_status: Mapped[str] = mapped_column(String(32), default="PENDING_PAYMENT", nullable=False)
    paid_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    source_snapshot: Mapped[dict | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EnterpriseCustomer(AuditMixin, Base):
    __tablename__ = "enterprise_customers"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    enterprise_name: Mapped[str] = mapped_column(String(128), nullable=False)
    unified_social_credit_code: Mapped[str | None] = mapped_column(String(50))
    industry: Mapped[str | None] = mapped_column(String(100))
    company_size: Mapped[str | None] = mapped_column(String(50))
    province: Mapped[str | None] = mapped_column(String(50))
    city: Mapped[list[str] | None] = mapped_column(JSON)
    address: Mapped[str | None] = mapped_column(String(500))
    customer_level: Mapped[str | None] = mapped_column(String(20))
    contact_name: Mapped[str | None] = mapped_column(String(64))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    owner_id: Mapped[int | None] = mapped_column(Integer)
    primary_contact_id: Mapped[int | None] = mapped_column(Integer)
    certifications: Mapped[list[dict] | None] = mapped_column(JSON)
    service_demands: Mapped[list[dict] | None] = mapped_column(JSON)
    outsourcing_needs: Mapped[list[dict] | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EnterpriseContact(AuditMixin, Base):
    __tablename__ = "contacts"

    enterprise_id: Mapped[int] = mapped_column(ForeignKey("enterprise_customers.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    position: Mapped[str | None] = mapped_column(String(100))
    department: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(100))
    wechat: Mapped[str | None] = mapped_column(String(100))
    communication_preference: Mapped[str | None] = mapped_column(String(50))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_contact_time: Mapped[str | None] = mapped_column(String(64))
    contact_frequency: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class Opportunity(AuditMixin, Base):
    __tablename__ = "opportunities"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    opportunity_name: Mapped[str] = mapped_column(String(200), nullable=False)
    enterprise_id: Mapped[int] = mapped_column(ForeignKey("enterprise_customers.id"), index=True, nullable=False)
    customer_id: Mapped[int | None] = mapped_column(Integer)
    owner_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    source: Mapped[str | None] = mapped_column(String(100))
    opportunity_type: Mapped[str | None] = mapped_column(String(50))
    certificate_type: Mapped[str | None] = mapped_column(String(100))
    estimated_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    quote_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    estimated_people: Mapped[int | None] = mapped_column(Integer)
    probability: Mapped[int | None] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(50), index=True, default="initial_contact", nullable=False)
    stage_status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    current_stage_entered_at: Mapped[str | None] = mapped_column(String(64))
    expected_close_date: Mapped[str | None] = mapped_column(String(32))
    need_bidding: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    bidding_status: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(50), default="ACTIVE", nullable=False)
    win_at: Mapped[str | None] = mapped_column(String(64))
    lost_at: Mapped[str | None] = mapped_column(String(64))
    lost_reason: Mapped[str | None] = mapped_column(Text)
    competitor_name: Mapped[str | None] = mapped_column(String(200))
    reactivatable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_follow_time: Mapped[str | None] = mapped_column(String(64))
    next_follow_time: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class Project(AuditMixin, Base):
    __tablename__ = "projects"

    project_name: Mapped[str] = mapped_column(String(200), nullable=False)
    project_code: Mapped[str | None] = mapped_column(String(50), unique=True)
    enterprise_id: Mapped[int] = mapped_column(ForeignKey("enterprise_customers.id"), index=True, nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    project_type: Mapped[str] = mapped_column(String(50), nullable=False)
    project_stage: Mapped[str] = mapped_column(String(50), index=True, default="project_init", nullable=False)
    stage_status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    current_stage_entered_at: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(50), default="ACTIVE", nullable=False)
    estimated_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    actual_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    service_types: Mapped[list[str] | None] = mapped_column(JSON)
    estimated_people: Mapped[int | None] = mapped_column(Integer)
    actual_people: Mapped[int | None] = mapped_column(Integer)
    estimated_period: Mapped[str | None] = mapped_column(String(100))
    start_date: Mapped[str | None] = mapped_column(String(32))
    planned_end_date: Mapped[str | None] = mapped_column(String(32))
    actual_end_date: Mapped[str | None] = mapped_column(String(32))
    progress_percentage: Mapped[float] = mapped_column(Numeric(5, 2), default=0, nullable=False)
    budget: Mapped[float | None] = mapped_column(Numeric(15, 2))
    actual_cost: Mapped[float | None] = mapped_column(Numeric(15, 2))
    profit: Mapped[float | None] = mapped_column(Numeric(15, 2))
    profit_rate: Mapped[float | None] = mapped_column(Numeric(5, 2))
    team_members: Mapped[list[int] | None] = mapped_column(JSON)
    milestones: Mapped[list[dict] | None] = mapped_column(JSON)
    deliverables: Mapped[list[dict] | None] = mapped_column(JSON)
    closure_summary: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    last_follow_time: Mapped[str | None] = mapped_column(String(64))
    next_follow_time: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class Contract(AuditMixin, Base):
    __tablename__ = "contracts"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    contract_no: Mapped[str] = mapped_column(String(128), nullable=False)
    contract_name: Mapped[str | None] = mapped_column(String(200))
    contract_type: Mapped[str | None] = mapped_column(String(50))
    customer_id: Mapped[int | None] = mapped_column(Integer)
    entity_id: Mapped[int | None] = mapped_column(ForeignKey("contract_entities.id"), index=True)
    contract_subject_type: Mapped[str | None] = mapped_column(String(32), index=True)
    entity_name_snapshot: Mapped[str | None] = mapped_column(String(200))
    entity_contact_snapshot: Mapped[dict | None] = mapped_column(JSON)
    enterprise_id: Mapped[int | None] = mapped_column(Integer, index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id"), index=True)
    project_id: Mapped[int | None] = mapped_column(Integer, index=True)
    amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    paid_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    currency: Mapped[str | None] = mapped_column(String(10))
    sign_method: Mapped[str | None] = mapped_column(String(32), default="纸质合同")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    sign_date: Mapped[str | None] = mapped_column(String(32))
    start_date: Mapped[str | None] = mapped_column(String(32))
    end_date: Mapped[str | None] = mapped_column(String(32))
    validity_years: Mapped[int | None] = mapped_column(Integer)
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    owner_id: Mapped[int | None] = mapped_column(Integer)
    attachments: Mapped[list[dict] | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class ContractProduct(AuditMixin, Base):
    __tablename__ = "contract_products"
    __table_args__ = (UniqueConstraint("contract_id", "product_id", name="uq_contract_products_contract_product"),)

    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id"), index=True, nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("course_products.id"), index=True, nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    product_price: Mapped[float | None] = mapped_column(Numeric(18, 2))
    contract_price: Mapped[float | None] = mapped_column(Numeric(18, 2))
    channel_base_price: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    quantity: Mapped[int | None] = mapped_column(Integer)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FollowRecord(AuditMixin, Base):
    __tablename__ = "follow_records"
    __table_args__ = (
        Index(
            "ux_follow_records_external_source_id",
            "external_source",
            "external_id",
            unique=True,
            postgresql_where=text("external_source IS NOT NULL AND external_id IS NOT NULL"),
        ),
    )

    biz_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    biz_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    external_source: Mapped[str | None] = mapped_column(String(64), index=True)
    external_id: Mapped[str | None] = mapped_column(String(128), index=True)
    stage_code: Mapped[str | None] = mapped_column(String(50), index=True)
    record_type: Mapped[str] = mapped_column(String(20), default="normal", nullable=False)
    follow_way: Mapped[str | None] = mapped_column(String(50))
    content: Mapped[str] = mapped_column(Text, nullable=False)
    next_action: Mapped[str | None] = mapped_column(Text)
    next_follow_time: Mapped[str | None] = mapped_column(String(64))
    attachments: Mapped[list[dict] | None] = mapped_column(JSON)
    external_payload: Mapped[dict | None] = mapped_column(JSON)
    from_stage: Mapped[str | None] = mapped_column(String(50))
    to_stage: Mapped[str | None] = mapped_column(String(50))
    created_by: Mapped[int] = mapped_column(Integer, nullable=False)


class OpportunityContact(AuditMixin, Base):
    __tablename__ = "opportunity_contacts"

    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), index=True, nullable=False)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id"), index=True, nullable=False)
    role_type: Mapped[str | None] = mapped_column(String(50))
    influence_level: Mapped[str | None] = mapped_column(String(20))
    attitude: Mapped[str | None] = mapped_column(String(20))
    relationship_level: Mapped[str | None] = mapped_column(String(20))
    is_key_person: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_inside_source: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_contact_time: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class OpportunityIntelligenceRecord(AuditMixin, Base):
    __tablename__ = "opportunity_intelligence_records"

    opportunity_contact_id: Mapped[int] = mapped_column(ForeignKey("opportunity_contacts.id"), index=True, nullable=False)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), index=True, nullable=False)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id"), index=True, nullable=False)
    intelligence_time: Mapped[str | None] = mapped_column(String(64))
    intelligence_note: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), default="manual", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class OpportunityProjectRelation(AuditMixin, Base):
    __tablename__ = "opportunity_project_relations"
    __table_args__ = (
        UniqueConstraint("opportunity_id", "project_id", name="uq_opportunity_project_relations"),
    )

    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), index=True, nullable=False)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True, nullable=False)
    relation_type: Mapped[str] = mapped_column(String(20), default="derived", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class OpportunityBidding(AuditMixin, Base):
    __tablename__ = "opportunity_biddings"

    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), index=True, nullable=False)
    bidding_name: Mapped[str] = mapped_column(String(200), nullable=False)
    tender_no: Mapped[str | None] = mapped_column(String(100))
    tender_company: Mapped[str | None] = mapped_column(String(200))
    bidding_type: Mapped[str | None] = mapped_column(String(50))
    budget_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    bid_deadline: Mapped[str | None] = mapped_column(String(32))
    bid_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    status: Mapped[str] = mapped_column(String(50), default="PENDING", nullable=False)
    result: Mapped[str | None] = mapped_column(String(50))
    tender_requirements: Mapped[str | None] = mapped_column(Text)
    bidding_documents: Mapped[list[dict] | None] = mapped_column(JSON)
    competitors: Mapped[list[dict] | None] = mapped_column(JSON)
    lost_review: Mapped[dict | None] = mapped_column(JSON)
    is_periodic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    next_expected_bidding_date: Mapped[str | None] = mapped_column(String(32))
    synced_library_id: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class BiddingLibrary(AuditMixin, Base):
    __tablename__ = "bidding_library"

    enterprise_id: Mapped[int] = mapped_column(ForeignKey("enterprise_customers.id"), index=True, nullable=False)
    project_type: Mapped[str] = mapped_column(String(50), nullable=False)
    bidding_cycle: Mapped[str | None] = mapped_column(String(50))
    historical_bidding_months: Mapped[list[int] | None] = mapped_column(JSON)
    last_bidding_date: Mapped[str | None] = mapped_column(String(32))
    last_winner: Mapped[str | None] = mapped_column(String(200))
    estimated_amount_range: Mapped[str | None] = mapped_column(String(100))
    reminder_days_advance: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    reminder_recipients: Mapped[list[int] | None] = mapped_column(JSON)
    related_bids: Mapped[list[int] | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)
