from typing import Any

from pydantic import BaseModel, Field


class MaterialFieldRequest(BaseModel):
    field_code: str = Field(alias="fieldCode", min_length=1, max_length=64)
    field_name: str = Field(alias="fieldName", min_length=1, max_length=100)
    field_type: str = Field(alias="fieldType", min_length=1, max_length=32)
    value_source: str = Field(default="MATERIAL", alias="valueSource", max_length=32)
    option_source: str | None = Field(default=None, alias="optionSource", max_length=32)
    options_json: list[dict[str, Any]] | None = Field(default=None, alias="options")
    validation_rules: dict[str, Any] | None = Field(default=None, alias="validationRules")
    placeholder: str | None = Field(default=None, max_length=255)
    help_text: str | None = Field(default=None, alias="helpText", max_length=500)
    example_file_url: str | None = Field(default=None, alias="exampleFileUrl", max_length=2000)
    is_sensitive: bool = Field(default=False, alias="isSensitive")
    is_file: bool = Field(default=False, alias="isFile")
    status: str = Field(default="ACTIVE", max_length=20)
    remark: str | None = None


class TemplateFieldRequest(BaseModel):
    field_id: int = Field(alias="fieldId", ge=1)
    group_name: str | None = Field(default=None, alias="groupName", max_length=100)
    sort: int = Field(default=0, ge=0)
    is_required: bool = Field(default=False, alias="isRequired")
    allow_student_fill: bool = Field(default=True, alias="allowStudentFill")
    allow_admin_fill: bool = Field(default=True, alias="allowAdminFill")
    need_review: bool = Field(default=False, alias="needReview")
    include_in_official_submit: bool = Field(default=True, alias="includeInOfficialSubmit")
    custom_label: str | None = Field(default=None, alias="customLabel", max_length=100)
    custom_placeholder: str | None = Field(default=None, alias="customPlaceholder", max_length=255)
    custom_help_text: str | None = Field(default=None, alias="customHelpText", max_length=500)
    validation_override: dict[str, Any] | None = Field(default=None, alias="validationOverride")
    remark: str | None = None


class WorkMaterialTemplateRequest(BaseModel):
    work_type_id: int = Field(alias="workTypeId", ge=1)
    template_name: str = Field(alias="templateName", min_length=1, max_length=100)
    status: str = Field(default="ACTIVE", max_length=20)
    description: str | None = None
    fields: list[TemplateFieldRequest] = Field(default_factory=list)
    remark: str | None = None


class ExamRuleTimeNodeRequest(BaseModel):
    exam_month_day: str = Field(alias="examMonthDay", min_length=5, max_length=5)
    node_code: str | None = Field(default=None, alias="nodeCode", max_length=64)
    node_name: str | None = Field(default=None, alias="nodeName", max_length=100)
    sort: int = Field(default=0, ge=0)
    required: bool = True
    remark: str | None = None


class ExamRuleSubjectRequest(BaseModel):
    subject_code: str = Field(alias="subjectCode", min_length=1, max_length=64)
    subject_name: str = Field(alias="subjectName", min_length=1, max_length=100)
    pass_score: int | None = Field(default=None, alias="passScore", ge=0, le=1000)
    sort: int = Field(default=0, ge=0)
    required: bool = True
    remark: str | None = None


class ExamRuleSiteRequest(BaseModel):
    site_name: str = Field(alias="siteName", min_length=1, max_length=255)
    sort: int = Field(default=0, ge=0)
    remark: str | None = None


class ExamRuleSaveRequest(BaseModel):
    work_type_id: int = Field(alias="workTypeId", ge=1)
    rule_name: str | None = Field(default=None, alias="ruleName", max_length=100)
    subject_mode: str = Field(default="SINGLE", alias="subjectMode", max_length=20)
    time_nodes: list[ExamRuleTimeNodeRequest] = Field(default_factory=list, alias="timeNodes")
    subjects: list[ExamRuleSubjectRequest] = Field(default_factory=list)
    sites: list[ExamRuleSiteRequest] = Field(default_factory=list)
    free_makeup_count: int = Field(default=0, alias="freeMakeupCount", ge=0, le=100)
    free_makeup_valid_days: int | None = Field(default=None, alias="freeMakeupValidDays", ge=0, le=3650)
    status: str = Field(default="ACTIVE", max_length=20)
    remark: str | None = None


class MaterialSubmissionItemRequest(BaseModel):
    field_id: int = Field(alias="fieldId", ge=1)
    value_text: str | None = Field(default=None, alias="valueText")
    value_json: dict[str, Any] | list[Any] | bool | int | float | str | None = Field(default=None, alias="valueJson")
    file_items: list[dict[str, Any]] | None = Field(default=None, alias="fileItems")


class MaterialSubmissionSaveRequest(BaseModel):
    items: list[MaterialSubmissionItemRequest] = Field(default_factory=list)


class MaterialReviewItemRequest(BaseModel):
    field_id: int = Field(alias="fieldId", ge=1)
    review_status: str = Field(alias="reviewStatus", min_length=1, max_length=32)
    issue_reason: str | None = Field(default=None, alias="issueReason", max_length=500)


class MaterialReviewRequest(BaseModel):
    items: list[MaterialReviewItemRequest] = Field(min_length=1)
    remark: str | None = Field(default=None, max_length=500)


class LifecycleAdvanceRequest(BaseModel):
    to_node: str = Field(alias="toNode", min_length=1, max_length=40)
    reason: str | None = Field(default=None, max_length=500)


class PreRegistrationRequest(BaseModel):
    pre_registration_no: str = Field(alias="preRegistrationNo", min_length=1, max_length=100)
    round_no: int | None = Field(default=None, alias="roundNo", ge=1)
    payment_no: int | None = Field(default=None, alias="paymentNo", ge=1)
    attempt_no: int | None = Field(default=None, alias="attemptNo", ge=1)
    remark: str | None = None


class ExamArrangementUpdateRequest(BaseModel):
    rule_subject_id: int | None = Field(default=None, alias="ruleSubjectId", ge=1)
    subject_type: str | None = Field(default=None, alias="subjectType", max_length=64)
    subject_name: str | None = Field(default=None, alias="subjectName", max_length=100)
    preselected_exam_time: str | None = Field(default=None, alias="preselectedExamTime")
    admission_exam_time: str | None = Field(default=None, alias="admissionExamTime")
    exam_site: str | None = Field(default=None, alias="examSite", max_length=255)
    exam_address: str | None = Field(default=None, alias="examAddress", max_length=500)
    payment_method: str | None = Field(default=None, alias="paymentMethod", max_length=32)
    admission_ticket_no: str | None = Field(default=None, alias="admissionTicketNo", max_length=100)
    remark: str | None = None


class ExamTimeImportRequest(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)


class LifecycleScoreImportSubjectRequest(BaseModel):
    subject_code: str = Field(alias="subjectCode", min_length=1, max_length=64)
    subject_name: str = Field(alias="subjectName", min_length=1, max_length=100)
    score: float | None = Field(default=None, ge=0, le=1000)


class LifecycleScoreImportRowRequest(BaseModel):
    row_no: int = Field(alias="rowNo", ge=1)
    student_name: str | None = Field(default=None, alias="studentName", max_length=64)
    id_card_no: str | None = Field(default=None, alias="idCardNo", max_length=32)
    exam_time: str | None = Field(default=None, alias="examTime", max_length=64)
    subjects: list[LifecycleScoreImportSubjectRequest] = Field(default_factory=list)


class LifecycleScoreImportRequest(BaseModel):
    work_type_id: int = Field(alias="workTypeId", ge=1)
    rows: list[LifecycleScoreImportRowRequest] = Field(default_factory=list)


class AppraisalFeeApplicationPreviewRequest(BaseModel):
    order_ids: list[int] = Field(default_factory=list, alias="orderIds")
    appraisal_org_name: str | None = Field(default=None, alias="appraisalOrgName", max_length=200)


class AppraisalFeeApplicationCreateRequest(BaseModel):
    order_ids: list[int] = Field(alias="orderIds", min_length=1)
    appraisal_org_name: str | None = Field(default=None, alias="appraisalOrgName", max_length=200)
    apply_reason: str | None = Field(default=None, alias="applyReason", max_length=1000)


class AppraisalFeeAdvancePaymentRequest(BaseModel):
    amount: float | None = Field(default=None, ge=0, le=100000)
    remark: str | None = Field(default=None, max_length=500)


class CertificateReceiveRequest(BaseModel):
    receiver_type: str = Field(alias="receiverType", min_length=1, max_length=32)
    received_at: str = Field(alias="receivedAt", min_length=1, max_length=64)
    certificate_number: str | None = Field(default=None, alias="certificateNumber", max_length=100)
    receive_file: list[dict[str, Any]] | None = Field(default=None, alias="receiveFile")


class ExamScoreSubjectSaveRequest(BaseModel):
    id: int | None = Field(default=None, ge=1)
    rule_subject_id: int | None = Field(default=None, alias="ruleSubjectId", ge=1)
    subject_type: str | None = Field(default=None, alias="subjectType", max_length=64)
    subject_name: str | None = Field(default=None, alias="subjectName", max_length=100)
    score: float | None = Field(default=None, ge=0, le=1000)
    pass_status: str = Field(default="UNKNOWN", alias="passStatus", max_length=32)
    exam_time: str | None = Field(default=None, alias="examTime")
    exam_time_period: str | None = Field(default=None, alias="examTimePeriod", max_length=20)
    remark: str | None = None


class ExamScoreAttemptSaveRequest(BaseModel):
    round_no: int = Field(alias="roundNo", ge=1)
    payment_no: int | None = Field(default=None, alias="paymentNo", ge=1)
    attempt_no: int = Field(alias="attemptNo", ge=1)
    makeup_type: str = Field(default="NORMAL", alias="makeupType", max_length=32)
    subjects: list[ExamScoreSubjectSaveRequest] = Field(default_factory=list)


class ExamScoreAttemptDeleteRequest(BaseModel):
    round_no: int = Field(alias="roundNo", ge=1)
    payment_no: int | None = Field(default=None, alias="paymentNo", ge=1)
    attempt_no: int = Field(alias="attemptNo", ge=1)


class ExamScoreSaveRequest(BaseModel):
    batches: list[ExamScoreAttemptSaveRequest] = Field(default_factory=list)
    deleted_attempts: list[ExamScoreAttemptDeleteRequest] = Field(default_factory=list, alias="deletedAttempts")
