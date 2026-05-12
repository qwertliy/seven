from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.product import CourseSkuCreateRequest, CourseSkuUpdateRequest, ProductStatusUpdateRequest
from app.services.product_skus import (
    certificate_map_for_skus,
    create_sku,
    get_sku_stats,
    list_sku_options,
    list_skus as list_skus_service,
    serialize_sku,
    update_sku,
    update_sku_status,
)

router = APIRouter()


@router.get("/product-skus")
def list_skus(
    keyword: str | None = Query(default=None),
    category: str | None = Query(default=None),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    delivery_template: str | None = Query(default=None, alias="deliveryTemplate"),
    sale_mode: str | None = Query(default=None, alias="saleMode"),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:sku:menu")),
):
    """List SKU service items with backend pagination."""
    rows, total = list_skus_service(
        db,
        keyword=keyword,
        category=category,
        certificate_id=certificate_id,
        delivery_template=delivery_template,
        sale_mode=sale_mode,
        status=status,
        page=page,
        page_size=page_size,
    )
    certificate_map = certificate_map_for_skus(db, [item.id for item in rows])
    return success_response(
        {
            "items": [serialize_sku(item, certificate_map.get(item.id, [])) for item in rows],
            "page": page,
            "pageSize": page_size,
            "total": total,
        },
        get_request_id(),
    )


@router.get("/product-skus/stats")
def get_sku_stats_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:sku:menu")),
):
    """Return SKU list summary statistics."""
    return success_response(get_sku_stats(db), get_request_id())


@router.get("/product-skus/options")
def get_sku_options_route(
    certificate_id: int = Query(alias="certificateId"),
    keyword: str | None = Query(default=None),
    category: str | None = Query(default=None),
    status: str = Query(default="ACTIVE"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return SKU options available for one certificate."""
    return success_response(
        list_sku_options(db, certificate_id=certificate_id, keyword=keyword, category=category, status=status),
        get_request_id(),
    )


@router.post("/product-skus")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="CREATE",
    action="education:sku:create",
    default_content="新增SKU",
)
def create_sku_route(
    payload: CourseSkuCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:sku:create")),
):
    """Create a SKU service item."""
    item = create_sku(db, payload, current_user.id)
    certificate_map = certificate_map_for_skus(db, [item.id])
    return success_response(serialize_sku(item, certificate_map.get(item.id, [])), get_request_id(), status_code=201)


@router.put("/product-skus/{sku_id}")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:sku:update",
    default_content="修改SKU",
)
def update_sku_route(
    sku_id: int,
    payload: CourseSkuUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:sku:update")),
):
    """Update a SKU service item."""
    item = update_sku(db, sku_id, payload, current_user.id)
    certificate_map = certificate_map_for_skus(db, [item.id])
    return success_response(serialize_sku(item, certificate_map.get(item.id, [])), get_request_id())


@router.put("/product-skus/{sku_id}/status")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:sku:update-status",
    default_content="修改SKU状态",
)
def update_sku_status_route(
    sku_id: int,
    payload: ProductStatusUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:sku:disable")),
):
    """Update a SKU status."""
    item = update_sku_status(db, sku_id, payload.status, current_user.id)
    certificate_map = certificate_map_for_skus(db, [item.id])
    return success_response(serialize_sku(item, certificate_map.get(item.id, [])), get_request_id())
