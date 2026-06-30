from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from prepare_legacy_payment_import import (  # noqa: E402
    grouped_order_correction_action,
    order_correction_action,
    receivable_order_correction_row,
)


def test_order_correction_marks_paid_order_with_exam_unpaid_as_partial() -> None:
    """Verify a paid ledger row with 已考未收 becomes a partial-paid order."""
    row = {
        "sourceFile": "legacy.xlsx",
        "sourceSheet": "收款汇总",
        "row": 2,
        "studentName": "张三",
        "rawIdCard": "110101199001011234",
        "baseIdCard": "110101199001011234",
        "idCardSuffix": "",
        "paymentProject": "消防设施操作员",
        "salesperson": "业务员A",
        "receiptAccount": "账户A",
        "courseFeeAmount": Decimal("1000.00"),
        "appraisalFeeAmount": Decimal("0.00"),
        "otherAmount": Decimal("0.00"),
        "totalAmount": Decimal("1000.00"),
        "examUnpaidAmount": Decimal("500.00"),
    }
    order = {
        "id": 1,
        "order_no": "CO202606290001",
        "amount": Decimal("1000.00"),
        "paid_amount": Decimal("1000.00"),
        "payment_status": "PAID",
        "status": "PAID",
    }

    action = order_correction_action(row, order, "STRONG_MATCH", "LEGACYPAY202606290001")

    assert action["target"]["amount"] == "1500.00"
    assert action["target"]["paidAmount"] == "1000.00"
    assert action["target"]["unpaidAmount"] == "500.00"
    assert action["target"]["paymentStatus"] == "PARTIAL"
    assert action["target"]["status"] == "PARTIAL_PAID"
    assert action["target"]["serviceFirst"] is False
    assert action["target"]["serviceFirstReason"] is None


def test_grouped_order_correction_marks_paid_order_with_exam_unpaid_as_partial() -> None:
    """Verify aggregated ledger rows keep 已收 and 已考未收 in partial-paid status."""
    rows = [
        {
            "sourceFile": "legacy.xlsx",
            "sourceSheet": "收款汇总",
            "row": 2,
            "studentName": "李四",
            "rawIdCard": "110101199001015678",
            "baseIdCard": "110101199001015678",
            "idCardSuffix": "",
            "paymentProject": "消防设施操作员",
            "salesperson": "业务员A",
            "receiptAccount": "账户A",
            "courseFeeAmount": Decimal("600.00"),
            "appraisalFeeAmount": Decimal("0.00"),
            "otherAmount": Decimal("0.00"),
            "totalAmount": Decimal("600.00"),
            "examUnpaidAmount": Decimal("400.00"),
        },
        {
            "sourceFile": "legacy.xlsx",
            "sourceSheet": "收款汇总",
            "row": 3,
            "studentName": "李四",
            "rawIdCard": "110101199001015678",
            "baseIdCard": "110101199001015678",
            "idCardSuffix": "",
            "paymentProject": "消防设施操作员",
            "salesperson": "业务员A",
            "receiptAccount": "账户A",
            "courseFeeAmount": Decimal("400.00"),
            "appraisalFeeAmount": Decimal("0.00"),
            "otherAmount": Decimal("0.00"),
            "totalAmount": Decimal("400.00"),
            "examUnpaidAmount": Decimal("0.00"),
        },
    ]
    order = {
        "id": 2,
        "order_no": "CO202606290002",
        "amount": Decimal("1000.00"),
        "paid_amount": Decimal("1000.00"),
        "payment_status": "PAID",
        "status": "PAID",
    }

    action = grouped_order_correction_action(order, rows, "LEGACYPAY202606290001")

    assert action is not None
    assert action["target"]["amount"] == "1400.00"
    assert action["target"]["paidAmount"] == "1000.00"
    assert action["target"]["unpaidAmount"] == "400.00"
    assert action["target"]["paymentStatus"] == "PARTIAL"
    assert action["target"]["status"] == "PARTIAL_PAID"
    assert action["target"]["serviceFirst"] is False
    assert action["target"]["serviceFirstReason"] is None


def test_receivable_summary_row_combines_with_detail_payment_without_duplicate_income() -> None:
    """Verify summary 已考未收 and detail 首付款 combine into one partial order target."""
    summary_row = {
        "sourceFile": "2024-2026瀚联缴费明细表.xlsx",
        "sourceSheet": "202401起收款汇总",
        "row": 44,
        "studentName": "沈青霞",
        "rawIdCard": "500381199202099621",
        "baseIdCard": "500381199202099621",
        "idCardSuffix": "",
        "paymentProject": "中级-监控-基础班",
        "salesperson": "刘芳",
        "channel": "渠道-阳光职校",
        "receiptAccount": "",
        "courseFeeAmount": Decimal("600.00"),
        "appraisalFeeAmount": Decimal("0.00"),
        "otherAmount": Decimal("0.00"),
        "totalAmount": Decimal("600.00"),
        "examUnpaidAmount": Decimal("400.00"),
    }
    detail_payment_row = {
        "sourceFile": "2024-2026瀚联缴费明细表.xlsx",
        "sourceSheet": "收款明细",
        "row": 45,
        "studentName": "沈青霞",
        "rawIdCard": "500381199202099621",
        "baseIdCard": "500381199202099621",
        "idCardSuffix": "",
        "paymentProject": "中级-监控-基础班-首付款",
        "salesperson": "刘芳",
        "channel": "",
        "receiptAccount": "公共学校：公对公（交通银行）",
        "courseFeeAmount": Decimal("600.00"),
        "appraisalFeeAmount": Decimal("0.00"),
        "otherAmount": Decimal("0.00"),
        "totalAmount": Decimal("600.00"),
        "examUnpaidAmount": Decimal("0.00"),
    }
    order = {
        "id": 149643,
        "order_no": "DD016587",
        "amount": Decimal("600.00"),
        "paid_amount": Decimal("600.00"),
        "payment_status": "PAID",
        "status": "PAID",
    }

    action = grouped_order_correction_action(
        order,
        [receivable_order_correction_row(summary_row), detail_payment_row],
        "LEGACYPAY20260629161637",
    )

    assert action is not None
    assert action["target"]["amount"] == "1000.00"
    assert action["target"]["paidAmount"] == "600.00"
    assert action["target"]["unpaidAmount"] == "400.00"
    assert action["target"]["paymentStatus"] == "PARTIAL"
    assert action["target"]["status"] == "PARTIAL_PAID"
    assert action["target"]["serviceFirst"] is False
    assert action["target"]["serviceFirstReason"] is None


def test_zero_paid_exam_unpaid_stays_service_first() -> None:
    """Verify fully unpaid 已考未收 remains a service-first effective order."""
    row = {
        "sourceFile": "legacy.xlsx",
        "sourceSheet": "收款汇总",
        "row": 2,
        "studentName": "王五",
        "rawIdCard": "110101199001019999",
        "baseIdCard": "110101199001019999",
        "idCardSuffix": "",
        "paymentProject": "消防设施操作员",
        "salesperson": "业务员A",
        "receiptAccount": "",
        "courseFeeAmount": Decimal("0.00"),
        "appraisalFeeAmount": Decimal("0.00"),
        "otherAmount": Decimal("0.00"),
        "totalAmount": Decimal("0.00"),
        "examUnpaidAmount": Decimal("400.00"),
    }
    order = {
        "id": 3,
        "order_no": "CO202606290003",
        "amount": Decimal("0.00"),
        "paid_amount": Decimal("0.00"),
        "payment_status": "UNPAID",
        "status": "PENDING_PAY",
    }

    action = order_correction_action(row, order, "ZERO_SERVICE_FIRST_RECEIVABLE", "LEGACYPAY202606290001")

    assert action["target"]["amount"] == "400.00"
    assert action["target"]["paidAmount"] == "0.00"
    assert action["target"]["unpaidAmount"] == "400.00"
    assert action["target"]["paymentStatus"] == "UNPAID"
    assert action["target"]["status"] == "EFFECTIVE_PENDING_PAYMENT"
    assert action["target"]["serviceFirst"] is True
    assert action["target"]["serviceFirstReason"] == "历史台账已考未收补录，批次 LEGACYPAY202606290001"
