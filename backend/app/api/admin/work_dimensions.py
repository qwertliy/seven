from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.models.certificate import WorkDirection, WorkLevel, WorkType
from app.schemas.certificates import (
    StatusUpdateRequest,
    WorkTypeCourseNameCreateRequest,
    WorkTypeCourseNameUpdateRequest,
    WorkDirectionCreateRequest,
    WorkDirectionUpdateRequest,
    WorkLevelCreateRequest,
    WorkLevelUpdateRequest,
    WorkTypeCreateRequest,
    WorkTypeUpdateRequest,
)
from app.services.certificates import (
    build_work_dimension_tree,
    create_work_type_course_name,
    create_work_direction,
    create_work_level,
    create_work_type,
    delete_work_type_course_name,
    list_work_directions as list_work_directions_service,
    list_work_levels as list_work_levels_service,
    list_work_type_course_names as list_work_type_course_names_service,
    list_work_types as list_work_types_service,
    serialize_work_type_course_name,
    serialize_work_direction,
    serialize_work_level,
    serialize_work_type,
    update_work_type_course_name,
    update_work_type_course_name_status,
    update_work_direction,
    update_work_direction_status,
    update_work_level,
    update_work_level_status,
    update_work_type,
    update_work_type_status,
)

router = APIRouter()


@router.get("/work-types")
def list_work_types_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List work types for certificate basic configuration."""
    items = list_work_types_service(db, keyword=keyword, status=status)
    return success_response([serialize_work_type(item) for item in items], get_request_id())


@router.post("/work-types")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="CREATE",
    action="education:work-type:create",
    default_content="新增工种",
)
def create_work_type_route(
    payload: WorkTypeCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("work-type:create")),
):
    """Create a work type record."""
    item = create_work_type(db, payload)
    return success_response(serialize_work_type(item), get_request_id(), status_code=201)


@router.put("/work-types/{work_type_id}")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:work-type:update",
    default_content="修改工种",
)
def update_work_type_route(
    work_type_id: int,
    payload: WorkTypeUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("work-type:update")),
):
    """Update a work type record."""
    item = update_work_type(db, work_type_id, payload)
    return success_response(serialize_work_type(item), get_request_id())


@router.put("/work-types/{work_type_id}/status")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:work-type:update-status",
    default_content="修改工种状态",
)
def update_work_type_status_route(
    work_type_id: int,
    payload: StatusUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("work-type:update")),
):
    """Update the status of a work type."""
    item = update_work_type_status(db, work_type_id, payload)
    return success_response(serialize_work_type(item), get_request_id())


@router.get("/work-type-course-names")
def list_work_type_course_names_route(
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List schedule course-name configurations grouped by work type."""
    rows = list_work_type_course_names_service(
        db,
        work_type_id=work_type_id,
        keyword=keyword,
        status=status,
    )
    return success_response([serialize_work_type_course_name(item, work_type_name) for item, work_type_name in rows], get_request_id())


@router.post("/work-type-course-names")
@audit_log(
    module="settings",
    module_name="系统设置",
    operation_type="CREATE",
    action="settings:course-name:create",
    default_content="新增课程名称",
)
def create_work_type_course_name_route(
    payload: WorkTypeCourseNameCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:course-name:create")),
):
    """Create a schedule course-name configuration."""
    item = create_work_type_course_name(db, payload)
    work_type = db.query(WorkType.name).filter(WorkType.id == item.work_type_id).first()
    return success_response(
        serialize_work_type_course_name(item, work_type[0] if work_type else None),
        get_request_id(),
        status_code=201,
    )


@router.put("/work-type-course-names/{course_name_id}")
@audit_log(
    module="settings",
    module_name="系统设置",
    operation_type="UPDATE",
    action="settings:course-name:update",
    default_content="编辑课程名称",
)
def update_work_type_course_name_route(
    course_name_id: int,
    payload: WorkTypeCourseNameUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:course-name:update")),
):
    """Update a schedule course-name configuration."""
    item = update_work_type_course_name(db, course_name_id, payload)
    work_type = db.query(WorkType.name).filter(WorkType.id == item.work_type_id).first()
    return success_response(serialize_work_type_course_name(item, work_type[0] if work_type else None), get_request_id())


@router.put("/work-type-course-names/{course_name_id}/status")
@audit_log(
    module="settings",
    module_name="系统设置",
    operation_type="UPDATE",
    action="settings:course-name:status",
    default_content="启停课程名称",
)
def update_work_type_course_name_status_route(
    course_name_id: int,
    payload: StatusUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:course-name:status")),
):
    """Update the status of a schedule course-name configuration."""
    item = update_work_type_course_name_status(db, course_name_id, payload)
    work_type = db.query(WorkType.name).filter(WorkType.id == item.work_type_id).first()
    return success_response(serialize_work_type_course_name(item, work_type[0] if work_type else None), get_request_id())


@router.delete("/work-type-course-names/{course_name_id}")
@audit_log(
    module="settings",
    module_name="系统设置",
    operation_type="DELETE",
    action="settings:course-name:delete",
    default_content="删除课程名称",
)
def delete_work_type_course_name_route(
    course_name_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("settings:course-name:delete")),
):
    """Delete a schedule course-name configuration."""
    delete_work_type_course_name(db, course_name_id)
    return success_response({"deleted": True}, get_request_id())


@router.get("/work-levels")
def list_work_levels_route(
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List work levels with optional type and status filters."""
    rows = list_work_levels_service(
        db,
        work_type_id=work_type_id,
        keyword=keyword,
        status=status,
    )
    data = [serialize_work_level(work_level, work_type_name) for work_level, work_type_name in rows]
    return success_response(data, get_request_id())


@router.post("/work-levels")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="CREATE",
    action="education:work-level:create",
    default_content="新增等级",
)
def create_work_level_route(
    payload: WorkLevelCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("work-level:create")),
):
    """Create a work level record."""
    item = create_work_level(db, payload)
    work_type = db.query(WorkType.name).filter(WorkType.id == item.work_type_id).first()
    return success_response(
        serialize_work_level(item, work_type[0] if work_type else None),
        get_request_id(),
        status_code=201,
    )


@router.put("/work-levels/{work_level_id}")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:work-level:update",
    default_content="修改等级",
)
def update_work_level_route(
    work_level_id: int,
    payload: WorkLevelUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("work-level:update")),
):
    """Update a work level record."""
    item = update_work_level(db, work_level_id, payload)
    work_type = db.query(WorkType.name).filter(WorkType.id == item.work_type_id).first()
    return success_response(serialize_work_level(item, work_type[0] if work_type else None), get_request_id())


@router.put("/work-levels/{work_level_id}/status")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:work-level:update-status",
    default_content="修改等级状态",
)
def update_work_level_status_route(
    work_level_id: int,
    payload: StatusUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("work-level:update")),
):
    """Update the status of a work level."""
    item = update_work_level_status(db, work_level_id, payload)
    work_type = db.query(WorkType.name).filter(WorkType.id == item.work_type_id).first()
    return success_response(serialize_work_level(item, work_type[0] if work_type else None), get_request_id())


@router.get("/work-directions")
def list_work_directions_route(
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """List work directions with optional scope filters."""
    rows = list_work_directions_service(
        db,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        keyword=keyword,
        status=status,
    )
    data = [
        serialize_work_direction(work_direction, work_type_name, work_level_name)
        for work_direction, work_type_name, work_level_name in rows
    ]
    return success_response(data, get_request_id())


@router.post("/work-directions")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="CREATE",
    action="education:work-direction:create",
    default_content="新增方向",
)
def create_work_direction_route(
    payload: WorkDirectionCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("work-direction:create")),
):
    """Create a work direction record."""
    item = create_work_direction(db, payload)
    row = (
        db.query(WorkType.name, WorkLevel.name)
        .outerjoin(WorkLevel, WorkLevel.id == item.work_level_id)
        .filter(WorkType.id == item.work_type_id)
        .first()
    )
    work_type_name = row[0] if row else None
    work_level_name = row[1] if row else None
    return success_response(
        serialize_work_direction(item, work_type_name, work_level_name),
        get_request_id(),
        status_code=201,
    )


@router.put("/work-directions/{work_direction_id}")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:work-direction:update",
    default_content="修改方向",
)
def update_work_direction_route(
    work_direction_id: int,
    payload: WorkDirectionUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("work-direction:update")),
):
    """Update a work direction record."""
    item = update_work_direction(db, work_direction_id, payload)
    row = (
        db.query(WorkType.name, WorkLevel.name)
        .outerjoin(WorkLevel, WorkLevel.id == item.work_level_id)
        .filter(WorkType.id == item.work_type_id)
        .first()
    )
    work_type_name = row[0] if row else None
    work_level_name = row[1] if row else None
    return success_response(
        serialize_work_direction(item, work_type_name, work_level_name),
        get_request_id(),
    )


@router.put("/work-directions/{work_direction_id}/status")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:work-direction:update-status",
    default_content="修改方向状态",
)
def update_work_direction_status_route(
    work_direction_id: int,
    payload: StatusUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("work-direction:update")),
):
    """Update the status of a work direction."""
    item = update_work_direction_status(db, work_direction_id, payload)
    row = (
        db.query(WorkType.name, WorkLevel.name)
        .outerjoin(WorkLevel, WorkLevel.id == item.work_level_id)
        .filter(WorkType.id == item.work_type_id)
        .first()
    )
    work_type_name = row[0] if row else None
    work_level_name = row[1] if row else None
    return success_response(
        serialize_work_direction(item, work_type_name, work_level_name),
        get_request_id(),
    )


@router.get("/work-dimension-tree")
def get_work_dimension_tree(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return the work dimension tree for certificate forms."""
    return success_response(build_work_dimension_tree(db), get_request_id())
