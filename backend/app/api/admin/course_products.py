from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.product import (
    CourseProductCreateRequest,
    CourseProductFeeComponentsReplaceRequest,
    CourseProductSortUpdateRequest,
    CourseProductSkuReplaceRequest,
    CourseProductSkuScopesReplaceRequest,
    CourseProductUpdateRequest,
)
from app.services.course_products import (
    certificate_name_map,
    build_product_cascade_tree,
    copy_product,
    create_product,
    delivery_preview,
    fee_component_map,
    get_product_or_404,
    get_fee_component_or_404,
    get_product_stats,
    list_products as list_products_service,
    list_fee_components,
    product_order_count_map,
    product_sku_map,
    list_product_sku_scopes,
    question_bank_options,
    replace_product_sku_scopes,
    replace_product_skus,
    replace_fee_components,
    serialize_product,
    serialize_fee_component,
    update_product,
    update_product_sort_order,
    update_product_status,
)

router = APIRouter()


@router.get("/course-products/question-bank-options")
def get_question_bank_options_route(
    certificate_id: int = Query(alias="certificateId"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:view")),
):
    """Return question banks and current dynamic scope options for a certificate."""
    return success_response(question_bank_options(db, certificate_id), get_request_id())


@router.get("/course-products")
def list_products(
    keyword: str | None = Query(default=None),
    certificate_id: int | None = Query(default=None, alias="certificateId"),
    work_type_id: int | None = Query(default=None, alias="workTypeId"),
    work_level_id: int | None = Query(default=None, alias="workLevelId"),
    work_direction_id: int | None = Query(default=None, alias="workDirectionId"),
    product_type: str | None = Query(default=None, alias="productType"),
    sales_channel: str | None = Query(default=None, alias="salesChannel"),
    status: str | None = Query(default=None),
    sort_by: str | None = Query(default=None, alias="sortBy"),
    sort_order: str | None = Query(default=None, alias="sortOrder"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:view")),
):
    """List course products with backend pagination."""
    rows, total = list_products_service(
        db,
        keyword=keyword,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        product_type=product_type,
        sales_channel=sales_channel,
        status=status,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    sku_map = product_sku_map(db, [item.id for item in rows])
    fee_component_map_result = fee_component_map(db, [item.id for item in rows])
    order_count_map = product_order_count_map(db, [item.id for item in rows])
    name_map = certificate_name_map(db, {item.certificate_id for item in rows})
    return success_response(
        {
            "items": [
                serialize_product(
                    item,
                    name_map.get(item.certificate_id),
                    sku_map.get(item.id, []),
                    fee_component_map_result.get(item.id, []),
                    order_count_map.get(item.id, 0),
                )
                for item in rows
            ],
            "page": page,
            "pageSize": page_size,
            "total": total,
        },
        get_request_id(),
    )


@router.get("/course-products/stats")
def get_product_stats_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:view")),
):
    """Return product summary statistics."""
    return success_response(get_product_stats(db), get_request_id())


@router.get("/course-products/cascade-tree")
def get_product_cascade_tree_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:view")),
):
    """Return active work dimension, certificate and on-shelf product cascade options."""
    return success_response(build_product_cascade_tree(db), get_request_id())


@router.get("/course-products/{product_id}")
def get_product_detail_route(
    product_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:view")),
):
    """Fetch one product detail."""
    item = get_product_or_404(db, product_id)
    sku_map = product_sku_map(db, [item.id])
    fee_map = fee_component_map(db, [item.id])
    name_map = certificate_name_map(db, {item.certificate_id})
    return success_response(
        serialize_product(item, name_map.get(item.certificate_id), sku_map.get(item.id, []), fee_map.get(item.id, [])),
        get_request_id(),
    )


@router.patch("/course-products/{product_id}/sort-order")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:course-product:sort",
    default_content="修改产品排序",
)
def update_product_sort_order_route(
    product_id: int,
    payload: CourseProductSortUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:sort")),
):
    """Update one product display sort order."""
    item = update_product_sort_order(db, product_id, payload, current_user.id)
    sku_map = product_sku_map(db, [item.id])
    fee_map = fee_component_map(db, [item.id])
    order_count_map = product_order_count_map(db, [item.id])
    name_map = certificate_name_map(db, {item.certificate_id})
    return success_response(
        serialize_product(
            item,
            name_map.get(item.certificate_id),
            sku_map.get(item.id, []),
            fee_map.get(item.id, []),
            order_count_map.get(item.id, 0),
        ),
        get_request_id(),
    )


@router.post("/course-products")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="CREATE",
    action="education:course-product:create",
    default_content="新增产品",
)
def create_product_route(
    payload: CourseProductCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:create")),
):
    """Create a course product."""
    item = create_product(db, payload, current_user.id)
    sku_map = product_sku_map(db, [item.id])
    fee_map = fee_component_map(db, [item.id])
    name_map = certificate_name_map(db, {item.certificate_id})
    return success_response(
        serialize_product(item, name_map.get(item.certificate_id), sku_map.get(item.id, []), fee_map.get(item.id, [])),
        get_request_id(),
        status_code=201,
    )


@router.put("/course-products/{product_id}")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:course-product:update",
    default_content="修改产品",
)
def update_product_route(
    product_id: int,
    payload: CourseProductUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:update")),
):
    """Update course product base information."""
    item = update_product(db, product_id, payload, current_user.id)
    sku_map = product_sku_map(db, [item.id])
    fee_map = fee_component_map(db, [item.id])
    name_map = certificate_name_map(db, {item.certificate_id})
    return success_response(
        serialize_product(item, name_map.get(item.certificate_id), sku_map.get(item.id, []), fee_map.get(item.id, [])),
        get_request_id(),
    )


@router.put("/course-products/{product_id}/skus")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:course-product:update-skus",
    default_content="修改产品SKU组合",
)
def replace_product_skus_route(
    product_id: int,
    payload: CourseProductSkuReplaceRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:update")),
):
    """Replace course product SKU combination."""
    item = replace_product_skus(db, product_id, payload, current_user.id)
    sku_map = product_sku_map(db, [item.id])
    fee_map = fee_component_map(db, [item.id])
    name_map = certificate_name_map(db, {item.certificate_id})
    return success_response(
        serialize_product(item, name_map.get(item.certificate_id), sku_map.get(item.id, []), fee_map.get(item.id, [])),
        get_request_id(),
    )


@router.post("/course-products/{product_id}/copy")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="CREATE",
    action="education:course-product:copy",
    default_content="复制产品",
)
def copy_product_route(
    product_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:copy")),
):
    """Copy one course product into a draft."""
    item = copy_product(db, product_id, current_user.id)
    sku_map = product_sku_map(db, [item.id])
    fee_map = fee_component_map(db, [item.id])
    name_map = certificate_name_map(db, {item.certificate_id})
    return success_response(
        serialize_product(item, name_map.get(item.certificate_id), sku_map.get(item.id, []), fee_map.get(item.id, [])),
        get_request_id(),
        status_code=201,
    )


@router.get("/course-products/{product_id}/question-bank-scopes")
def list_product_question_bank_scopes_route(
    product_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:view")),
):
    """List product question-bank scopes."""
    get_product_or_404(db, product_id)
    return success_response(list_product_sku_scopes(db, product_id), get_request_id())


@router.put("/course-products/{product_id}/question-bank-scopes")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:course-product:update-question-bank-scopes",
    default_content="修改产品题库权益范围",
)
def replace_product_question_bank_scopes_route(
    product_id: int,
    payload: CourseProductSkuScopesReplaceRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:question-bank-scope:update")),
):
    """Replace product question-bank scopes."""
    return success_response(replace_product_sku_scopes(db, product_id, payload, current_user.id), get_request_id())


@router.post("/course-products/{product_id}/delivery-preview")
def preview_product_delivery_route(
    product_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:preview")),
):
    """Preview delivery steps for current product configuration."""
    return success_response(delivery_preview(db, product_id), get_request_id())


@router.put("/course-products/{product_id}/on-shelf")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:course-product:on-shelf",
    default_content="上架产品",
)
def on_shelf_product_route(
    product_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:on-shelf")),
):
    """Put a course product on shelf."""
    item = update_product_status(db, product_id, "ON_SHELF", current_user.id)
    sku_map = product_sku_map(db, [item.id])
    fee_map = fee_component_map(db, [item.id])
    name_map = certificate_name_map(db, {item.certificate_id})
    return success_response(
        serialize_product(item, name_map.get(item.certificate_id), sku_map.get(item.id, []), fee_map.get(item.id, [])),
        get_request_id(),
    )


@router.put("/course-products/{product_id}/off-shelf")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:course-product:off-shelf",
    default_content="下架产品",
)
def off_shelf_product_route(
    product_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:off-shelf")),
):
    """Take a course product off shelf."""
    item = update_product_status(db, product_id, "OFF_SHELF", current_user.id)
    sku_map = product_sku_map(db, [item.id])
    fee_map = fee_component_map(db, [item.id])
    name_map = certificate_name_map(db, {item.certificate_id})
    return success_response(
        serialize_product(item, name_map.get(item.certificate_id), sku_map.get(item.id, []), fee_map.get(item.id, [])),
        get_request_id(),
    )


@router.get("/course-products/{product_id}/fee-components")
def list_product_fee_components_route(
    product_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:package:view")),
):
    """List fee components under one product."""
    return success_response([serialize_fee_component(item) for item in list_fee_components(db, product_id)], get_request_id())


@router.put("/course-products/{product_id}/fee-components")
@audit_log(
    module="education",
    module_name="教务管理",
    operation_type="UPDATE",
    action="education:course-product:update-fee-components",
    default_content="修改产品费用构成",
)
def replace_product_fee_components_route(
    product_id: int,
    payload: CourseProductFeeComponentsReplaceRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("product:fee-component:update")),
):
    """Replace product fee components."""
    items = replace_fee_components(db, product_id, payload, current_user.id)
    product = get_product_or_404(db, product_id)
    return success_response(
        {
            "items": [serialize_fee_component(item) for item in items],
            "salePrice": str(product.sale_price) if product.sale_price is not None else None,
        },
        get_request_id(),
    )
