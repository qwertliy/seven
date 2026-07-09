from decimal import Decimal

import pytest

from app.core.exceptions import AppError
from app.services.c_order_product_changes import _validate_product_change_deal_price


def test_product_change_deal_price_allows_any_non_negative_amount_for_lower_target_product() -> None:
    """Verify lower target product changes allow custom deal prices below target or above source."""
    assert _validate_product_change_deal_price(Decimal("5000"), Decimal("3000"), Decimal("2500")) == Decimal("2500.00")
    assert _validate_product_change_deal_price(Decimal("5000"), Decimal("3000"), Decimal("8000")) == Decimal("8000.00")


def test_product_change_deal_price_rejects_negative_amount() -> None:
    """Verify product-change deal price still rejects negative amounts."""
    with pytest.raises(AppError) as exc_info:
        _validate_product_change_deal_price(Decimal("5000"), Decimal("3000"), Decimal("-0.01"))

    assert "成交价格不能小于0" in str(exc_info.value)
