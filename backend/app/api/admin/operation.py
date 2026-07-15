from fastapi import APIRouter, Depends, Query

from app.api.deps import require_permission
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.operation import list_operation_coupons

router = APIRouter()


@router.get("/operation/coupons")
def list_operation_coupons_route(
    keyword: str | None = Query(default=None, max_length=100),
    coupon_type: str | None = Query(default=None, alias="couponType"),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    current_user: UnifiedUser = Depends(require_permission("operation:coupon:list")),
):
    """List operation coupons with backend-side filtering and pagination."""
    _ = current_user
    data = list_operation_coupons(
        keyword=keyword,
        coupon_type=coupon_type,
        status=status,
        page=page,
        page_size=page_size,
    )
    return success_response(data, get_request_id())
