from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_any_permission, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.admin_manage import OperationCouponSaveRequest
from app.services.operation import create_operation_coupon, list_operation_coupons, update_operation_coupon

router = APIRouter()


@router.get("/operation/coupons")
def list_operation_coupons_route(
    keyword: str | None = Query(default=None, max_length=100),
    coupon_type: str | None = Query(default=None, alias="couponType"),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("operation:coupon:list")),
):
    """List operation coupons with backend-side filtering and pagination."""
    _ = current_user
    data = list_operation_coupons(
        db,
        keyword=keyword,
        coupon_type=coupon_type,
        status=status,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())


@router.post("/operation/coupons")
@audit_log(
    module="operation_coupon",
    module_name="运营管理",
    operation_type="CREATE",
    action="operation:coupon:create",
    default_content="新增优惠券",
)
def create_operation_coupon_route(
    payload: OperationCouponSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission(
            "operation:coupon:create",
            "operation:coupon:list",
            "operation:coupon:menu",
        )
    ),
):
    """Create one operation coupon."""
    return success_response(
        create_operation_coupon(
            db,
            current_user=current_user,
            coupon_name=payload.coupon_name,
            coupon_type=payload.coupon_type,
            discount_type=payload.discount_type,
            amount_value=payload.amount_value,
            threshold_type=payload.threshold_type,
            threshold_amount=payload.threshold_amount,
            issued_quantity=payload.issued_quantity,
            valid_start=payload.valid_start,
            valid_end=payload.valid_end,
            enabled=payload.enabled,
            rule_config=payload.rule_config,
            description=payload.description,
        ),
        get_request_id(),
    )


@router.put("/operation/coupons/{coupon_id}")
@audit_log(
    module="operation_coupon",
    module_name="运营管理",
    operation_type="UPDATE",
    action="operation:coupon:update",
    default_content="编辑优惠券",
)
def update_operation_coupon_route(
    coupon_id: int,
    payload: OperationCouponSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(
        require_any_permission(
            "operation:coupon:update",
            "operation:coupon:list",
            "operation:coupon:menu",
        )
    ),
):
    """Update one operation coupon."""
    return success_response(
        update_operation_coupon(
            db,
            coupon_id=coupon_id,
            current_user=current_user,
            coupon_name=payload.coupon_name,
            coupon_type=payload.coupon_type,
            discount_type=payload.discount_type,
            amount_value=payload.amount_value,
            threshold_type=payload.threshold_type,
            threshold_amount=payload.threshold_amount,
            issued_quantity=payload.issued_quantity,
            valid_start=payload.valid_start,
            valid_end=payload.valid_end,
            enabled=payload.enabled,
            rule_config=payload.rule_config,
            description=payload.description,
        ),
        get_request_id(),
    )
