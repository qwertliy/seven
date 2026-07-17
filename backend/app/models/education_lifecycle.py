from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class StudentMaterialField(AuditMixin, Base):
    __tablename__ = "student_material_fields"
    __table_args__ = (UniqueConstraint("field_code", name="uq_student_material_fields_code"),)

    field_code: Mapped[str] = mapped_column(String(64), nullable=False)
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    field_type: Mapped[str] = mapped_column(String(32), nullable=False)
    value_source: Mapped[str] = mapped_column(String(32), default="MATERIAL", nullable=False)
    option_source: Mapped[str | None] = mapped_column(String(32))
    options_json: Mapped[list[dict] | None] = mapped_column(JSON)
    validation_rules: Mapped[dict | None] = mapped_column(JSON)
    placeholder: Mapped[str | None] = mapped_column(String(255))
    help_text: Mapped[str | None] = mapped_column(String(500))
    example_file_url: Mapped[str | None] = mapped_column(String(2000))
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_file: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class WorkMaterialTemplate(AuditMixin, Base):
    __tablename__ = "work_material_templates"
    __table_args__ = (UniqueConstraint("work_type_id", name="uq_work_material_templates_work_type"),)

    work_type_id: Mapped[int] = mapped_column(ForeignKey("work_types.id"), nullable=False, index=True)
    template_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class WorkMaterialTemplateField(AuditMixin, Base):
    __tablename__ = "work_material_template_fields"
    __table_args__ = (UniqueConstraint("template_id", "field_id", name="uq_work_material_template_fields_field"),)

    template_id: Mapped[int] = mapped_column(ForeignKey("work_material_templates.id"), nullable=False, index=True)
    field_id: Mapped[int] = mapped_column(ForeignKey("student_material_fields.id"), nullable=False, index=True)
    group_name: Mapped[str | None] = mapped_column(String(100))
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    allow_student_fill: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_admin_fill: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    need_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    include_in_official_submit: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    custom_label: Mapped[str | None] = mapped_column(String(100))
    custom_placeholder: Mapped[str | None] = mapped_column(String(255))
    custom_help_text: Mapped[str | None] = mapped_column(String(500))
    validation_override: Mapped[dict | None] = mapped_column(JSON)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationExamRule(AuditMixin, Base):
    __tablename__ = "education_exam_rules"
    __table_args__ = (UniqueConstraint("work_type_id", name="uq_education_exam_rules_work_type"),)

    work_type_id: Mapped[int] = mapped_column(ForeignKey("work_types.id"), nullable=False, index=True)
    rule_name: Mapped[str] = mapped_column(String(100), nullable=False)
    subject_mode: Mapped[str] = mapped_column(String(20), default="SINGLE", nullable=False)
    free_makeup_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    free_makeup_valid_days: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationExamRuleTimeNode(AuditMixin, Base):
    __tablename__ = "education_exam_rule_time_nodes"
    __table_args__ = (UniqueConstraint("rule_id", "node_code", name="uq_education_exam_rule_time_nodes_code"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_exam_rules.id"), nullable=False, index=True)
    node_code: Mapped[str] = mapped_column(String(64), nullable=False)
    node_name: Mapped[str] = mapped_column(String(100), nullable=False)
    exam_month_day: Mapped[str | None] = mapped_column(String(5), index=True)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    offset_days: Mapped[int | None] = mapped_column(Integer)
    required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationExamRuleSubject(AuditMixin, Base):
    __tablename__ = "education_exam_rule_subjects"
    __table_args__ = (UniqueConstraint("rule_id", "subject_code", name="uq_education_exam_rule_subjects_code"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_exam_rules.id"), nullable=False, index=True)
    subject_code: Mapped[str] = mapped_column(String(64), nullable=False)
    subject_name: Mapped[str] = mapped_column(String(100), nullable=False)
    pass_score: Mapped[int | None] = mapped_column(Integer)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationExamRuleSite(AuditMixin, Base):
    __tablename__ = "education_exam_rule_sites"
    __table_args__ = (UniqueConstraint("rule_id", "site_name", name="uq_education_exam_rule_sites_name"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_exam_rules.id"), nullable=False, index=True)
    site_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class StudentMaterialSubmission(AuditMixin, Base):
    __tablename__ = "student_material_submissions"
    __table_args__ = (UniqueConstraint("order_id", "field_id", name="uq_student_material_submissions_order_field"),)

    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), nullable=False, index=True)
    field_id: Mapped[int] = mapped_column(ForeignKey("student_material_fields.id"), nullable=False, index=True)
    field_code: Mapped[str] = mapped_column(String(64), nullable=False)
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    value_text: Mapped[str | None] = mapped_column(Text)
    value_json: Mapped[dict | list | None] = mapped_column(JSON)
    file_items: Mapped[list[dict] | None] = mapped_column(JSON)
    review_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    issue_reason: Mapped[str | None] = mapped_column(String(500))
    submitted_by: Mapped[int | None] = mapped_column(Integer)
    submitted_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[int | None] = mapped_column(Integer)
    reviewed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class StudentMaterialFlowRecord(AuditMixin, Base):
    __tablename__ = "student_material_flow_records"

    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), nullable=False, index=True)
    field_id: Mapped[int | None] = mapped_column(ForeignKey("student_material_fields.id"), index=True)
    field_code: Mapped[str | None] = mapped_column(String(64), index=True)
    field_name: Mapped[str | None] = mapped_column(String(100))
    action_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    issue_reason: Mapped[str | None] = mapped_column(String(500))
    operator_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    operator_id: Mapped[int | None] = mapped_column(Integer, index=True)
    operator_name: Mapped[str | None] = mapped_column(String(100))
    payload: Mapped[dict | None] = mapped_column(JSON)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationExamArrangement(AuditMixin, Base):
    __tablename__ = "education_exam_arrangements"

    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), nullable=False, index=True)
    round_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False, index=True)
    payment_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False, index=True)
    attempt_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False, index=True)
    makeup_type: Mapped[str] = mapped_column(String(32), default="NORMAL", nullable=False, index=True)
    registration_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    pre_registration_no: Mapped[str | None] = mapped_column(String(100), index=True)
    is_shortlisted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    shortlisted_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    preselected_exam_time: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    admission_exam_time: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    exam_site: Mapped[str | None] = mapped_column(String(255))
    exam_address: Mapped[str | None] = mapped_column(String(500))
    payment_method: Mapped[str | None] = mapped_column(String(32), index=True)
    time_mismatch: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    admission_ticket_no: Mapped[str | None] = mapped_column(String(100))
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationExamScore(AuditMixin, Base):
    __tablename__ = "education_exam_scores"
    __table_args__ = (
        UniqueConstraint("legacy_exam_id", "order_id", "round_no", "attempt_no", "subject_type", name="uq_education_exam_scores_legacy_attempt_subject"),
    )

    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), nullable=False, index=True)
    round_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payment_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    arrangement_id: Mapped[int | None] = mapped_column(ForeignKey("education_exam_arrangements.id"), index=True)
    rule_subject_id: Mapped[int | None] = mapped_column(ForeignKey("education_exam_rule_subjects.id"), index=True)
    subject_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    subject_name: Mapped[str] = mapped_column(String(64), nullable=False)
    score: Mapped[float | None] = mapped_column(Numeric(6, 2))
    pass_status: Mapped[str] = mapped_column(String(32), default="UNKNOWN", nullable=False, index=True)
    exam_time: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    exam_time_period: Mapped[str | None] = mapped_column(String(20))
    makeup_type: Mapped[str] = mapped_column(String(32), default="NORMAL", nullable=False, index=True)
    legacy_exam_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_student_id: Mapped[int | None] = mapped_column(Integer, index=True)
    synced_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    raw_snapshot: Mapped[dict | None] = mapped_column(JSON)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationSyncTask(AuditMixin, Base):
    __tablename__ = "education_sync_tasks"

    order_id: Mapped[int | None] = mapped_column(ForeignKey("c_orders.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    task_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    task_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    error_type: Mapped[str | None] = mapped_column(String(64), index=True)
    error_message: Mapped[str | None] = mapped_column(String(1000))
    request_payload: Mapped[dict | None] = mapped_column(JSON)
    response_summary: Mapped[dict | None] = mapped_column(JSON)
    started_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)
