from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.core.exceptions import AppError
from app.services.finance import _validate_invoice_tax_fields


def _invoice_payload(tax_no: str | None):
    """Build one minimal enterprise invoice validation payload."""
    return SimpleNamespace(
        invoice_title="测试企业",
        title_type="ENTERPRISE",
        tax_no=tax_no,
        person_id_no=None,
        invoice_type="NORMAL",
        buyer_email="",
        buyer_mobile="13800138000",
    )


def _personal_invoice_payload():
    """Build one minimal personal invoice validation payload."""
    return SimpleNamespace(
        invoice_title="测试个人",
        title_type="PERSONAL",
        tax_no=None,
        person_id_no=None,
        invoice_type="NORMAL",
        buyer_email="",
        buyer_mobile="13800138000",
    )


def test_personal_invoice_allows_empty_person_id_no() -> None:
    """Allow personal invoice submission without an id card number."""
    _validate_invoice_tax_fields(_personal_invoice_payload())


@pytest.mark.parametrize(
    "tax_no",
    [
        "123456789012345",
        "91350100M000100Y43",
        "91350100m000100y43",
        "91350100M000100Y4300",
    ],
)
def test_enterprise_invoice_accepts_valid_tax_no_lengths(tax_no: str) -> None:
    """Allow enterprise tax numbers with supported uppercase alnum lengths."""
    _validate_invoice_tax_fields(_invoice_payload(tax_no))


@pytest.mark.parametrize("tax_no", ["12345678901234", "91350100M000100Y4-", "91350100M000100Y4中"])
def test_enterprise_invoice_rejects_invalid_tax_no_format(tax_no: str) -> None:
    """Reject enterprise invoice submission when taxpayer id format is invalid."""
    with pytest.raises(AppError) as error:
        _validate_invoice_tax_fields(_invoice_payload(tax_no))

    assert error.value.code == "FINANCE-INVOICE-TAX-003"
