from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, require_any_permission, require_permission
from app.core.operation_audit import audit_log
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.finance import list_channel_fund_ledgers
from app.schemas.admin_manage import (
    SystemOrderChannelCreateRequest,
    SystemOrderChannelPriceSaveRequest,
    SystemOrderChannelUpdateRequest,
    SystemSupplierCreateRequest,
    SystemSupplierPaymentAccountRequest,
    SystemSupplierProductPriceSaveRequest,
    SystemSupplierUpdateRequest,
)
from app.services.system_order_channels import (
    create_system_order_channel,
    delete_system_order_channel,
    get_system_order_channel_detail,
    list_system_order_channel_orders,
    list_system_order_channel_requests,
    list_system_order_channels,
    list_system_order_channel_options,
    resubmit_system_order_channel_price_request,
    save_system_order_channel_prices,
    update_system_order_channel,
)
from app.services.system_suppliers import (
    create_system_supplier,
    create_system_supplier_payment_account,
    delete_system_supplier_payment_account,
    get_system_supplier_detail,
    list_system_supplier_orders,
    list_system_supplier_payment_accounts,
    list_system_supplier_options,
    list_system_suppliers,
    save_system_supplier_prices,
    set_system_supplier_payment_account_default,
    set_system_supplier_status,
    update_system_supplier,
    update_system_supplier_payment_account,
)
router = APIRouter()


@router.get("/system/order-channels")
def list_system_order_channels_route(
    keyword: str | None = None,
    channel_type: str | None = None,
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:view")),
):
    """List order channels."""
    items, total = list_system_order_channels(db, current_user, keyword=keyword, channel_type=channel_type, status=status, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/system/order-channels/options")
def list_system_order_channel_options_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("system:order-channel:view", "crm:c-deal:create", "crm:c-deal:rebate-apply")),
):
    """List order channel options."""
    return success_response(list_system_order_channel_options(db, current_user), get_request_id())


@router.get("/system/order-channels/{channel_id}")
def get_system_order_channel_detail_route(
    channel_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:view")),
):
    """Get one order channel detail."""
    return success_response(get_system_order_channel_detail(db, channel_id, current_user), get_request_id())


@router.get("/system/order-channels/{channel_id}/requests")
def list_system_order_channel_requests_route(
    channel_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:view")),
):
    """List order channel approval records."""
    return success_response(list_system_order_channel_requests(db, channel_id, current_user), get_request_id())


@router.get("/system/order-channels/{channel_id}/orders")
def list_system_order_channel_orders_route(
    channel_id: int,
    keyword: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:orders")),
):
    """List orders brought in by one order channel."""
    items, total = list_system_order_channel_orders(
        db,
        channel_id,
        current_user,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/system/order-channels/{channel_id}/fund-ledgers")
def list_system_order_channel_fund_ledgers_route(
    channel_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:view")),
):
    """List income fund ledgers linked to one order channel."""
    return success_response(list_channel_fund_ledgers(db, channel_id, current_user), get_request_id())


@router.post("/system/order-channels")
@audit_log(module="system", module_name="系统管理", operation_type="CREATE", action="system:order-channel:create", default_content="新增成交渠道")
def create_system_order_channel_route(
    payload: SystemOrderChannelCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:create")),
):
    """Create one order channel."""
    return success_response(create_system_order_channel(db, payload, current_user), get_request_id(), status_code=201)


@router.put("/system/order-channels/{channel_id}")
@audit_log(module="system", module_name="系统管理", operation_type="UPDATE", action="system:order-channel:update", default_content="修改成交渠道")
def update_system_order_channel_route(
    channel_id: int,
    payload: SystemOrderChannelUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:update")),
):
    """Update one order channel."""
    return success_response(update_system_order_channel(db, channel_id, payload, current_user), get_request_id())


@router.post("/system/order-channels/{channel_id}/product-prices")
@audit_log(module="system", module_name="系统管理", operation_type="UPDATE", action="system:order-channel:price", default_content="配置渠道产品底价")
def save_system_order_channel_prices_route(
    channel_id: int,
    payload: SystemOrderChannelPriceSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:price")),
):
    """Save channel product prices."""
    return success_response(
        save_system_order_channel_prices(db, channel_id, payload.product_prices, current_user),
        get_request_id(),
    )


@router.post("/system/order-channels/{channel_id}/requests/{request_id}/resubmit")
@audit_log(module="system", module_name="系统管理", operation_type="CREATE", action="system:order-channel:price", default_content="重新提交渠道底价审核")
def resubmit_system_order_channel_price_request_route(
    channel_id: int,
    request_id: int,
    payload: SystemOrderChannelPriceSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:price")),
):
    """Resubmit rejected channel product prices."""
    return success_response(
        resubmit_system_order_channel_price_request(db, channel_id, request_id, payload.product_prices, current_user),
        get_request_id(),
    )


@router.delete("/system/order-channels/{channel_id}")
@audit_log(module="system", module_name="系统管理", operation_type="DELETE", action="system:order-channel:disable", default_content="删除成交渠道")
def delete_system_order_channel_route(
    channel_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:order-channel:disable")),
):
    """Delete one order channel."""
    delete_system_order_channel(db, channel_id, current_user)
    return success_response({"deleted": True}, get_request_id())


@router.get("/system/suppliers")
def list_system_suppliers_route(
    keyword: str | None = None,
    supplier_type: str | None = Query(default=None, alias="supplierType"),
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:view")),
):
    """List suppliers."""
    items, total = list_system_suppliers(db, current_user, keyword=keyword, supplier_type=supplier_type, status=status, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/system/supplier-product-prices/options")
def list_system_supplier_product_price_options_route(
    keyword: str | None = None,
    product_id: int | None = Query(default=None, alias="productId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("system:supplier:view", "crm:c-deal:create", "education:student-order:supplier-assign", "education:student-order:supplier-expense-apply")),
):
    """List active supplier product price options."""
    items, total = list_system_supplier_options(db, current_user, keyword=keyword, product_id=product_id, page=page, page_size=page_size)
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.get("/system/suppliers/{supplier_id}")
def get_system_supplier_detail_route(
    supplier_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:view")),
):
    """Get one supplier detail."""
    return success_response(get_system_supplier_detail(db, supplier_id, current_user), get_request_id())


@router.get("/system/suppliers/{supplier_id}/orders")
def list_system_supplier_orders_route(
    supplier_id: int,
    keyword: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:view")),
):
    """List orders bound to one supplier."""
    items, total = list_system_supplier_orders(
        db,
        supplier_id,
        current_user,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )
    return success_response({"items": items, "page": page, "pageSize": page_size, "total": total}, get_request_id())


@router.post("/system/suppliers")
@audit_log(module="system", module_name="系统管理", operation_type="CREATE", action="system:supplier:create", default_content="新增供应商")
def create_system_supplier_route(
    payload: SystemSupplierCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:create")),
):
    """Create one supplier."""
    return success_response(create_system_supplier(db, payload, current_user), get_request_id(), status_code=201)


@router.put("/system/suppliers/{supplier_id}")
@audit_log(module="system", module_name="系统管理", operation_type="UPDATE", action="system:supplier:update", default_content="编辑供应商")
def update_system_supplier_route(
    supplier_id: int,
    payload: SystemSupplierUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:update")),
):
    """Update one supplier."""
    return success_response(update_system_supplier(db, supplier_id, payload, current_user), get_request_id())


@router.post("/system/suppliers/{supplier_id}/enable")
@audit_log(module="system", module_name="系统管理", operation_type="UPDATE", action="system:supplier:enable", default_content="启用供应商")
def enable_system_supplier_route(
    supplier_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:enable")),
):
    """Enable one supplier."""
    return success_response(set_system_supplier_status(db, supplier_id, "ACTIVE", current_user), get_request_id())


@router.post("/system/suppliers/{supplier_id}/disable")
@audit_log(module="system", module_name="系统管理", operation_type="UPDATE", action="system:supplier:disable", default_content="停用供应商")
def disable_system_supplier_route(
    supplier_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:disable")),
):
    """Disable one supplier."""
    return success_response(set_system_supplier_status(db, supplier_id, "DISABLED", current_user), get_request_id())


@router.post("/system/suppliers/{supplier_id}/product-prices")
@audit_log(module="system", module_name="系统管理", operation_type="UPDATE", action="system:supplier-product:manage", default_content="配置供应产品价格")
def save_system_supplier_prices_route(
    supplier_id: int,
    payload: SystemSupplierProductPriceSaveRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier-product:manage")),
):
    """Save supplier product prices."""
    return success_response(save_system_supplier_prices(db, supplier_id, payload.product_prices, current_user), get_request_id())


@router.get("/system/suppliers/{supplier_id}/payment-accounts")
def list_system_supplier_payment_accounts_route(
    supplier_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_any_permission("system:supplier:detail", "education:student-order:supplier-expense-apply")),
):
    """List supplier payment accounts."""
    return success_response(list_system_supplier_payment_accounts(db, supplier_id, current_user), get_request_id())


@router.post("/system/suppliers/{supplier_id}/payment-accounts")
@audit_log(module="system", module_name="系统管理", operation_type="CREATE", action="system:supplier:payment-account:manage", default_content="新增供应商收款账户")
def create_system_supplier_payment_account_route(
    supplier_id: int,
    payload: SystemSupplierPaymentAccountRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:payment-account:manage")),
):
    """Create one supplier payment account."""
    return success_response(create_system_supplier_payment_account(db, supplier_id, payload, current_user), get_request_id(), status_code=201)


@router.put("/system/suppliers/{supplier_id}/payment-accounts/{account_id}")
@audit_log(module="system", module_name="系统管理", operation_type="UPDATE", action="system:supplier:payment-account:manage", default_content="编辑供应商收款账户")
def update_system_supplier_payment_account_route(
    supplier_id: int,
    account_id: int,
    payload: SystemSupplierPaymentAccountRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:payment-account:manage")),
):
    """Update one supplier payment account."""
    return success_response(update_system_supplier_payment_account(db, supplier_id, account_id, payload, current_user), get_request_id())


@router.delete("/system/suppliers/{supplier_id}/payment-accounts/{account_id}")
@audit_log(module="system", module_name="系统管理", operation_type="DELETE", action="system:supplier:payment-account:manage", default_content="删除供应商收款账户")
def delete_system_supplier_payment_account_route(
    supplier_id: int,
    account_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:payment-account:manage")),
):
    """Delete one supplier payment account."""
    delete_system_supplier_payment_account(db, supplier_id, account_id, current_user)
    return success_response({"deleted": True}, get_request_id())


@router.post("/system/suppliers/{supplier_id}/payment-accounts/{account_id}/default")
@audit_log(module="system", module_name="系统管理", operation_type="UPDATE", action="system:supplier:payment-account:manage", default_content="设置默认供应商收款账户")
def set_system_supplier_payment_account_default_route(
    supplier_id: int,
    account_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("system:supplier:payment-account:manage")),
):
    """Set one supplier payment account as default."""
    return success_response(set_system_supplier_payment_account_default(db, supplier_id, account_id, current_user), get_request_id())
