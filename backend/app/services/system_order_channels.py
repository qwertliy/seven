from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import (
    SystemOrderChannel,
    SystemOrderChannelProductPrice,
)
from app.models.product import CourseProduct
from app.services.crm_c import _generate_biz_no, _money, _normalize_text


def _to_decimal(value: object | None) -> Decimal:
    """Convert a numeric value into a two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def _serialize_product_price(item: SystemOrderChannelProductPrice) -> dict[str, Any]:
    """Serialize one channel product price row."""
    return {
        "id": item.id,
        "channelId": item.channel_id,
        "productId": item.product_id,
        "productNameSnapshot": item.product_name_snapshot,
        "basePrice": _money(item.base_price),
        "status": item.status,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _serialize_channel(item: SystemOrderChannel, product_prices: list[SystemOrderChannelProductPrice] | None = None) -> dict[str, Any]:
    """Serialize one order channel."""
    return {
        "id": item.id,
        "channelCode": item.channel_code,
        "channelName": item.channel_name,
        "channelType": item.channel_type,
        "isSystem": item.is_system,
        "status": item.status,
        "sort": item.sort,
        "remark": item.remark,
        "productPrices": [_serialize_product_price(price) for price in (product_prices or [])],
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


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
    price_map: dict[int, list[SystemOrderChannelProductPrice]] = {}
    for price in prices:
        price_map.setdefault(price.channel_id, []).append(price)
    return price_map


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
    query = db.query(SystemOrderChannel).filter(SystemOrderChannel.is_deleted.is_(False))
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(SystemOrderChannel.channel_name.ilike(like))
    if channel_type:
        query = query.filter(SystemOrderChannel.channel_type == channel_type)
    if status:
        query = query.filter(SystemOrderChannel.status == status)
    total = query.count()
    rows = query.order_by(SystemOrderChannel.sort.asc(), SystemOrderChannel.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    price_map = _channel_price_map(db, [row.id for row in rows])
    return [_serialize_channel(row, price_map.get(row.id, [])) for row in rows], total


def list_system_order_channel_options(db: Session, current_user: UnifiedUser) -> list[dict[str, Any]]:
    """List order channel options."""
    _ = current_user
    rows = (
        db.query(SystemOrderChannel)
        .filter(SystemOrderChannel.is_deleted.is_(False), SystemOrderChannel.status == "ACTIVE")
        .order_by(SystemOrderChannel.sort.asc(), SystemOrderChannel.id.asc())
        .all()
    )
    return [{"value": row.id, "label": row.channel_name, "channelType": row.channel_type, "isSystem": row.is_system} for row in rows]


def get_system_order_channel_detail(db: Session, channel_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Get one order channel detail."""
    _ = current_user
    channel = _get_channel_or_404(db, channel_id)
    prices = (
        db.query(SystemOrderChannelProductPrice)
        .filter(SystemOrderChannelProductPrice.channel_id == channel.id, SystemOrderChannelProductPrice.is_deleted.is_(False))
        .order_by(SystemOrderChannelProductPrice.id.asc())
        .all()
    )
    return _serialize_channel(channel, prices)


def create_system_order_channel(db: Session, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Create one order channel."""
    channel_code = payload.channel_code.strip().upper()
    existing = (
        db.query(SystemOrderChannel)
        .filter(SystemOrderChannel.channel_code == channel_code, SystemOrderChannel.is_deleted.is_(False))
        .first()
    )
    if existing is not None:
        raise AppError("SYSTEM-ORDER-CHANNEL-DUP-001", "渠道编码已存在", 409)
    item = SystemOrderChannel(
        channel_code=channel_code,
        channel_name=payload.channel_name.strip(),
        channel_type=payload.channel_type.strip().upper(),
        status=payload.status,
        sort=payload.sort,
        remark=_normalize_text(payload.remark),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(item)
    db.flush()
    if payload.product_prices:
        save_system_order_channel_prices(db, item.id, payload.product_prices, current_user)
    db.commit()
    db.refresh(item)
    set_audit_target("system_order_channel", item.id, item.channel_name)
    set_audit_content(f"新增成交渠道【{item.channel_name}】")
    set_audit_diff({"channelCode": item.channel_code, "channelType": item.channel_type, "status": item.status})
    return get_system_order_channel_detail(db, item.id, current_user)


def update_system_order_channel(db: Session, channel_id: int, payload, current_user: UnifiedUser) -> dict[str, Any]:
    """Update one order channel."""
    item = _get_channel_or_404(db, channel_id)
    before = {
        "channelName": item.channel_name,
        "channelType": item.channel_type,
        "status": item.status,
        "sort": item.sort,
        "remark": item.remark,
    }
    item.channel_name = payload.channel_name.strip()
    item.channel_type = payload.channel_type.strip().upper()
    item.status = payload.status
    item.sort = payload.sort
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    db.add(item)
    if payload.product_prices:
        save_system_order_channel_prices(db, item.id, payload.product_prices, current_user)
    db.commit()
    db.refresh(item)
    after = {
        "channelName": item.channel_name,
        "channelType": item.channel_type,
        "status": item.status,
        "sort": item.sort,
        "remark": item.remark,
    }
    set_audit_target("system_order_channel", item.id, item.channel_name)
    set_audit_content(f"修改成交渠道【{item.channel_name}】")
    set_audit_diff({"before": before, "after": after})
    return get_system_order_channel_detail(db, item.id, current_user)


def save_system_order_channel_prices(
    db: Session,
    channel_id: int,
    product_prices: list,
    current_user: UnifiedUser,
) -> list[dict[str, Any]]:
    """Save one channel's product prices."""
    channel = _get_channel_or_404(db, channel_id)
    existing_prices = (
        db.query(SystemOrderChannelProductPrice)
        .filter(SystemOrderChannelProductPrice.channel_id == channel.id, SystemOrderChannelProductPrice.is_deleted.is_(False))
        .all()
    )
    existing_map = {item.product_id: item for item in existing_prices}
    seen_product_ids: set[int] = set()
    result: list[SystemOrderChannelProductPrice] = []
    for price_payload in product_prices:
        product_id = int(price_payload.product_id)
        if product_id in seen_product_ids:
            raise AppError("SYSTEM-ORDER-CHANNEL-PRICE-DUP-001", "同一产品底价不能重复配置", 409)
        seen_product_ids.add(product_id)
        product = _get_product_or_404(db, product_id)
        existing = existing_map.get(product_id)
        if existing is None:
            existing = SystemOrderChannelProductPrice(
                channel_id=channel.id,
                product_id=product.id,
                product_name_snapshot=product.product_name,
                base_price=_to_decimal(price_payload.base_price),
                status="ACTIVE",
                created_by=current_user.id,
                updated_by=current_user.id,
            )
            db.add(existing)
        else:
            existing.product_name_snapshot = product.product_name
            existing.base_price = _to_decimal(price_payload.base_price)
            existing.status = "ACTIVE"
            existing.updated_by = current_user.id
            db.add(existing)
        result.append(existing)
    for existing in existing_prices:
        if existing.product_id not in seen_product_ids:
            existing.is_deleted = True
            existing.updated_by = current_user.id
            db.add(existing)
    db.flush()
    return [_serialize_product_price(item) for item in result]


def delete_system_order_channel(db: Session, channel_id: int, current_user: UnifiedUser) -> None:
    """Disable one order channel."""
    item = _get_channel_or_404(db, channel_id)
    if item.is_system:
        raise AppError("SYSTEM-ORDER-CHANNEL-DELETE-001", "系统内置渠道不能删除", 400)
    item.is_deleted = True
    item.status = "DISABLED"
    item.updated_by = current_user.id
    db.add(item)
    set_audit_target("system_order_channel", item.id, item.channel_name)
    set_audit_content(f"删除成交渠道【{item.channel_name}】")
    set_audit_diff({"channelCode": item.channel_code, "channelName": item.channel_name})
    db.commit()
