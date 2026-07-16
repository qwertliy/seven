from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import (
    COrder,
    Contract,
    ContractEntity,
    FinanceRebateApplication,
    FinanceRebateApplicationItem,
    SystemOrderChannel,
    SystemOrderChannelChangeRequest,
    SystemOrderChannelProductPrice,
)
from app.models.product import CourseProduct, CourseProductFeeComponent
from app.services.crm import _get_user_profile_map
from app.services.crm_c import _apply_c_order_scope, _generate_biz_no, _money, _normalize_text
from app.services.feishu_approval import sync_feishu_approval_instance_after_commit
from app.services.system_order_channel_approval import submit_channel_approval


CHANNEL_CODE_TYPE_PREFIX = {
    "PRIVATE_ENTERPRISE": "PE",
    "STATE_OWNED_ENTERPRISE": "SOE",
    "SOCIAL_ORGANIZATION": "SO",
    "INDIVIDUAL": "IND",
    "B_CONTRACT": "BC",
    "SPECIAL": "SP",
}
CHANNEL_TYPE_LABELS = {
    "PRIVATE_ENTERPRISE": "私企",
    "STATE_OWNED_ENTERPRISE": "国企",
    "SOCIAL_ORGANIZATION": "社会组织",
    "INDIVIDUAL": "个人",
    "ENTERPRISE": "企业",
    "B_CONTRACT": "B端合同",
}
CHANNEL_STATUS_LABELS = {"ACTIVE": "启用", "DISABLED": "停用"}
CHANNEL_APPROVAL_STATUS_LABELS = {
    "PENDING_APPROVAL": "待审批",
    "APPROVING": "审批中",
    "APPROVED": "审批通过",
    "APPROVAL_REJECTED": "审批驳回",
    "CANCELLED": "已取消",
}
REQUEST_TYPE_LABELS = {"CREATE_CHANNEL": "新增渠道", "ADD_PRICES": "新增底价", "UPDATE_PRICES": "底价变更"}
CONTRACT_STATUS_LABELS = {
    "DRAFT": "草稿",
    "PENDING_REVIEW": "待审批",
    "APPROVED": "已审批",
    "ACTIVE": "生效中",
    "COMPLETED": "已完成",
    "ARCHIVED": "已归档",
    "TERMINATED": "已终止",
    "VOID": "已作废",
}


def _to_decimal(value: object | None) -> Decimal:
    """Convert a numeric value into a two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def generate_channel_code(db: Session, channel_type: str, *, source_type: str = "MANUAL", source_id: int | None = None) -> str:
    """Generate one readable channel code with type and source semantics."""
    normalized_type = (channel_type or "INDIVIDUAL").strip().upper()
    type_prefix = CHANNEL_CODE_TYPE_PREFIX.get(normalized_type, "GEN")
    normalized_source = (source_type or "MANUAL").strip().upper()
    source_prefix_map = {
        "MANUAL": "M",
        "LEGACY_DITCH": "L",
        "B_CONTRACT": "B",
        "SYSTEM": "S",
    }
    source_prefix = source_prefix_map.get(normalized_source, "X")
    if source_id is not None:
        candidate = f"QD{type_prefix}{source_prefix}{int(source_id):06d}"
        exists = db.query(SystemOrderChannel.id).filter(SystemOrderChannel.channel_code == candidate).first()
        if exists is None:
            return candidate
    like_pattern = f"QD{type_prefix}{source_prefix}%"
    count = db.query(SystemOrderChannel.id).filter(SystemOrderChannel.channel_code.like(like_pattern)).count()
    while True:
        count += 1
        candidate = f"QD{type_prefix}{source_prefix}{count:06d}"
        exists = db.query(SystemOrderChannel.id).filter(SystemOrderChannel.channel_code == candidate).first()
        if exists is None:
            return candidate


def _serialize_product_price(
    item: SystemOrderChannelProductPrice,
    creator_name: str | None = None,
) -> dict[str, Any]:
    """Serialize one channel product price row."""
    product = getattr(item, "_product", None)
    training_fee_amount = getattr(item, "_training_fee_amount", None)
    if training_fee_amount is None and product is not None:
        training_fee_amount = product.sale_price
    rebate_amount = None
    if training_fee_amount is not None:
        rebate_amount = max(0.0, _money(training_fee_amount) - _money(item.base_price))
    return {
        "id": item.id,
        "channelId": item.channel_id,
        "productId": item.product_id,
        "productNameSnapshot": item.product_name_snapshot,
        "basePrice": _money(item.base_price),
        "originalPrice": _money(training_fee_amount) if training_fee_amount is not None else None,
        "trainingFeeOriginalPrice": _money(training_fee_amount) if training_fee_amount is not None else None,
        "rebateAmount": rebate_amount,
        "sourceType": item.source_type,
        "sourceId": item.source_id,
        "status": item.status,
        "createdBy": item.created_by,
        "creatorName": creator_name,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _is_channel_locked(item: SystemOrderChannel) -> bool:
    """Return whether one channel is locked by approval/source rules."""
    return item.approval_status == "APPROVED" or item.source_type == "B_CONTRACT" or item.channel_type == "B_CONTRACT"


def _serialize_change_request(
    item: SystemOrderChannelChangeRequest | None,
    applicant_name: str | None = None,
) -> dict[str, Any] | None:
    """Serialize one channel change request."""
    if item is None:
        return None
    return {
        "id": item.id,
        "requestNo": item.request_no,
        "requestType": item.request_type,
        "requestTypeLabel": REQUEST_TYPE_LABELS.get(item.request_type, item.request_type),
        "channelId": item.channel_id,
        "approvalStatus": item.approval_status,
        "approvalStatusLabel": CHANNEL_APPROVAL_STATUS_LABELS.get(item.approval_status, item.approval_status),
        "approvalInstanceId": item.approval_instance_id,
        "applicantId": item.applicant_id,
        "applicantName": applicant_name,
        "channelPayload": item.channel_payload or {},
        "productPrices": item.product_prices_payload or [],
        "appliedAt": item.applied_at.isoformat() if item.applied_at else None,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _latest_channel_request_map(db: Session, channel_ids: list[int]) -> dict[int, SystemOrderChannelChangeRequest]:
    """Return latest change request keyed by channel id."""
    if not channel_ids:
        return {}
    rows = (
        db.query(SystemOrderChannelChangeRequest)
        .filter(SystemOrderChannelChangeRequest.channel_id.in_(channel_ids), SystemOrderChannelChangeRequest.is_deleted.is_(False))
        .order_by(SystemOrderChannelChangeRequest.channel_id.asc(), SystemOrderChannelChangeRequest.created_at.desc(), SystemOrderChannelChangeRequest.id.desc())
        .all()
    )
    result: dict[int, SystemOrderChannelChangeRequest] = {}
    for row in rows:
        if row.channel_id and row.channel_id not in result:
            result[row.channel_id] = row
    return result


def _serialize_channel(
    item: SystemOrderChannel,
    product_prices: list[SystemOrderChannelProductPrice] | None = None,
    latest_request: SystemOrderChannelChangeRequest | None = None,
    creator_name: str | None = None,
    price_creator_map: dict[int, str | None] | None = None,
    request_applicant_map: dict[int, str | None] | None = None,
) -> dict[str, Any]:
    """Serialize one order channel."""
    latest_applicant_name = request_applicant_map.get(latest_request.applicant_id) if latest_request and latest_request.applicant_id and request_applicant_map else None
    return {
        "id": item.id,
        "entityId": item.entity_id,
        "channelCode": item.channel_code,
        "channelName": item.channel_name,
        "channelType": item.channel_type,
        "channelTypeLabel": CHANNEL_TYPE_LABELS.get(item.channel_type, item.channel_type),
        "sourceType": item.source_type,
        "sourceId": item.source_id,
        "legacyId": item.legacy_id,
        "isSystem": item.is_system,
        "approvalStatus": item.approval_status,
        "approvalStatusLabel": CHANNEL_APPROVAL_STATUS_LABELS.get(item.approval_status, item.approval_status),
        "approvalInstanceId": item.approval_instance_id,
        "locked": _is_channel_locked(item),
        "status": item.status,
        "statusLabel": CHANNEL_STATUS_LABELS.get(item.status, item.status),
        "remark": item.remark,
        "createdBy": item.created_by,
        "creatorName": creator_name,
        "entity": _serialize_channel_entity(getattr(item, "_entity", None)),
        "latestRequest": _serialize_change_request(latest_request, latest_applicant_name),
        "productPrices": [
            _serialize_product_price(price, price_creator_map.get(price.created_by) if price.created_by and price_creator_map else None)
            for price in (product_prices or [])
        ],
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _serialize_channel_entity(item: ContractEntity | None) -> dict[str, Any] | None:
    """Serialize one channel signing entity."""
    if item is None:
        return None
    return {
        "id": item.id,
        "entityCode": item.entity_code,
        "entityType": item.entity_type,
        "entityName": item.entity_name,
        "enterpriseId": item.enterprise_id,
        "personName": item.person_name,
        "personPhone": item.person_phone,
        "organizationName": item.organization_name,
        "contactName": item.contact_name,
        "contactPhone": item.contact_phone,
        "status": item.status,
    }


def _serialize_channel_contract(item: Contract, owner_name: str | None = None) -> dict[str, Any]:
    """Serialize one contract related to an order channel."""
    return {
        "id": item.id,
        "contractNo": item.contract_no,
        "contractName": item.contract_name,
        "contractType": item.contract_type,
        "subjectType": item.contract_subject_type,
        "entityId": item.entity_id,
        "entityName": item.entity_name_snapshot,
        "enterpriseId": item.enterprise_id,
        "amount": _money(item.amount),
        "paidAmount": _money(item.paid_amount),
        "currency": item.currency,
        "status": item.status,
        "statusLabel": CONTRACT_STATUS_LABELS.get(item.status, item.status),
        "signDate": item.sign_date,
        "startDate": item.start_date,
        "endDate": item.end_date,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _channel_related_contracts(db: Session, channel: SystemOrderChannel) -> list[dict[str, Any]]:
    """Return contracts related to one order channel's signing entity."""
    query = db.query(Contract).filter(Contract.is_deleted.is_(False))
    if channel.entity_id:
        query = query.filter(Contract.entity_id == channel.entity_id)
    elif channel.source_type == "B_CONTRACT" and channel.source_id:
        query = query.filter(Contract.id == channel.source_id)
    else:
        return []
    rows = query.order_by(Contract.created_at.desc(), Contract.id.desc()).all()
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [_serialize_channel_contract(row, owner_map.get(row.owner_id or -1, {}).get("name")) for row in rows]


def _channel_price_map(db: Session, channel_ids: list[int]) -> dict[int, list[SystemOrderChannelProductPrice]]:
    """Build channel price rows grouped by channel id."""
    if not channel_ids:
        return {}
    prices = (
        db.query(SystemOrderChannelProductPrice)
        .filter(
            SystemOrderChannelProductPrice.channel_id.in_(channel_ids),
            SystemOrderChannelProductPrice.is_deleted.is_(False),
        )
        .order_by(SystemOrderChannelProductPrice.id.asc())
        .all()
    )
    product_map = _product_map_for_prices(db, prices)
    for price in prices:
        setattr(price, "_product", product_map.get(price.product_id))
    price_map: dict[int, list[SystemOrderChannelProductPrice]] = {}
    for price in prices:
        price_map.setdefault(price.channel_id, []).append(price)
    return price_map


def _product_map_for_prices(db: Session, prices: list[SystemOrderChannelProductPrice]) -> dict[int, CourseProduct]:
    """Return products keyed by id for channel price rows."""
    product_ids = {price.product_id for price in prices if price.product_id}
    if not product_ids:
        return {}
    return {
        product.id: product
        for product in db.query(CourseProduct)
        .filter(CourseProduct.id.in_(product_ids), CourseProduct.is_deleted.is_(False))
        .all()
    }


def _training_fee_amount_map_for_prices(db: Session, prices: list[SystemOrderChannelProductPrice]) -> dict[int, Decimal]:
    """Return active training fee totals keyed by product id."""
    product_ids = {price.product_id for price in prices if price.product_id}
    if not product_ids:
        return {}
    rows = (
        db.query(CourseProductFeeComponent.product_id, func.coalesce(func.sum(CourseProductFeeComponent.amount), 0))
        .filter(
            CourseProductFeeComponent.product_id.in_(product_ids),
            CourseProductFeeComponent.component_type == "COURSE_FEE",
            CourseProductFeeComponent.status == "ACTIVE",
            CourseProductFeeComponent.is_deleted.is_(False),
        )
        .group_by(CourseProductFeeComponent.product_id)
        .all()
    )
    return {int(product_id): _to_decimal(amount) for product_id, amount in rows if product_id is not None}


def _attach_products_to_prices(db: Session, prices: list[SystemOrderChannelProductPrice]) -> list[SystemOrderChannelProductPrice]:
    """Attach product objects to price rows for serialization."""
    product_map = _product_map_for_prices(db, prices)
    training_fee_map = _training_fee_amount_map_for_prices(db, prices)
    for price in prices:
        setattr(price, "_product", product_map.get(price.product_id))
        setattr(price, "_training_fee_amount", training_fee_map.get(price.product_id))
    return prices


def _get_channel_or_404(db: Session, channel_id: int) -> SystemOrderChannel:
    """Fetch one system order channel or raise 404."""
    channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == channel_id, SystemOrderChannel.is_deleted.is_(False)).first()
    if channel is None:
        raise AppError("SYSTEM-ORDER-CHANNEL-404", "成交渠道不存在", 404)
    return channel


def _get_product_or_404(db: Session, product_id: int) -> CourseProduct:
    """Fetch one product or raise 404."""
    product = db.query(CourseProduct).filter(CourseProduct.id == product_id, CourseProduct.is_deleted.is_(False)).first()
    if product is None:
        raise AppError("SYSTEM-ORDER-CHANNEL-PRODUCT-404", "产品不存在", 404)
    return product


def _normalize_price_payloads(db: Session, product_prices: list) -> list[dict[str, Any]]:
    """Validate and normalize submitted product prices."""
    seen_product_ids: set[int] = set()
    normalized: list[dict[str, Any]] = []
    for price_payload in product_prices or []:
        product_id = int(price_payload.product_id if hasattr(price_payload, "product_id") else price_payload.get("product_id"))
        base_price = price_payload.base_price if hasattr(price_payload, "base_price") else price_payload.get("base_price")
        if product_id in seen_product_ids:
            raise AppError("SYSTEM-ORDER-CHANNEL-PRICE-DUP-001", "同一产品底价不能重复配置", 409)
        seen_product_ids.add(product_id)
        product = _get_product_or_404(db, product_id)
        product_price = _money(product.sale_price) if product.sale_price is not None else None
        base_price_amount = _money(_to_decimal(base_price))
        normalized.append(
            {
                "productId": product.id,
                "productCode": product.product_code,
                "productNameSnapshot": product.product_name,
                "productPrice": product_price,
                "basePrice": base_price_amount,
                "rebateAmount": max(0.0, product_price - base_price_amount) if product_price is not None else None,
            }
        )
    return normalized


def _channel_payload_from_request(payload, *, channel_code: str | None = None) -> dict[str, Any]:
    """Build channel payload JSON from an API request."""
    return {
        "channelCode": channel_code,
        "channelName": payload.channel_name.strip(),
        "channelType": payload.channel_type.strip().upper(),
        "status": getattr(payload, "status", "ACTIVE"),
        "remark": _normalize_text(getattr(payload, "remark", None)),
    }


def _active_approval_request_exists(db: Session, channel_id: int, request_type: str | None = None) -> bool:
    """Return whether one channel has a running change request."""
    query = db.query(SystemOrderChannelChangeRequest.id).filter(
        SystemOrderChannelChangeRequest.channel_id == channel_id,
        SystemOrderChannelChangeRequest.approval_status == "APPROVING",
        SystemOrderChannelChangeRequest.is_deleted.is_(False),
    )
    if request_type:
        query = query.filter(SystemOrderChannelChangeRequest.request_type == request_type)
    return query.first() is not None


def _existing_product_ids(db: Session, channel_id: int) -> set[int]:
    """Return active product ids that already have channel prices."""
    return {
        int(product_id)
        for (product_id,) in db.query(SystemOrderChannelProductPrice.product_id)
        .filter(SystemOrderChannelProductPrice.channel_id == channel_id, SystemOrderChannelProductPrice.is_deleted.is_(False))
        .all()
    }


def _pending_price_product_ids(db: Session, channel_id: int) -> set[int]:
    """Return product ids currently waiting for price approval."""
    requests = (
        db.query(SystemOrderChannelChangeRequest.product_prices_payload)
        .filter(
            SystemOrderChannelChangeRequest.channel_id == channel_id,
            SystemOrderChannelChangeRequest.request_type.in_(["ADD_PRICES", "UPDATE_PRICES"]),
            SystemOrderChannelChangeRequest.approval_status == "APPROVING",
            SystemOrderChannelChangeRequest.is_deleted.is_(False),
        )
        .all()
    )
    product_ids: set[int] = set()
    for (payloads,) in requests:
        for payload in payloads or []:
            if payload.get("productId") is not None:
                product_ids.add(int(payload["productId"]))
    return product_ids


def _validate_new_price_payloads(db: Session, channel_id: int, price_payloads: list[dict[str, Any]]) -> None:
    """Ensure submitted product prices only add new products."""
    if not price_payloads:
        raise AppError("SYSTEM-ORDER-CHANNEL-PRICE-EMPTY-001", "请至少添加一个产品底价", 400)
    existing_product_ids = _existing_product_ids(db, channel_id)
    duplicated_existing = [item for item in price_payloads if int(item["productId"]) in existing_product_ids]
    if duplicated_existing:
        product_names = "、".join(item.get("productNameSnapshot") or str(item["productId"]) for item in duplicated_existing)
        raise AppError("SYSTEM-ORDER-CHANNEL-PRICE-EXISTS-001", f"产品【{product_names}】已有底价，不允许修改", 409)
    pending_product_ids = _pending_price_product_ids(db, channel_id)
    duplicated_pending = [item for item in price_payloads if int(item["productId"]) in pending_product_ids]
    if duplicated_pending:
        product_names = "、".join(item.get("productNameSnapshot") or str(item["productId"]) for item in duplicated_pending)
        raise AppError("SYSTEM-ORDER-CHANNEL-PRICE-PENDING-001", f"产品【{product_names}】已有底价审核中", 409)


def list_system_order_channels(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    channel_type: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List order channels for system management."""
    _ = current_user
    query = db.query(SystemOrderChannel).filter(
        SystemOrderChannel.is_deleted.is_(False),
        SystemOrderChannel.channel_type != "SPECIAL",
        SystemOrderChannel.channel_code != "SPECIAL",
    )
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(SystemOrderChannel.channel_name.ilike(like), SystemOrderChannel.channel_code.ilike(like)))
    if channel_type:
        query = query.filter(SystemOrderChannel.channel_type == channel_type)
    if status:
        query = query.filter(SystemOrderChannel.status == status)
    total = query.count()
    rows = query.order_by(SystemOrderChannel.created_at.desc(), SystemOrderChannel.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    channel_ids = [row.id for row in rows]
    entity_map = {
        row.id: row
        for row in db.query(ContractEntity)
        .filter(ContractEntity.id.in_([item.entity_id for item in rows if item.entity_id] or [-1]), ContractEntity.is_deleted.is_(False))
        .all()
    }
    for row in rows:
        setattr(row, "_entity", entity_map.get(row.entity_id))
    price_map = _channel_price_map(db, channel_ids)
    request_map = _latest_channel_request_map(db, channel_ids)
    all_prices = [price for prices in price_map.values() for price in prices]
    user_map = _get_user_profile_map(
        db,
        {row.created_by for row in rows if row.created_by}
        | {price.created_by for price in all_prices if price.created_by}
        | {request.applicant_id for request in request_map.values() if request.applicant_id},
    )
    return [
        _serialize_channel(
            row,
            price_map.get(row.id, []),
            request_map.get(row.id),
            user_map.get(row.created_by, {}).get("name"),
            {user_id: user.get("name") for user_id, user in user_map.items()},
            {user_id: user.get("name") for user_id, user in user_map.items()},
        )
        for row in rows
    ], total


def list_system_order_channel_options(db: Session, current_user: UnifiedUser) -> list[dict[str, Any]]:
    """List order channel options."""
    _ = current_user
    rows = (
        db.query(SystemOrderChannel)
        .filter(SystemOrderChannel.is_deleted.is_(False), SystemOrderChannel.status == "ACTIVE", SystemOrderChannel.approval_status == "APPROVED")
        .order_by(SystemOrderChannel.id.asc())
        .all()
    )
    price_map = _channel_price_map(db, [row.id for row in rows])
    return [
        {
            "value": row.id,
            "label": row.channel_name,
            "channelCode": row.channel_code,
            "channelType": row.channel_type,
            "isSystem": row.is_system,
            "productPrices": [_serialize_product_price(price) for price in price_map.get(row.id, [])],
        }
        for row in rows
    ]


def get_system_order_channel_detail(db: Session, channel_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Get one order channel detail."""
    _ = current_user
    channel = _get_channel_or_404(db, channel_id)
    if channel.entity_id:
        entity = db.query(ContractEntity).filter(ContractEntity.id == channel.entity_id, ContractEntity.is_deleted.is_(False)).first()
        setattr(channel, "_entity", entity)
    prices = (
        db.query(SystemOrderChannelProductPrice)
        .filter(SystemOrderChannelProductPrice.channel_id == channel.id, SystemOrderChannelProductPrice.is_deleted.is_(False))
        .order_by(SystemOrderChannelProductPrice.id.asc())
        .all()
    )
    _attach_products_to_prices(db, prices)
    latest_request = _latest_channel_request_map(db, [channel.id]).get(channel.id)
    user_map = _get_user_profile_map(
        db,
        {value for value in [channel.created_by, latest_request.applicant_id if latest_request else None] if value}
        | {price.created_by for price in prices if price.created_by},
    )
    name_map = {user_id: user.get("name") for user_id, user in user_map.items()}
    result = _serialize_channel(
        channel,
        prices,
        latest_request,
        user_map.get(channel.created_by, {}).get("name"),
        name_map,
        name_map,
    )
    result["relatedContracts"] = _channel_related_contracts(db, channel)
    return result


def _rebate_summary_map(db: Session, order_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Return rebate payment summaries keyed by order id."""
    if not order_ids:
        return {}
    rows = (
        db.query(FinanceRebateApplicationItem, FinanceRebateApplication)
        .join(FinanceRebateApplication, FinanceRebateApplication.id == FinanceRebateApplicationItem.application_id)
        .filter(
            FinanceRebateApplicationItem.order_id.in_(order_ids),
            FinanceRebateApplicationItem.is_deleted.is_(False),
            FinanceRebateApplication.is_deleted.is_(False),
        )
        .order_by(FinanceRebateApplicationItem.order_id.asc(), FinanceRebateApplication.created_at.desc(), FinanceRebateApplication.id.desc())
        .all()
    )
    summary: dict[int, dict[str, Any]] = {}
    for item, application in rows:
        current = summary.setdefault(
            item.order_id,
            {
                "rebateApplicationId": application.id,
                "rebateApplicationNo": application.application_no,
                "rebateApprovalStatus": application.approval_status,
                "rebatePaymentStatus": application.payment_status,
                "rebatePaid": False,
                "rebateAmount": _money(item.rebate_amount),
            },
        )
        if application.payment_status == "PAID":
            current.update(
                {
                    "rebateApplicationId": application.id,
                    "rebateApplicationNo": application.application_no,
                    "rebateApprovalStatus": application.approval_status,
                    "rebatePaymentStatus": application.payment_status,
                    "rebatePaid": True,
                    "rebateAmount": _money(item.rebate_amount),
                }
            )
    return summary


def _serialize_channel_order(order: COrder, owner_name: str | None, rebate_summary: dict[str, Any] | None) -> dict[str, Any]:
    """Serialize one order under a channel for system management."""
    return {
        "id": order.id,
        "orderNo": order.order_no,
        "studentId": order.student_id,
        "customerName": order.customer_name,
        "phone": order.phone,
        "productId": order.product_id,
        "productName": order.product_name,
        "amount": _money(order.amount),
        "paidAmount": _money(order.paid_amount),
        "paymentStatus": order.payment_status,
        "status": order.status,
        "refundStatus": order.refund_status,
        "orderEffectStatus": order.order_effect_status,
        "channelId": order.channel_id,
        "ownerId": order.owner_id,
        "ownerName": owner_name,
        "rebatePaid": bool(rebate_summary and rebate_summary.get("rebatePaid")),
        "rebateApplicationId": rebate_summary.get("rebateApplicationId") if rebate_summary else None,
        "rebateApplicationNo": rebate_summary.get("rebateApplicationNo") if rebate_summary else None,
        "rebateApprovalStatus": rebate_summary.get("rebateApprovalStatus") if rebate_summary else None,
        "rebatePaymentStatus": rebate_summary.get("rebatePaymentStatus") if rebate_summary else None,
        "rebateAmount": rebate_summary.get("rebateAmount") if rebate_summary else None,
        "createdAt": order.created_at.isoformat() if order.created_at else None,
        "paidAt": order.paid_at,
    }


def list_system_order_channel_orders(
    db: Session,
    channel_id: int,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List orders brought in by one order channel."""
    channel = _get_channel_or_404(db, channel_id)
    query = db.query(COrder).filter(COrder.channel_id == channel.id, COrder.is_deleted.is_(False))
    query = _apply_c_order_scope(query, current_user, db)
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                COrder.order_no.ilike(like),
                COrder.customer_name.ilike(like),
                COrder.phone.ilike(like),
                COrder.product_name.ilike(like),
            )
        )
    total = query.count()
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    rebate_map = _rebate_summary_map(db, [row.id for row in rows])
    return [
        _serialize_channel_order(row, owner_map.get(row.owner_id or -1, {}).get("name"), rebate_map.get(row.id))
        for row in rows
    ], total


def create_system_order_channel(db: Session, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create one manual order channel and submit approval."""
    raise AppError("SYSTEM-ORDER-CHANNEL-CONTRACT-ONLY", "渠道由渠道合同审批通过后自动生成，不允许手工维护", 400)
    channel_code = generate_channel_code(db, payload.channel_type, source_type="MANUAL")
    channel_payload = _channel_payload_from_request(payload, channel_code=channel_code)
    price_payloads = _normalize_price_payloads(db, payload.product_prices)
    item = SystemOrderChannel(
        channel_code=channel_code,
        channel_name=channel_payload["channelName"],
        channel_type=channel_payload["channelType"],
        source_type="MANUAL",
        source_id=None,
        is_system=False,
        approval_status="PENDING_APPROVAL",
        status="DISABLED",
        remark=channel_payload["remark"],
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(item)
    db.flush()
    request = SystemOrderChannelChangeRequest(
        request_no=_generate_biz_no(db, SystemOrderChannelChangeRequest, "request_no", "CR"),
        request_type="CREATE_CHANNEL",
        channel_id=item.id,
        channel_payload=channel_payload,
        product_prices_payload=price_payloads,
        approval_status="PENDING_APPROVAL",
        applicant_id=current_user.id,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=channel_payload["remark"],
    )
    db.add(request)
    db.flush()
    instance = submit_channel_approval(db, request, current_user)
    item.approval_status = request.approval_status
    item.approval_instance_id = instance.id
    db.add(item)
    db.commit()
    sync_feishu_approval_instance_after_commit(
        db,
        instance_id=instance.id,
        source="system_order_channel",
    )
    db.refresh(item)
    set_audit_target("system_order_channel", item.id, item.channel_name)
    set_audit_content(f"提交渠道审核【{item.channel_name}】")
    set_audit_diff({"channelCode": item.channel_code, "channelType": item.channel_type, "approvalInstanceId": instance.id})
    return get_system_order_channel_detail(db, item.id, current_user)


def update_system_order_channel(db: Session, channel_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Update one unapproved manual order channel."""
    raise AppError("SYSTEM-ORDER-CHANNEL-CONTRACT-ONLY", "渠道由渠道合同审批通过后自动生成，不允许手工维护", 400)
    item = _get_channel_or_404(db, channel_id)
    if item.source_type == "B_CONTRACT" or item.channel_type == "B_CONTRACT":
        raise AppError("SYSTEM-ORDER-CHANNEL-LOCKED-001", "B端合同渠道不允许修改", 400)
    if item.approval_status == "APPROVED":
        raise AppError("SYSTEM-ORDER-CHANNEL-LOCKED-002", "渠道审核通过后不允许直接修改", 400)
    if item.approval_status == "APPROVING":
        raise AppError("SYSTEM-ORDER-CHANNEL-LOCKED-003", "渠道正在审核中，不能修改", 400)
    before = {
        "channelName": item.channel_name,
        "channelType": item.channel_type,
        "status": item.status,
        "remark": item.remark,
    }
    item.channel_name = payload.channel_name.strip()
    item.channel_type = payload.channel_type.strip().upper()
    item.status = "DISABLED"
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    after = {
        "channelName": item.channel_name,
        "channelType": item.channel_type,
        "status": item.status,
        "remark": item.remark,
    }
    set_audit_target("system_order_channel", item.id, item.channel_name)
    set_audit_content(f"修改待审渠道【{item.channel_name}】")
    set_audit_diff({"before": before, "after": after})
    return get_system_order_channel_detail(db, item.id, current_user)


def save_system_order_channel_prices(
    db: Session,
    channel_id: int,
    product_prices: list,
    current_user: UnifiedUser,
) -> dict[str, Any]:
    """Submit new product prices for one channel approval."""
    raise AppError("SYSTEM-ORDER-CHANNEL-CONTRACT-ONLY", "渠道底价由渠道合同审批通过后自动同步，不允许手工维护", 400)
    channel = _get_channel_or_404(db, channel_id)
    if channel.source_type == "B_CONTRACT" or channel.channel_type == "B_CONTRACT":
        raise AppError("SYSTEM-ORDER-CHANNEL-PRICE-LOCKED-001", "B端合同渠道底价不允许在渠道管理中修改", 400)
    if channel.approval_status != "APPROVED":
        raise AppError("SYSTEM-ORDER-CHANNEL-PRICE-APPROVAL-001", "渠道审核通过后才能提交底价审核", 400)
    if _active_approval_request_exists(db, channel.id, "ADD_PRICES") or _active_approval_request_exists(db, channel.id, "UPDATE_PRICES"):
        raise AppError("SYSTEM-ORDER-CHANNEL-PRICE-APPROVAL-002", "该渠道已有底价审核进行中", 409)
    price_payloads = _normalize_price_payloads(db, product_prices)
    _validate_new_price_payloads(db, channel.id, price_payloads)
    request = SystemOrderChannelChangeRequest(
        request_no=_generate_biz_no(db, SystemOrderChannelChangeRequest, "request_no", "CR"),
        request_type="ADD_PRICES",
        channel_id=channel.id,
        channel_payload={
            "channelCode": channel.channel_code,
            "channelName": channel.channel_name,
            "channelType": channel.channel_type,
            "status": channel.status,
            "remark": channel.remark,
        },
        product_prices_payload=price_payloads,
        approval_status="PENDING_APPROVAL",
        applicant_id=current_user.id,
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(request)
    db.flush()
    instance = submit_channel_approval(db, request, current_user)
    db.commit()
    sync_feishu_approval_instance_after_commit(
        db,
        instance_id=instance.id,
        source="system_order_channel",
    )
    set_audit_target("system_order_channel", channel.id, channel.channel_name)
    set_audit_content(f"提交渠道底价审核【{channel.channel_name}】")
    set_audit_diff({"requestNo": request.request_no, "approvalInstanceId": instance.id, "priceCount": len(price_payloads)})
    return get_system_order_channel_detail(db, channel.id, current_user)


def list_system_order_channel_requests(db: Session, channel_id: int, current_user: UnifiedUser) -> list[dict[str, Any]]:
    """List approval records for one order channel."""
    _ = current_user
    channel = _get_channel_or_404(db, channel_id)
    rows = (
        db.query(SystemOrderChannelChangeRequest)
        .filter(SystemOrderChannelChangeRequest.channel_id == channel.id, SystemOrderChannelChangeRequest.is_deleted.is_(False))
        .order_by(SystemOrderChannelChangeRequest.created_at.desc(), SystemOrderChannelChangeRequest.id.desc())
        .all()
    )
    applicant_map = _get_user_profile_map(db, {row.applicant_id for row in rows if row.applicant_id})
    return [
        _serialize_change_request(row, applicant_map.get(row.applicant_id, {}).get("name"))
        for row in rows
    ]


def resubmit_system_order_channel_price_request(
    db: Session,
    channel_id: int,
    request_id: int,
    product_prices: list,
    current_user: UnifiedUser,
) -> dict[str, Any]:
    """Resubmit a rejected channel price approval request."""
    raise AppError("SYSTEM-ORDER-CHANNEL-CONTRACT-ONLY", "渠道底价由渠道合同审批通过后自动同步，不允许手工维护", 400)
    channel = _get_channel_or_404(db, channel_id)
    source_request = (
        db.query(SystemOrderChannelChangeRequest)
        .filter(
            SystemOrderChannelChangeRequest.id == request_id,
            SystemOrderChannelChangeRequest.channel_id == channel.id,
            SystemOrderChannelChangeRequest.is_deleted.is_(False),
        )
        .first()
    )
    if source_request is None:
        raise AppError("SYSTEM-ORDER-CHANNEL-REQUEST-404", "渠道审核记录不存在", 404)
    if source_request.request_type not in ("ADD_PRICES", "UPDATE_PRICES"):
        raise AppError("SYSTEM-ORDER-CHANNEL-REQUEST-TYPE-001", "只有底价审核记录可以重新提交", 400)
    if source_request.approval_status != "APPROVAL_REJECTED":
        raise AppError("SYSTEM-ORDER-CHANNEL-REQUEST-STATUS-001", "只有审核失败的底价记录可以重新提交", 400)
    if _active_approval_request_exists(db, channel.id, "ADD_PRICES") or _active_approval_request_exists(db, channel.id, "UPDATE_PRICES"):
        raise AppError("SYSTEM-ORDER-CHANNEL-PRICE-APPROVAL-002", "该渠道已有底价审核进行中", 409)
    price_payloads = _normalize_price_payloads(db, product_prices)
    _validate_new_price_payloads(db, channel.id, price_payloads)
    request = SystemOrderChannelChangeRequest(
        request_no=_generate_biz_no(db, SystemOrderChannelChangeRequest, "request_no", "CR"),
        request_type="ADD_PRICES",
        channel_id=channel.id,
        channel_payload={
            "channelCode": channel.channel_code,
            "channelName": channel.channel_name,
            "channelType": channel.channel_type,
            "status": channel.status,
            "remark": channel.remark,
            "sourceRequestNo": source_request.request_no,
        },
        product_prices_payload=price_payloads,
        approval_status="PENDING_APPROVAL",
        applicant_id=current_user.id,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=f"由驳回记录 {source_request.request_no} 重新提交",
    )
    db.add(request)
    db.flush()
    instance = submit_channel_approval(db, request, current_user)
    db.commit()
    sync_feishu_approval_instance_after_commit(
        db,
        instance_id=instance.id,
        source="system_order_channel",
    )
    set_audit_target("system_order_channel", channel.id, channel.channel_name)
    set_audit_content(f"重新提交渠道底价审核【{channel.channel_name}】")
    set_audit_diff({"sourceRequestNo": source_request.request_no, "requestNo": request.request_no, "approvalInstanceId": instance.id, "priceCount": len(price_payloads)})
    return get_system_order_channel_detail(db, channel.id, current_user)


def delete_system_order_channel(db: Session, channel_id: int, current_user: UnifiedUser) -> None:
    """Disable one order channel."""
    raise AppError("SYSTEM-ORDER-CHANNEL-CONTRACT-ONLY", "渠道由渠道合同审批通过后自动生成，不允许手工删除", 400)
    item = _get_channel_or_404(db, channel_id)
    if item.is_system:
        raise AppError("SYSTEM-ORDER-CHANNEL-DELETE-001", "系统内置渠道不能删除", 400)
    if item.source_type == "B_CONTRACT" or item.channel_type == "B_CONTRACT":
        raise AppError("SYSTEM-ORDER-CHANNEL-DELETE-002", "B端合同渠道不能删除", 400)
    if item.approval_status == "APPROVED":
        raise AppError("SYSTEM-ORDER-CHANNEL-DELETE-003", "审核通过的渠道不能删除", 400)
    item.is_deleted = True
    item.status = "DISABLED"
    item.updated_by = current_user.id
    db.add(item)
    set_audit_target("system_order_channel", item.id, item.channel_name)
    set_audit_content(f"删除成交渠道【{item.channel_name}】")
    set_audit_diff({"channelCode": item.channel_code, "channelName": item.channel_name})
    db.commit()
