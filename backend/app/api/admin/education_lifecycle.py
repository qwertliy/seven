from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_operation_data_scope, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.education_lifecycle import (
    CertificateReceiveRequest,
    ExamArrangementUpdateRequest,
    ExamScoreSaveRequest,
    ExamRuleSaveRequest,
    ExamTimeImportRequest,
    LifecycleScoreImportRequest,
    AppraisalFeeAdvancePaymentRequest,
    AppraisalFeeApplicationCreateRequest,
    AppraisalFeeApplicationPreviewRequest,
    LifecycleAdvanceRequest,
    MaterialFieldRequest,
    MaterialReviewRequest,
    MaterialSubmissionSaveRequest,
    PreRegistrationRequest,
    WorkMaterialTemplateRequest,
)
from app.services.education_lifecycle import (
    advance_lifecycle,
    assert_lifecycle_orders_operation_scope,
    create_material_field,
    create_legacy_exam_sync_task,
    create_sync_task,
    get_exam_score_detail,
    get_exam_rule_detail,
    get_lifecycle_score_import_template,
    get_material_submissions,
    get_material_review_detail,
    lifecycle_overview,
    list_lifecycle_work_types,
    list_exam_scores,
    list_exam_rules,
    list_lifecycles,
    list_sync_tasks,
    list_material_fields,
    list_material_reviews,
    list_work_material_templates,
    import_exam_time_shortlist,
    import_lifecycle_exam_scores,
    register_pre_registration,
    save_material_submissions,
    review_material_submissions,
    save_exam_rule,
    save_exam_scores,
    save_certificate_receive_info,
    save_work_material_template,
    update_exam_arrangement,
    update_material_field,
)
from app.services.finance import create_appraisal_fee_advance_payment, create_finance_appraisal_fee_application_from_orders, preview_finance_appraisal_fee_application


router = APIRouter()


@router.get("/education/lifecycle/work-types")
def list_lifecycle_work_types_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:view")),
):
    """List work types available in lifecycle page."""
    return success_response(list_lifecycle_work_types(db), get_request_id())


@router.get("/education/lifecycle/overview")
def lifecycle_overview_route(
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:view")),
):
    """Fetch lifecycle overview stats for one work type."""
    return success_response(lifecycle_overview(db, current_user, work_type_id=work_type_id), get_request_id())


@router.get("/education/lifecycle/students")
def lifecycle_list_route(
    keyword: str | None = Query(default=None, max_length=100),
    current_node: str | None = Query(default=None, alias="currentNode", max_length=40),
    exam_time_stage: str | None = Query(default=None, alias="examTimeStage", max_length=32),
    appraisal_fee_status: str | None = Query(default=None, alias="appraisalFeeStatus", max_length=32),
    exam_next_action: str | None = Query(default=None, alias="examNextAction", max_length=32),
    certificate_status: str | None = Query(default=None, alias="certificateStatus", max_length=32),
    node_status: str | None = Query(default=None, alias="nodeStatus", max_length=32),
    warning_status: str | None = Query(default=None, alias="warningStatus", max_length=32),
    material_status: str | None = Query(default=None, alias="materialStatus", max_length=32),
    teacher_id: int | None = Query(default=None, alias="teacherId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:view")),
):
    """List lifecycle records for one work type."""
    items, total = list_lifecycles(
        db,
        current_user,
        keyword=keyword,
        current_node=current_node,
        exam_time_stage=exam_time_stage,
        appraisal_fee_status=appraisal_fee_status,
        exam_next_action=exam_next_action,
        certificate_status=certificate_status,
        node_status=node_status,
        warning_status=warning_status,
        material_status=material_status,
        teacher_id=teacher_id,
        work_type_id=work_type_id,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/education/student-material-reviews")
def list_material_reviews_route(
    keyword: str | None = Query(default=None, max_length=100),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    review_status: str | None = Query(default=None, alias="reviewStatus", max_length=32),
    warning_status: str | None = Query(default=None, alias="warningStatus", max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-material-review:view")),
):
    """List student material review packages."""
    items, total, stats = list_material_reviews(
        db,
        current_user,
        keyword=keyword,
        work_type_id=work_type_id,
        review_status=review_status,
        warning_status=warning_status,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats}, get_request_id())


@router.get("/education/student-material-reviews/{order_id}")
def get_material_review_detail_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-material-review:view")),
):
    """Get one student material review detail."""
    return success_response(get_material_review_detail(db, current_user, order_id), get_request_id())


@router.post("/education/student-material-reviews/{order_id}/review")
@audit_log(module="education", module_name="教务管理", operation_type="REVIEW", action="education:student-material-review:review", default_content="审核报名资料")
def review_material_submissions_route(
    order_id: int,
    payload: MaterialReviewRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-material-review:review")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:student-material-review:review",
            fallback_module="education:student-material-review:menu",
        )
    ),
):
    """Review one student's material submissions."""
    return success_response(review_material_submissions(db, current_user, order_id, payload, operation_scope=operation_scope), get_request_id())


@router.post("/education/lifecycle/students/{order_id}/advance")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:lifecycle:advance", default_content="推进工种生命周期节点")
def advance_lifecycle_route(
    order_id: int,
    payload: LifecycleAdvanceRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:advance")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:advance",
            fallback_module="education:lifecycle:view",
        )
    ),
):
    """Advance one lifecycle record with generic permissions."""
    return success_response(advance_lifecycle(db, current_user, order_id, payload, operation_scope=operation_scope), get_request_id())


@router.put("/education/lifecycle/students/{order_id}/exam-arrangements")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:lifecycle:exam-time:update", default_content="维护工种生命周期考试时间")
def update_lifecycle_exam_arrangement_route(
    order_id: int,
    payload: ExamArrangementUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:exam-time:update")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:exam-time:update",
            fallback_module="education:lifecycle:view",
        )
    ),
):
    """Create or update one lifecycle exam arrangement with generic permissions."""
    return success_response(update_exam_arrangement(db, current_user, order_id, payload, operation_scope=operation_scope), get_request_id())


@router.post("/education/lifecycle/students/{order_id}/materials")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:lifecycle:material:update", default_content="保存工种生命周期资料")
def save_lifecycle_materials_route(
    order_id: int,
    payload: MaterialSubmissionSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:material:update")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:material:update",
            fallback_module="education:lifecycle:view",
        )
    ),
):
    """Save lifecycle material submissions with generic permissions."""
    return success_response(save_material_submissions(db, current_user, order_id, payload, operation_scope=operation_scope), get_request_id())


@router.get("/education/lifecycle/exam-scores/import-template")
def get_lifecycle_score_import_template_route(
    work_type_id: int = Query(alias="workTypeId"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:score:import")),
):
    """Return score import template columns for one non-fire lifecycle work type."""
    _ = current_user
    return success_response(get_lifecycle_score_import_template(db, work_type_id), get_request_id())


@router.post("/education/lifecycle/exam-scores/import")
@audit_log(module="education", module_name="教务管理", operation_type="IMPORT", action="education:lifecycle:score:import", default_content="导入通用生命周期考试成绩")
def import_lifecycle_exam_scores_route(
    payload: LifecycleScoreImportRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:score:import")),
):
    """Import exam scores for non-fire lifecycle work types."""
    return success_response(import_lifecycle_exam_scores(db, current_user, payload), get_request_id())


@router.get("/education/lifecycle/students/{order_id}/materials")
def get_lifecycle_materials_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:detail")),
):
    """Get lifecycle material submissions with generic permissions."""
    return success_response(get_material_submissions(db, current_user, order_id), get_request_id())


@router.get("/education/exam-scores")
def list_exam_scores_route(
    keyword: str | None = Query(default=None, max_length=100),
    teacher_id: int | None = Query(default=None, alias="teacherId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    round_no: int | None = Query(default=None, alias="roundNo", ge=1),
    exam_status: str | None = Query(default=None, alias="examStatus", max_length=40),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-score:view")),
):
    """List education exam score management rows."""
    items, total, status_counts = list_exam_scores(
        db,
        current_user,
        keyword=keyword,
        teacher_id=teacher_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        certificate_id=certificate_id,
        round_no=round_no,
        exam_status=exam_status,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total, "statusCounts": status_counts}, get_request_id())


@router.get("/education/exam-scores/{order_id}")
def get_exam_score_detail_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-score:detail")),
):
    """Get one education exam score detail."""
    return success_response(get_exam_score_detail(db, current_user, order_id), get_request_id())


@router.put("/education/exam-scores/{order_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:exam-score:update", default_content="维护考试信息")
def save_exam_scores_route(
    order_id: int,
    payload: ExamScoreSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-score:update")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:exam-score:update",
            fallback_module="education:exam-score:menu",
        )
    ),
):
    """Save one education exam score detail."""
    return success_response(save_exam_scores(db, current_user, order_id, payload, operation_scope=operation_scope), get_request_id())


@router.post("/education/exam-scores/sync-tasks")
@audit_log(module="education", module_name="教务管理", operation_type="SYNC", action="education:exam-score:sync", default_content="创建老系统考试成绩同步任务")
def create_exam_score_sync_task_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-score:sync")),
):
    """Create one legacy exam sync task placeholder for sync-service."""
    return success_response(create_legacy_exam_sync_task(db, current_user), get_request_id(), status_code=201)


@router.get("/education/exam-rules")
def list_exam_rules_route(
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    keyword: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None, max_length=20),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-rule:view")),
):
    """List work-type exam rules."""
    items, total = list_exam_rules(db, work_type_id=work_type_id, keyword=keyword, status=status, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/education/exam-rules/{rule_id}")
def get_exam_rule_route(
    rule_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-rule:detail")),
):
    """Get one work-type exam rule detail."""
    return success_response(get_exam_rule_detail(db, rule_id), get_request_id())


@router.post("/education/exam-rules")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:exam-rule:create", default_content="新增考试规则")
def create_exam_rule_route(
    payload: ExamRuleSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-rule:create")),
):
    """Create one work-type exam rule."""
    return success_response(save_exam_rule(db, current_user, payload), get_request_id(), status_code=201)


@router.put("/education/exam-rules/{rule_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:exam-rule:update", default_content="修改考试规则")
def update_exam_rule_route(
    rule_id: int,
    payload: ExamRuleSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:exam-rule:update")),
):
    """Update one work-type exam rule."""
    return success_response(save_exam_rule(db, current_user, payload, rule_id=rule_id), get_request_id())


@router.get("/education/student-material/fields")
def list_material_fields_route(
    keyword: str | None = Query(default=None, max_length=100),
    field_type: str | None = Query(default=None, alias="fieldType", max_length=32),
    status: str | None = Query(default=None, max_length=20),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-material:view")),
):
    """List student material field definitions."""
    items, total = list_material_fields(db, keyword=keyword, field_type=field_type, status=status, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/education/student-material/fields")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:student-material-field:manage", default_content="新增学员资料字段")
def create_material_field_route(
    payload: MaterialFieldRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-material-field:manage")),
):
    """Create one student material field definition."""
    return success_response(create_material_field(db, current_user, payload), get_request_id(), status_code=201)


@router.put("/education/student-material/fields/{field_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:student-material-field:manage", default_content="修改学员资料字段")
def update_material_field_route(
    field_id: int,
    payload: MaterialFieldRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-material-field:manage")),
):
    """Update one student material field definition."""
    return success_response(update_material_field(db, current_user, field_id, payload), get_request_id())


@router.get("/education/work-material-templates")
def list_work_material_templates_route(
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    keyword: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None, max_length=20),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:student-material:view")),
):
    """List work material templates."""
    items, total = list_work_material_templates(db, work_type_id=work_type_id, keyword=keyword, status=status, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/education/work-material-templates")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:work-material-template:manage", default_content="新增工种资料模板")
def create_work_material_template_route(
    payload: WorkMaterialTemplateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:work-material-template:manage")),
):
    """Create one work material template."""
    return success_response(save_work_material_template(db, current_user, payload), get_request_id(), status_code=201)


@router.put("/education/work-material-templates/{template_id}")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:work-material-template:manage", default_content="修改工种资料模板")
def update_work_material_template_route(
    template_id: int,
    payload: WorkMaterialTemplateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:work-material-template:manage")),
):
    """Update one work material template."""
    return success_response(save_work_material_template(db, current_user, payload, template_id=template_id), get_request_id())


@router.get("/education/lifecycle/fire-operator/overview")
def fire_operator_overview_route(
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:view")),
):
    """Fetch fire operator lifecycle overview stats."""
    return success_response(lifecycle_overview(db, current_user, work_type_id=work_type_id), get_request_id())


@router.get("/education/lifecycle/fire-operator/students")
def fire_operator_lifecycle_list_route(
    keyword: str | None = Query(default=None, max_length=100),
    current_node: str | None = Query(default=None, alias="currentNode", max_length=40),
    exam_time_stage: str | None = Query(default=None, alias="examTimeStage", max_length=32),
    appraisal_fee_status: str | None = Query(default=None, alias="appraisalFeeStatus", max_length=32),
    exam_next_action: str | None = Query(default=None, alias="examNextAction", max_length=32),
    certificate_status: str | None = Query(default=None, alias="certificateStatus", max_length=32),
    node_status: str | None = Query(default=None, alias="nodeStatus", max_length=32),
    warning_status: str | None = Query(default=None, alias="warningStatus", max_length=32),
    material_status: str | None = Query(default=None, alias="materialStatus", max_length=32),
    teacher_id: int | None = Query(default=None, alias="teacherId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    sort_field: str | None = Query(default=None, alias="sortField", max_length=32),
    sort_order: str | None = Query(default=None, alias="sortOrder", max_length=16),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=200),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:view")),
):
    """List fire operator lifecycle records."""
    items, total = list_lifecycles(
        db,
        current_user,
        keyword=keyword,
        current_node=current_node,
        exam_time_stage=exam_time_stage,
        appraisal_fee_status=appraisal_fee_status,
        exam_next_action=exam_next_action,
        certificate_status=certificate_status,
        node_status=node_status,
        warning_status=warning_status,
        material_status=material_status,
        teacher_id=teacher_id,
        work_type_id=work_type_id,
        sort_field=sort_field,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
        fire_only=True,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/education/lifecycle/fire-operator/students/{order_id}/advance")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:lifecycle:fire-operator:advance", default_content="推进消防设施操作员生命周期节点")
def advance_fire_operator_lifecycle_route(
    order_id: int,
    payload: LifecycleAdvanceRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:advance")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:fire-operator:advance",
            fallback_module="education:lifecycle:fire-operator:view",
        )
    ),
):
    """Advance one fire operator lifecycle record."""
    return success_response(advance_lifecycle(db, current_user, order_id, payload, operation_scope=operation_scope), get_request_id())


@router.post("/education/lifecycle/fire-operator/students/{order_id}/pre-registration")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:lifecycle:fire-operator:pre-registration", default_content="登记消防设施操作员预报名编号")
def register_fire_operator_pre_registration_route(
    order_id: int,
    payload: PreRegistrationRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:pre-registration")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:fire-operator:pre-registration",
            fallback_module="education:lifecycle:fire-operator:view",
        )
    ),
):
    """Register pre-registration number and create the current exam arrangement."""
    return success_response(
        register_pre_registration(db, current_user, order_id, payload, operation_scope=operation_scope),
        get_request_id(),
        status_code=201,
    )


@router.post("/education/lifecycle/fire-operator/students/{order_id}/materials")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:lifecycle:fire-operator:material:update", default_content="保存消防设施操作员资料")
def save_fire_operator_materials_route(
    order_id: int,
    payload: MaterialSubmissionSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:material:update")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:fire-operator:material:update",
            fallback_module="education:lifecycle:fire-operator:view",
        )
    ),
):
    """Save fire operator material submissions."""
    return success_response(save_material_submissions(db, current_user, order_id, payload, operation_scope=operation_scope), get_request_id())


@router.get("/education/lifecycle/fire-operator/students/{order_id}/materials")
def get_fire_operator_materials_route(
    order_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:detail")),
):
    """Get fire operator material submissions."""
    return success_response(get_material_submissions(db, current_user, order_id), get_request_id())


@router.post("/education/lifecycle/fire-operator/students/{order_id}/sync-tasks")
@audit_log(module="education", module_name="教务管理", operation_type="SYNC", action="education:lifecycle:fire-operator:sync", default_content="创建消防设施操作员鉴定站同步任务")
def create_fire_operator_sync_task_route(
    order_id: int,
    task_type: str = Query(alias="taskType", max_length=40),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:score-sync")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:fire-operator:score-sync",
            fallback_module="education:lifecycle:fire-operator:view",
        )
    ),
):
    """Create one fire operator sync task placeholder."""
    return success_response(create_sync_task(db, current_user, order_id, task_type, operation_scope=operation_scope), get_request_id(), status_code=201)


@router.get("/education/lifecycle/fire-operator/students/{order_id}/sync-tasks")
def list_fire_operator_sync_tasks_route(
    order_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:sync-history")),
):
    """List station sync task history for one fire operator order."""
    return success_response(list_sync_tasks(db, current_user, order_id, page=page, page_size=page_size), get_request_id())


@router.put("/education/lifecycle/fire-operator/students/{order_id}/exam-arrangements")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:lifecycle:fire-operator:exam-time:update", default_content="维护消防设施操作员考试时间")
def update_fire_operator_exam_arrangement_route(
    order_id: int,
    payload: ExamArrangementUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:exam-time:update")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:fire-operator:exam-time:update",
            fallback_module="education:lifecycle:fire-operator:view",
        )
    ),
):
    """Create or update one fire operator exam arrangement."""
    return success_response(update_exam_arrangement(db, current_user, order_id, payload, operation_scope=operation_scope), get_request_id())


@router.post("/education/lifecycle/fire-operator/exam-time/import")
@audit_log(module="education", module_name="教务管理", operation_type="IMPORT", action="education:lifecycle:fire-operator:exam-time:import", default_content="导入鉴定站入围名单")
def import_fire_operator_exam_time_shortlist_route(
    payload: ExamTimeImportRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:exam-time:import")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:fire-operator:exam-time:import",
            fallback_module="education:lifecycle:fire-operator:view",
        )
    ),
):
    """Import shortlisted students for exam time confirmation."""
    return success_response(import_exam_time_shortlist(db, current_user, payload.items, operation_scope=operation_scope), get_request_id())


@router.post("/education/lifecycle/fire-operator/appraisal-fee-applications/preview")
def preview_fire_operator_appraisal_fee_application_route(
    payload: AppraisalFeeApplicationPreviewRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:appraisal-fee:apply")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:fire-operator:appraisal-fee:apply",
            fallback_module="education:lifecycle:fire-operator:view",
        )
    ),
):
    """Preview appraisal fee payout eligibility for shortlisted orders."""
    assert_lifecycle_orders_operation_scope(
        db,
        current_user,
        payload.order_ids,
        operation_scope,
        "LIFECYCLE-APPRAISAL-FEE-APPLY-FORBIDDEN",
        "当前数据不在鉴定费申请权限范围内",
    )
    return success_response(
        preview_finance_appraisal_fee_application(
            db,
            current_user,
            payload.order_ids,
            appraisal_org_name=payload.appraisal_org_name,
        ),
        get_request_id(),
    )


@router.post("/education/lifecycle/fire-operator/appraisal-fee-applications")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:lifecycle:fire-operator:appraisal-fee:apply", default_content="批量发起鉴定费支出申请", is_sensitive=True)
def create_fire_operator_appraisal_fee_application_route(
    payload: AppraisalFeeApplicationCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:appraisal-fee:apply")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:fire-operator:appraisal-fee:apply",
            fallback_module="education:lifecycle:fire-operator:view",
        )
    ),
):
    """Create appraisal fee payout application from shortlisted orders."""
    assert_lifecycle_orders_operation_scope(
        db,
        current_user,
        payload.order_ids,
        operation_scope,
        "LIFECYCLE-APPRAISAL-FEE-APPLY-FORBIDDEN",
        "当前数据不在鉴定费申请权限范围内",
    )
    return success_response(
        create_finance_appraisal_fee_application_from_orders(
            db,
            current_user,
            order_ids=payload.order_ids,
            appraisal_org_name=payload.appraisal_org_name,
            apply_reason=payload.apply_reason,
        ),
        get_request_id(),
        status_code=201,
    )


@router.post("/education/lifecycle/fire-operator/students/{order_id}/appraisal-fee-advance-payments")
@audit_log(module="education", module_name="教务管理", operation_type="CREATE", action="education:lifecycle:fire-operator:appraisal-fee:advance-payment", default_content="发起代缴鉴定费", is_sensitive=True)
def create_fire_operator_appraisal_fee_advance_payment_route(
    order_id: int,
    payload: AppraisalFeeAdvancePaymentRequest | None = None,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:appraisal-fee:advance-payment")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:fire-operator:appraisal-fee:advance-payment",
            fallback_module="education:lifecycle:fire-operator:view",
        )
    ),
):
    """Create an appraisal fee advance payment document for one fire-operator student."""
    assert_lifecycle_orders_operation_scope(
        db,
        current_user,
        [order_id],
        operation_scope,
        "LIFECYCLE-APPRAISAL-FEE-ADVANCE-FORBIDDEN",
        "当前数据不在代缴鉴定费权限范围内",
    )
    payload = payload or AppraisalFeeAdvancePaymentRequest.model_validate({})
    return success_response(
        create_appraisal_fee_advance_payment(
            db,
            current_user,
            order_id,
            amount=payload.amount,
            remark=payload.remark,
        ),
        get_request_id(),
        status_code=201,
    )


@router.put("/education/lifecycle/fire-operator/students/{order_id}/certificate-receive")
@audit_log(module="education", module_name="教务管理", operation_type="UPDATE", action="education:lifecycle:fire-operator:certificate:receive", default_content="登记消防设施操作员领证信息")
def save_fire_operator_certificate_receive_route(
    order_id: int,
    payload: CertificateReceiveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("education:lifecycle:fire-operator:certificate:receive")),
    operation_scope: dict = Depends(
        require_operation_data_scope(
            "education:lifecycle:fire-operator:certificate:receive",
            fallback_module="education:lifecycle:fire-operator:view",
        )
    ),
):
    """Save certificate receive information for one passed fire-operator student."""
    return success_response(save_certificate_receive_info(db, current_user, order_id, payload, operation_scope=operation_scope), get_request_id())
