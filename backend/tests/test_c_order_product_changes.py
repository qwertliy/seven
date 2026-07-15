from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.exceptions import AppError
from app.services.c_order_product_changes import _assert_product_change_target_product_allowed, _validate_product_change_deal_price


def test_product_change_deal_price_allows_any_non_negative_amount_for_lower_target_product() -> None:
    """Verify lower target product changes allow custom deal prices below target or above source."""
    assert _validate_product_change_deal_price(Decimal("5000"), Decimal("3000"), Decimal("2500")) == Decimal("2500.00")
    assert _validate_product_change_deal_price(Decimal("5000"), Decimal("3000"), Decimal("8000")) == Decimal("8000.00")


def test_product_change_deal_price_rejects_negative_amount() -> None:
    """Verify product-change deal price still rejects negative amounts."""
    with pytest.raises(AppError) as exc_info:
        _validate_product_change_deal_price(Decimal("5000"), Decimal("3000"), Decimal("-0.01"))

    assert "成交价格不能小于0" in str(exc_info.value)


def test_product_change_allows_target_product_already_held_by_same_student() -> None:
    """Verify a different product remains selectable even when another active order already has it."""
    order = SimpleNamespace(id=1, product_id=1, student_id=10, phone="13800000000")

    _assert_product_change_target_product_allowed(object(), order, 2)


def test_product_change_rejects_current_source_product() -> None:
    """Verify product change still rejects selecting the source order product itself."""
    order = SimpleNamespace(id=1, product_id=1)

    with pytest.raises(AppError) as exc_info:
        _assert_product_change_target_product_allowed(object(), order, 1)

    assert "目标产品不能与当前产品相同" in str(exc_info.value)
