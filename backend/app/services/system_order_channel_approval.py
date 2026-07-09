from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance
from app.models.auth import UnifiedUser
from app.models.business import SystemOrderChannel, SystemOrderChannelChangeRequest, SystemOrderChannelProductPrice
from app.services.approval_engine import (
    _create_action_log,
    _generate_instance_no,
    _get_start_node,
    _next_runtime_steps,
    _notify_pending_approval_tasks,
    _resolve_user_role_codes,
    validate_approval_dsl,
)
from app.services.crm_c import _normalize_text


CHANNEL_APPROVAL_BIZ_TYPE = "system_order_channel"
REQUEST_TYPE_LABELS = {"CREATE_CHANNEL": "新增渠道", "ADD_PRICES": "新增底价", "UPDATE_PRICES": "底价变更"}
CHANNEL_TYPE_LABELS = {
    "PRIVATE_ENTERPRISE": "私企",
    "STATE_OWNED_ENTERPRISE": "国企",
    "SOCIAL_ORGANIZATION": "社会组织",
    "INDIVIDUAL": "个人",
    "B_CONTRACT": "B端合同",
    "SPECIAL": "特殊渠道",
}
CHANNEL_STATUS_LABELS = {"ACTIVE": "启用", "DISABLED": "停用"}


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _to_decimal(value: object | None) -> Decimal:
    """Convert a numeric value into a two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def _money(value: object | None) -> float | None:
    """Convert one nullable money value into a float."""
    if value is None:
        return None
    return float(_to_decimal(value))


def _build_price_snapshot_items(price_payloads: list[dict] | None) -> list[dict]:
    """Build complete product price snapshot rows for approval display."""
    rows: list[dict] = []
    for index, payload in enumerate(price_payloads or [], start=1):
        product_price = _money(payload.get("productPrice"))
        base_price = _money(payload.get("basePrice"))
        rebate_amount = _money(payload.get("rebateAmount"))
        if rebate_amount is None and product_price is not None and base_price is not None:
            rebate_amount = max(0.0, product_price - base_price)
        rows.append(
            {
                "sort": index,
                "productId": payload.get("productId"),
                "productCode": payload.get("productCode"),
                "productName": payload.get("productNameSnapshot") or payload.get("productName"),
                "productPrice": product_price,
                "basePrice": base_price,
                "rebateAmount": rebate_amount,
            }
        )
    return rows


def submit_channel_approval(db: Session, request: SystemOrderChannelChangeRequest, applicant: UnifiedUser) -> ApprovalInstance:
    """Create an approval instance for one channel change request."""
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == CHANNEL_APPROVAL_BIZ_TYPE,
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("SYSTEM-ORDER-CHANNEL-APPROVAL-001", "未找到启用中的渠道审核定义", 400)
    version = db.query(ApprovalDefinitionVersion).filter(ApprovalDefinitionVersion.id == definition.current_version_id).first()
    if version is None:
        raise AppError("SYSTEM-ORDER-CHANNEL-APPROVAL-002", "渠道审核版本不存在", 400)
    validate_approval_dsl(version.dsl_json)
    channel_payload = request.channel_payload or {}
    price_items = _build_price_snapshot_items(request.product_prices_payload or [])
    price_count = len(price_items)
    request_type_label = REQUEST_TYPE_LABELS.get(request.request_type, request.request_type)
    channel_type = channel_payload.get("channelType")
    channel_status = channel_payload.get("status")
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type=CHANNEL_APPROVAL_BIZ_TYPE,
        biz_id=request.id,
        biz_code=request.request_no,
        title=f"渠道审核 - {request_type_label} - {channel_payload.get('channelName') or request.request_no}",
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source="MANUAL",
        snapshot_json={
            "requestNo": request.request_no,
            "requestType": request.request_type,
            "requestTypeLabel": request_type_label,
            "channelCode": channel_payload.get("channelCode"),
            "channelName": channel_payload.get("channelName"),
            "channelType": channel_type,
            "channelTypeLabel": CHANNEL_TYPE_LABELS.get(channel_type, channel_type),
            "channelStatus": channel_status,
            "channelStatusLabel": CHANNEL_STATUS_LABELS.get(channel_status, channel_status),
            "remark": channel_payload.get("remark") or request.remark,
            "priceCount": price_count,
            "productPrices": price_items,
        },
        variables_json={
            "requestNo": request.request_no,
            "requestType": request.request_type,
            "channelName": channel_payload.get("channelName"),
            "channelType": channel_payload.get("channelType"),
            "priceCount": price_count,
            "applicantDepartmentId": applicant.department_id,
            "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
        },
        latest_action="SUBMIT",
        latest_action_at=_now().isoformat(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now().isoformat(),
        created_by=applicant.id,
        updated_by=applicant.id,
    )
    db.add(instance)
    db.flush()
    start_node = _get_start_node(version.dsl_json)
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=start_node["key"],
        applicant=applicant,
        operator=applicant,
    )
    _create_action_log(db, instance.id, "SUBMIT", applicant.id, applicant.real_name, None, "RUNNING", request.remark)
    request.approval_instance_id = instance.id
    request.approval_status = "APPROVING" if not runtime["finished"] else "APPROVED"
    request.updated_by = applicant.id
    db.add(request)
    if runtime["finished"]:
        handle_channel_approval_finished(db, instance, "APPROVED", applicant)
    else:
        _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=applicant.id)
    return instance


def _get_channel_or_none(db: Session, channel_id: int | None) -> SystemOrderChannel | None:
    """Fetch one channel if an id is available."""
    if channel_id is None:
        return None
    return db.query(SystemOrderChannel).filter(SystemOrderChannel.id == channel_id, SystemOrderChannel.is_deleted.is_(False)).first()


def _apply_channel_price_payloads(db: Session, channel: SystemOrderChannel, price_payloads: list[dict], operator_id: int) -> None:
    """Add approved product price rows without changing existing rows."""
    existing_prices = (
        db.query(SystemOrderChannelProductPrice)
        .filter(SystemOrderChannelProductPrice.channel_id == channel.id, SystemOrderChannelProductPrice.is_deleted.is_(False))
        .all()
    )
    existing_map = {item.product_id: item for item in existing_prices}
    for price_payload in price_payloads or []:
        product_id = int(price_payload["productId"])
        if product_id in existing_map:
            continue
        db.add(
            SystemOrderChannelProductPrice(
                channel_id=channel.id,
                product_id=product_id,
                product_name_snapshot=price_payload.get("productNameSnapshot") or "-",
                base_price=_to_decimal(price_payload.get("basePrice")),
                source_type="MANUAL",
                source_id=None,
                status="ACTIVE",
                created_by=operator_id,
                updated_by=operator_id,
            )
        )


def handle_channel_approval_finished(db: Session, instance: ApprovalInstance, target_status: str, operator: UnifiedUser) -> None:
    """Apply channel business state after approval finishes."""
    request = (
        db.query(SystemOrderChannelChangeRequest)
        .filter(SystemOrderChannelChangeRequest.id == instance.biz_id, SystemOrderChannelChangeRequest.is_deleted.is_(False))
        .first()
    )
    if request is None:
        return
    channel = _get_channel_or_none(db, request.channel_id)
    if target_status == "REJECTED":
        request.approval_status = "APPROVAL_REJECTED"
        if channel is not None and request.request_type == "CREATE_CHANNEL":
            channel.approval_status = "APPROVAL_REJECTED"
            channel.status = "DISABLED"
            channel.updated_by = operator.id
            db.add(channel)
    elif target_status == "CANCELED":
        request.approval_status = "CANCELLED"
        if channel is not None and request.request_type == "CREATE_CHANNEL":
            channel.approval_status = "CANCELLED"
            channel.status = "DISABLED"
            channel.updated_by = operator.id
            db.add(channel)
    elif target_status == "APPROVED":
        request.approval_status = "APPROVED"
        request.applied_at = _now()
        if channel is not None:
            if request.request_type == "CREATE_CHANNEL":
                payload = request.channel_payload or {}
                channel.channel_name = payload.get("channelName") or channel.channel_name
                channel.channel_type = payload.get("channelType") or channel.channel_type
                channel.remark = _normalize_text(payload.get("remark"))
            _apply_channel_price_payloads(db, channel, request.product_prices_payload or [], operator.id)
            channel.approval_status = "APPROVED"
            channel.approval_instance_id = instance.id
            channel.status = "ACTIVE"
            channel.updated_by = operator.id
            db.add(channel)
    request.updated_by = operator.id
    db.add(request)
