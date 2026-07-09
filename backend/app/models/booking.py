from datetime import time

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class EducationSite(AuditMixin, Base):
    __tablename__ = "education_sites"
    __table_args__ = (UniqueConstraint("site_code", name="uq_education_sites_code"),)

    company_id: Mapped[int | None] = mapped_column(ForeignKey("unified_companies.id"), index=True, comment="所属公司ID")
    company_name_snapshot: Mapped[str | None] = mapped_column(String(128), comment="所属公司名称快照")
    site_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="站点编码")
    site_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="站点名称")
    site_type: Mapped[str] = mapped_column(String(32), default="BRANCH", nullable=False, comment="站点类型")
    contact_person: Mapped[str | None] = mapped_column(String(64), comment="联系人")
    contact_phone: Mapped[str | None] = mapped_column(String(32), comment="联系电话")
    address: Mapped[str | None] = mapped_column(String(255), comment="站点地址")
    capacity: Mapped[int | None] = mapped_column(Integer, comment="容量")
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, comment="状态")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否默认站点")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationSchedule(AuditMixin, Base):
    __tablename__ = "education_schedules"

    course_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="课程名称")
    certificate_short_name: Mapped[str | None] = mapped_column(String(64), comment="证书简称")
    course_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="课程类型")
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True, comment="主讲师系统用户ID")
    teacher_name: Mapped[str | None] = mapped_column(String(64), comment="主讲师姓名")
    teacher_ids: Mapped[list[int] | None] = mapped_column(JSON, comment="讲师系统用户ID列表")
    teacher_names: Mapped[list[str] | None] = mapped_column(JSON, comment="讲师姓名列表")
    site_id: Mapped[int | None] = mapped_column(ForeignKey("education_sites.id"), index=True, comment="站点ID")
    site_name: Mapped[str | None] = mapped_column(String(128), comment="站点名称")
    start_time: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_time: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    morning_sign_start_time: Mapped[time] = mapped_column(Time(), default=time(7, 30), nullable=False, comment="上午签到开始时间")
    morning_sign_end_time: Mapped[time] = mapped_column(Time(), default=time(12, 0), nullable=False, comment="上午签到结束时间")
    afternoon_sign_start_time: Mapped[time] = mapped_column(Time(), default=time(12, 1), nullable=False, comment="下午签到开始时间")
    afternoon_sign_end_time: Mapped[time] = mapped_column(Time(), default=time(19, 0), nullable=False, comment="下午签到结束时间")
    capacity: Mapped[int | None] = mapped_column(Integer, comment="容量")
    booked_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="已预约人数")
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, comment="状态")
    paper_sign_sheet_files: Mapped[list[dict] | None] = mapped_column(JSON, comment="纸质签到表文件")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationTeacher(AuditMixin, Base):
    __tablename__ = "education_teachers"

    teacher_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    teacher_type: Mapped[str] = mapped_column(String(32), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True)
    phone: Mapped[str | None] = mapped_column(String(32))
    avatar_url: Mapped[str | None] = mapped_column(String(512))
    subjects: Mapped[list[str] | None] = mapped_column(JSON)
    course_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    student_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rating: Mapped[float | None] = mapped_column(Numeric(3, 1))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationTeacherSite(AuditMixin, Base):
    __tablename__ = "education_teacher_sites"
    __table_args__ = (UniqueConstraint("teacher_id", "site_id", name="uq_education_teacher_sites_teacher_site"),)

    teacher_id: Mapped[int] = mapped_column(ForeignKey("education_teachers.id"), nullable=False, index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("education_sites.id"), nullable=False, index=True)
    site_name: Mapped[str] = mapped_column(String(128), nullable=False)


class EducationClass(AuditMixin, Base):
    __tablename__ = "education_classes"
    __table_args__ = (UniqueConstraint("class_no", name="uq_education_classes_class_no"),)

    class_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True, comment="班级名称")
    class_no: Mapped[str] = mapped_column(String(64), nullable=False, comment="班级号")
    generation_method: Mapped[str] = mapped_column(String(32), default="MANUAL", nullable=False, index=True, comment="生成方式")
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("education_class_rules.id"), index=True, comment="分班规则ID")
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True, comment="证书ID")
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True, comment="产品ID")
    head_teacher_id: Mapped[int] = mapped_column(ForeignKey("unified_users.id"), nullable=False, index=True, comment="班主任ID")
    head_teacher_name: Mapped[str] = mapped_column(String(64), nullable=False, comment="班主任姓名")
    student_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="学员总数")
    capacity: Mapped[int | None] = mapped_column(Integer, comment="班级容量")
    auto_assign_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True, comment="是否启用自动分班")
    source_order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True, comment="来源订单ID")
    source_batch_no: Mapped[str | None] = mapped_column(String(64), index=True, comment="来源批次号")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True, comment="状态")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationClassStudent(AuditMixin, Base):
    __tablename__ = "education_class_students"
    __table_args__ = (UniqueConstraint("class_id", "student_id", name="uq_education_class_students_class_student"),)

    class_id: Mapped[int] = mapped_column(ForeignKey("education_classes.id"), nullable=False, index=True, comment="班级ID")
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), nullable=False, index=True, comment="学员ID")
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True, comment="订单ID")
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True, comment="产品ID")
    product_name_snapshot: Mapped[str | None] = mapped_column(String(200), comment="产品名称快照")
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True, comment="证书ID")
    certificate_name_snapshot: Mapped[str | None] = mapped_column(String(200), comment="证书名称快照")
    student_name_snapshot: Mapped[str] = mapped_column(String(64), nullable=False, comment="学员姓名快照")
    phone_snapshot: Mapped[str | None] = mapped_column(String(32), comment="手机号快照")
    joined_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, comment="加入时间")
    join_method: Mapped[str] = mapped_column(String(32), default="MANUAL", nullable=False, index=True, comment="加入方式")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True, comment="状态")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationClassRule(AuditMixin, Base):
    __tablename__ = "education_class_rules"

    rule_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True, comment="规则名称")
    certificate_id: Mapped[int] = mapped_column(ForeignKey("certificates.id"), nullable=False, index=True, comment="证书ID")
    certificate_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False, comment="证书名称快照")
    default_capacity: Mapped[int] = mapped_column(Integer, default=50, nullable=False, comment="默认班级容量")
    assignment_cursor: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="分班轮询游标")
    auto_class_sequence: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="自动班级序号")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True, comment="状态")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationClassRuleProduct(AuditMixin, Base):
    __tablename__ = "education_class_rule_products"
    __table_args__ = (UniqueConstraint("rule_id", "product_id", name="uq_education_class_rule_products_rule_product"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_class_rules.id"), nullable=False, index=True, comment="分班规则ID")
    product_id: Mapped[int] = mapped_column(ForeignKey("course_products.id"), nullable=False, index=True, comment="产品ID")
    product_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False, comment="产品名称快照")


class EducationClassRuleTeacher(AuditMixin, Base):
    __tablename__ = "education_class_rule_teachers"
    __table_args__ = (UniqueConstraint("rule_id", "teacher_id", name="uq_education_class_rule_teachers_rule_teacher"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_class_rules.id"), nullable=False, index=True, comment="分班规则ID")
    teacher_id: Mapped[int] = mapped_column(ForeignKey("unified_users.id"), nullable=False, index=True, comment="班主任ID")
    teacher_name_snapshot: Mapped[str] = mapped_column(String(64), nullable=False, comment="班主任姓名快照")
    weight: Mapped[int] = mapped_column(Integer, default=1, nullable=False, comment="权重")


class EducationClassAssignmentRecord(AuditMixin, Base):
    __tablename__ = "education_class_assignment_records"

    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), nullable=False, index=True, comment="订单ID")
    order_no: Mapped[str | None] = mapped_column(String(64), index=True, comment="订单号快照")
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True, comment="学员ID")
    student_name_snapshot: Mapped[str | None] = mapped_column(String(64), comment="学员姓名快照")
    phone_snapshot: Mapped[str | None] = mapped_column(String(32), comment="手机号快照")
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True, comment="产品ID")
    product_name_snapshot: Mapped[str | None] = mapped_column(String(200), comment="产品名称快照")
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True, comment="证书ID")
    certificate_name_snapshot: Mapped[str | None] = mapped_column(String(200), comment="证书名称快照")
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("education_class_rules.id"), index=True, comment="命中分班规则ID")
    rule_name_snapshot: Mapped[str | None] = mapped_column(String(128), comment="分班规则名称快照")
    class_id: Mapped[int | None] = mapped_column(ForeignKey("education_classes.id"), index=True, comment="目标班级ID")
    class_name_snapshot: Mapped[str | None] = mapped_column(String(128), comment="目标班级名称快照")
    head_teacher_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True, comment="班主任ID")
    head_teacher_name_snapshot: Mapped[str | None] = mapped_column(String(64), comment="班主任姓名快照")
    status: Mapped[str] = mapped_column(String(32), default="FAILED", nullable=False, index=True, comment="状态")
    failure_reason: Mapped[str | None] = mapped_column(Text, comment="失败原因")
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="重试次数")
    handled_by: Mapped[int | None] = mapped_column(Integer, comment="处理人ID")
    handled_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="处理时间")
    source: Mapped[str] = mapped_column(String(32), default="ORDER_EFFECTIVE", nullable=False, index=True, comment="触发来源")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationScheduleStudent(AuditMixin, Base):
    __tablename__ = "education_schedule_students"
    __table_args__ = (UniqueConstraint("schedule_id", "student_id", name="uq_education_schedule_students_schedule_student"),)

    schedule_id: Mapped[int] = mapped_column(ForeignKey("education_schedules.id"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), nullable=False, index=True)
    student_name: Mapped[str] = mapped_column(String(64), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    student_no: Mapped[str | None] = mapped_column(String(64))
    attendance_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    morning_sign_time: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    afternoon_sign_time: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    sign_source: Mapped[str | None] = mapped_column(String(32))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationBookingRecord(AuditMixin, Base):
    __tablename__ = "education_booking_records"

    schedule_id: Mapped[int] = mapped_column(ForeignKey("education_schedules.id"), nullable=False, index=True, comment="排课ID")
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True, comment="学员ID")
    student_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True, comment="学员姓名")
    phone: Mapped[str | None] = mapped_column(String(32), index=True, comment="手机号")
    student_no: Mapped[str | None] = mapped_column(String(64), comment="学员编号")
    course_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="预约课程名称")
    certificate_short_name: Mapped[str | None] = mapped_column(String(64), comment="证书简称")
    course_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="预约类型")
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True, comment="主讲师系统用户ID")
    teacher_name: Mapped[str | None] = mapped_column(String(64), comment="主讲师姓名")
    teacher_ids: Mapped[list[int] | None] = mapped_column(JSON, comment="讲师系统用户ID列表")
    teacher_names: Mapped[list[str] | None] = mapped_column(JSON, comment="讲师姓名列表")
    site_id: Mapped[int | None] = mapped_column(ForeignKey("education_sites.id"), index=True, comment="站点ID")
    site_name: Mapped[str | None] = mapped_column(String(128), comment="站点名称")
    start_time: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, index=True, comment="预约开始时间")
    end_time: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, comment="预约结束时间")
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True, comment="预约状态")
    entitlement_id: Mapped[int | None] = mapped_column(ForeignKey("student_booking_entitlements.id"), index=True, comment="约课权益账户ID")
    freeze_log_id: Mapped[int | None] = mapped_column(ForeignKey("student_booking_entitlement_logs.id"), comment="权益冻结流水ID")
    consume_log_id: Mapped[int | None] = mapped_column(ForeignKey("student_booking_entitlement_logs.id"), comment="权益消耗流水ID")
    release_log_id: Mapped[int | None] = mapped_column(ForeignKey("student_booking_entitlement_logs.id"), comment="权益释放流水ID")
    booking_cost_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False, comment="本次预约占用次数")
    cancel_deadline_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="免费取消截止时间")
    cancel_policy_snapshot: Mapped[dict | None] = mapped_column(JSON, comment="取消规则快照")
    approval_mode: Mapped[str] = mapped_column(String(32), default="MANUAL", nullable=False, comment="预约确认模式")
    entitlement_status: Mapped[str | None] = mapped_column(String(64), comment="权益状态")
    capacity_status: Mapped[str | None] = mapped_column(String(64), comment="容量状态")
    site_status: Mapped[str | None] = mapped_column(String(64), comment="场地状态")
    submitted_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, index=True, comment="提交时间")
    confirmed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="确认时间")
    canceled_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="取消时间")
    rejected_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="拒绝时间")
    rejected_by: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), comment="拒绝人ID")
    reject_reason: Mapped[str | None] = mapped_column(Text, comment="拒绝原因")
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True, comment="处理人ID")
    handled_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="处理时间")
    reschedule_notice_sent_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="改约通知发送时间")
    reschedule_snapshot: Mapped[dict | None] = mapped_column(JSON, comment="改约前信息快照")
    handle_remark: Mapped[str | None] = mapped_column(Text, comment="处理备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class StudentBookingEntitlement(AuditMixin, Base):
    __tablename__ = "student_booking_entitlements"

    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), nullable=False, index=True, comment="学员ID")
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True, comment="订单ID")
    product_id: Mapped[int | None] = mapped_column(ForeignKey("course_products.id"), index=True, comment="产品ID")
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="权益来源类型")
    source_id: Mapped[int | None] = mapped_column(Integer, comment="来源记录ID")
    certificate_name: Mapped[str | None] = mapped_column(String(200), comment="证书名称快照")
    total_count: Mapped[int | None] = mapped_column(Integer, comment="发放总次数")
    used_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="已消耗次数")
    frozen_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="已冻结次数")
    valid_from: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="生效时间")
    valid_until: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), comment="失效时间")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True, comment="状态")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class StudentBookingEntitlementLog(AuditMixin, Base):
    __tablename__ = "student_booking_entitlement_logs"

    entitlement_id: Mapped[int] = mapped_column(ForeignKey("student_booking_entitlements.id"), nullable=False, index=True, comment="约课权益账户ID")
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), nullable=False, index=True, comment="学员ID")
    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True, comment="订单ID")
    booking_id: Mapped[int | None] = mapped_column(ForeignKey("education_booking_records.id"), index=True, comment="预约记录ID")
    schedule_id: Mapped[int | None] = mapped_column(ForeignKey("education_schedules.id"), index=True, comment="排课ID")
    change_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="变化类型")
    change_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="变化次数")
    before_total: Mapped[int | None] = mapped_column(Integer, comment="变化前总次数")
    before_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="变化前已消耗次数")
    before_frozen: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="变化前冻结次数")
    before_remaining: Mapped[int | None] = mapped_column(Integer, comment="变化前剩余次数")
    after_total: Mapped[int | None] = mapped_column(Integer, comment="变化后总次数")
    after_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="变化后已消耗次数")
    after_frozen: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="变化后冻结次数")
    after_remaining: Mapped[int | None] = mapped_column(Integer, comment="变化后剩余次数")
    reason: Mapped[str | None] = mapped_column(String(255), comment="变化原因")
    operator_type: Mapped[str] = mapped_column(String(32), default="SYSTEM", nullable=False, comment="操作人类型")
    operator_id: Mapped[int | None] = mapped_column(Integer, comment="操作人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationAutoScheduleRule(AuditMixin, Base):
    __tablename__ = "education_auto_schedule_rules"
    __table_args__ = (UniqueConstraint("rule_code", name="uq_education_auto_schedule_rules_code"),)

    rule_code: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    course_name: Mapped[str] = mapped_column(String(128), nullable=False)
    certificate_short_name: Mapped[str | None] = mapped_column(String(64), comment="证书简称")
    course_type: Mapped[str] = mapped_column(String(32), nullable=False)
    schedule_time_slots: Mapped[list[dict] | None] = mapped_column(JSON)
    include_weekends: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    include_holidays: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    holiday_dates: Mapped[list[str] | None] = mapped_column(JSON)
    capacity: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationAutoScheduleRuleSite(AuditMixin, Base):
    __tablename__ = "education_auto_schedule_rule_sites"
    __table_args__ = (UniqueConstraint("rule_id", "site_id", name="uq_auto_schedule_rule_sites_rule_site"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_auto_schedule_rules.id"), nullable=False, index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("education_sites.id"), nullable=False, index=True)
    site_name: Mapped[str] = mapped_column(String(128), nullable=False)


class EducationAutoScheduleRuleTeacher(AuditMixin, Base):
    __tablename__ = "education_auto_schedule_rule_teachers"
    __table_args__ = (UniqueConstraint("rule_id", "teacher_id", name="uq_auto_schedule_rule_teachers_rule_teacher"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_auto_schedule_rules.id"), nullable=False, index=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("education_teachers.id"), nullable=False, index=True)
    teacher_name: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True)


class EducationAutoScheduleExcludeDate(AuditMixin, Base):
    __tablename__ = "education_auto_schedule_exclude_dates"
    __table_args__ = (UniqueConstraint("rule_id", "exclude_date", name="uq_auto_schedule_exclude_dates_rule_date"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_auto_schedule_rules.id"), nullable=False, index=True)
    exclude_date: Mapped[Date] = mapped_column(Date, nullable=False, index=True)
    reason: Mapped[str | None] = mapped_column(String(255))
