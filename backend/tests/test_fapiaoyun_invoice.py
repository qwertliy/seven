from __future__ import annotations

import base64
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
import json

from app.db.base import Base
from app.core.app import create_app
from app.core.exceptions import AppError
from app.models.business import FinanceInvoiceAdjustmentRecord, FinanceInvoiceApplication, FinanceInvoiceExternalRecord
from app.models.business import FinanceInvoiceApplicationItem
from app.models.auth import SystemLog
from app.api.deps import db_dependency
from app.core.config import get_settings
from app.services.fapiaoyun_invoice import (
    _build_fpy_red_flush_payload,
    _build_fpy_red_invoice_detail,
    _fpy_preserve_request_serial_no,
    execute_auto_issue,
    execute_auto_red_flush,
    handle_invoice_callback,
    sync_red_flush_result,
    sync_red_invoice_number,
)
from app.services.fapiaoyun_invoice_client import FapiaoyunInvoiceClient


def _make_db():
    """Create one isolated SQLite database for Fapiaoyun invoice tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _make_shared_db():
    """Create one shared in-memory SQLite database for request-log tests."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine)()


def test_fapiaoyun_issue_payload_uses_recipient_contact_fields(monkeypatch) -> None:
    """Verify Fapiaoyun receives the documented recipient phone/mail fields."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606220003",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=300,
            issued_amount=0,
            buyer_email="lg@example.com",
            buyer_mobile="18225242366",
            student_mobile_snapshot="18225242366",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "张三",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()

        captured: dict[str, object] = {}

        def fake_issue(self, payload, request_id=None):
            captured["payload"] = payload
            captured["request_id"] = request_id
            return {"decodedData": {"invoiceList": [{"serialNo": "KP202606220003"}]}}

        monkeypatch.setattr("app.services.fapiaoyun_invoice_client.FapiaoyunInvoiceClient.issue_invoice", fake_issue)

        record = execute_auto_issue(db, application, operator_id=1)

        payload = captured["payload"]
        assert payload["buyerRecipientPhone"] == "18225242366"
        assert payload["buyerRecipientMail"] == "lg@example.com"
        assert "buyerPhone" not in payload
        assert "buyerMobile" not in payload
        assert record.status in {"PROCESSING", "SUCCEEDED"}
        assert isinstance(record, FinanceInvoiceExternalRecord)
    finally:
        db.close()


def test_fapiaoyun_issue_payload_uses_normal_line_property(monkeypatch) -> None:
    """Verify Fapiaoyun blue invoice details are sent as normal lines."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202607080001",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=300,
            issued_amount=0,
            buyer_mobile="18225242366",
            student_mobile_snapshot="18225242366",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "张三",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()

        db.add(
            FinanceInvoiceApplicationItem(
                application_id=application.id,
                item_type="ORDER",
                order_id=1,
                product_id=1,
                invoice_amount=300,
                issued_amount=0,
                source_snapshot={"orderQuantity": 1},
                is_deleted=False,
            )
        )
        db.flush()

        captured: dict[str, object] = {}

        def fake_issue(self, payload, request_id=None):
            captured["payload"] = payload
            return {"decodedData": {"invoiceList": [{"serialNo": "KP202607080001"}]}}

        monkeypatch.setattr("app.services.fapiaoyun_invoice_client.FapiaoyunInvoiceClient.issue_invoice", fake_issue)

        execute_auto_issue(db, application, operator_id=1)

        payload = captured["payload"]
        assert payload["lineProperty"] == "0"
        assert payload["invoiceDetail"][0]["goodsName"] == "培训费"
        assert payload["invoiceDetail"][0]["lineProperty"] == "0"
    finally:
        db.close()


def test_fapiaoyun_issue_accepts_processing_success_response(monkeypatch) -> None:
    """Verify Fapiaoyun accepts success=true/status=true responses with base64 serial data."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606230001",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=300,
            issued_amount=0,
            buyer_email="lg@example.com",
            buyer_mobile="18225242366",
            student_mobile_snapshot="18225242366",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "张三",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()

        def fake_issue(self, payload, request_id=None):
            return {"data": "S1AyMDI2MDYyMzAwMDE=", "errorCode": "0", "status": True, "success": True}

        monkeypatch.setattr("app.services.fapiaoyun_invoice_client.FapiaoyunInvoiceClient.issue_invoice", fake_issue)

        record = execute_auto_issue(db, application, operator_id=1)

        db.refresh(application)
        assert record.status == "PROCESSING"
        assert application.external_status == "PROCESSING"
        assert application.external_serial_no == "S1AyMDI2MDYyMzAwMDE="
        assert record.response_payload["data"] == "S1AyMDI2MDYyMzAwMDE="
    finally:
        db.close()


def test_fapiaoyun_red_invoice_detail_uses_negative_quantity() -> None:
    """Verify Fapiaoyun red invoice detail sends a non-positive quantity."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606230003",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="ISSUED",
            invoice_no="25081919842717921280",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "虚拟开票",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            source_snapshot={
                "invoiceDetailList": [
                    {
                        "detailRowNo": 1,
                        "billSourceId": "1",
                        "goodsName": "培训费",
                        "revenueCode": "3070201020000000000",
                        "specification": "培训费",
                        "units": "次",
                        "quantity": "1",
                        "price": "7358.49",
                        "taxRate": "0.06",
                    }
                ]
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606230001",
            adjustment_type="RED_FLUSH",
            amount=7800,
            original_invoice_no=application.invoice_no,
            status="PENDING",
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()

        detail = _build_fpy_red_invoice_detail(db, application, adjustment)[0]

        assert detail["quantity"] == -1.0
        assert detail["amount"] < 0
        assert detail["taxAmount"] < 0
    finally:
        db.close()


def test_fapiaoyun_red_invoice_detail_uses_original_issue_request_goods_name() -> None:
    """Verify red flush reuses the blue issue-request goods name when result details are absent."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202607100004",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="ISSUED",
            invoice_no="25081919842717921280",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "虚拟开票",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        db.add(
            FinanceInvoiceApplicationItem(
                application_id=application.id,
                item_type="ORDER",
                source_table="c_orders",
                source_id=1,
                source_no="CO202607100004",
                product_name_snapshot="消防设施操作员培训费",
                invoice_amount=7800,
                issued_amount=7800,
                red_flushed_amount=0,
                is_deleted=False,
            )
        )
        db.add(
            FinanceInvoiceExternalRecord(
                application_id=application.id,
                operation_type="ISSUE",
                external_platform="FAPIAOYUN",
                serial_no=application.application_no,
                request_id="1782199784401",
                request_payload={
                    "invoiceDetail": [{
                        "goodsName": "*非学历教育服务*消防设施操作员培训费",
                        "revenueCode": "3070201020000000000",
                        "specification": "培训费",
                        "units": "次",
                        "quantity": 1,
                        "price": 7358.49,
                        "amount": 7358.49,
                        "taxRate": "0.06",
                        "taxAmount": 441.51,
                    }]
                },
                response_payload={"success": True, "status": True, "decodedData": {"serialNo": application.application_no}},
                status="SUCCEEDED",
            )
        )
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202607100004",
            adjustment_type="RED_FLUSH",
            amount=3900,
            original_invoice_no=application.invoice_no,
            status="PENDING",
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()

        detail = _build_fpy_red_invoice_detail(db, application, adjustment)[0]

        assert detail["goodsName"] == "*非学历教育服务*消防设施操作员培训费"
        assert detail["revenueCode"] == "3070201020000000000"
        assert detail["amount"] < 0
    finally:
        db.close()


def test_fapiaoyun_full_service_red_reason_uses_invoice_error_code() -> None:
    """Verify full service red flushes submit the documented invoice-error reason."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202607090001",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="ISSUED",
            invoice_no="25081919842717921280",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "虚拟开票",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            source_snapshot={
                "invoiceDetailList": [
                    {
                        "detailRowNo": 1,
                        "billSourceId": "1",
                        "goodsName": "培训费",
                        "revenueCode": "3070201020000000000",
                        "quantity": "1",
                        "price": "7358.49",
                        "taxRate": "0.06",
                    }
                ]
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202607090001",
            adjustment_type="RED_FLUSH",
            amount=7800,
            original_invoice_no=application.invoice_no,
            status="PENDING",
            red_issue_reason="3",
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()

        payload = _build_fpy_red_flush_payload(db, application, adjustment)
        assert payload["redReason"] == "01"
        assert "invoiceProperty" not in payload
        assert "invoiceDetail" not in payload

        adjustment.red_issue_reason = "02"
        payload = _build_fpy_red_flush_payload(db, application, adjustment)
        assert payload["redReason"] == "01"
    finally:
        db.close()


def test_fapiaoyun_partial_service_red_reason_uses_service_stop_code() -> None:
    """Verify partial service red flushes avoid invoice-error and sales-return reasons."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202607090002",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="ISSUED",
            invoice_no="25081919842717921280",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "虚拟开票",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            source_snapshot={
                "invoiceDetailList": [
                    {
                        "detailRowNo": 1,
                        "billSourceId": "1",
                        "goodsName": "培训费",
                        "revenueCode": "3070201020000000000",
                        "quantity": "1",
                        "price": "7358.49",
                        "taxRate": "0.06",
                    }
                ]
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202607090002",
            adjustment_type="RED_FLUSH",
            amount=3900,
            original_invoice_no=application.invoice_no,
            status="PENDING",
            red_issue_reason="01",
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()

        payload = _build_fpy_red_flush_payload(db, application, adjustment)
        detail = payload["invoiceDetail"][0]

        assert payload["redReason"] == "03"
        assert detail["originaldetailRowNo"] == "1"
        assert detail["originalSeq"] == 0
    finally:
        db.close()


def test_fapiaoyun_auto_red_flush_submits_documented_reason(monkeypatch) -> None:
    """Verify automatic red flush sends the documented reason and a fresh serial number."""
    db = _make_db()
    captured_payload: dict[str, object] = {}
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202607090001",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="PENDING_RED_FLUSH",
            invoice_no="25081919842717921280",
            external_platform="FAPIAOYUN",
            external_status="SUCCEEDED",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "虚拟开票",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            source_snapshot={
                "invoiceDetailList": [
                    {
                        "detailRowNo": 1,
                        "billSourceId": "1",
                        "goodsName": "培训费",
                        "revenueCode": "3070201020000000000",
                        "quantity": "1",
                        "price": "7358.49",
                        "taxRate": "0.06",
                    }
                ]
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202607090001",
            adjustment_type="RED_FLUSH",
            amount=7800,
            original_invoice_no=application.invoice_no,
            status="PENDING",
            external_status="NOT_SUBMITTED",
            external_serial_no="5XH98AL4F6UW97E11TUA",
            red_issue_reason="02",
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()

        def fake_red_flush(self, payload, request_id=None):
            captured_payload.update(payload)
            return {"data": "5o+Q5Lqk57qi5Yay5oiQ5Yqf44CC", "errorCode": "0", "status": True, "success": True}

        monkeypatch.setattr("app.services.fapiaoyun_invoice_client.FapiaoyunInvoiceClient.red_flush_invoice", fake_red_flush)
        monkeypatch.setattr("app.services.fapiaoyun_invoice._apply_red_flush_success", lambda *_args, **_kwargs: None)

        execute_auto_red_flush(db, application, adjustment, operator_id=1)

        assert captured_payload["redReason"] == "01"
        assert captured_payload["serialNo"] == "KPTZ202607090001"
        assert "invoiceDetail" not in captured_payload
    finally:
        db.close()


def test_fapiaoyun_red_submit_message_does_not_replace_request_serial_no() -> None:
    """Verify accepted red-flush message text does not replace the request serial number."""
    success = _fpy_preserve_request_serial_no({"serialNo": "提交红冲成功。"}, "KPTZ202606230001")

    assert success["serialNo"] == "KPTZ202606230001"


def test_fapiaoyun_auto_red_flush_waits_for_callback_without_syncing_number(monkeypatch) -> None:
    """Verify auto red flush does not immediately query red invoice number on Fapiaoyun."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606230003",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="PENDING_RED_FLUSH",
            invoice_no="25081919842717921280",
            external_platform="FAPIAOYUN",
            external_status="SUCCEEDED",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "虚拟开票",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606230001",
            adjustment_type="RED_FLUSH",
            amount=7800,
            original_invoice_no=application.invoice_no,
            status="PENDING",
            external_status="NOT_SUBMITTED",
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()

        def fake_red_flush(self, payload, request_id=None):
            return {"data": "5o+Q5Lqk57qi5Yay5oiQ5Yqf44CC", "errorCode": "0", "status": True, "success": True}

        def fake_apply_red_flush_success(db, application, adjustment, success, operator_id):
            adjustment.status = "DONE"
            adjustment.external_status = "SUCCEEDED"
            red_application = FinanceInvoiceApplication(
                application_no="KPHC202606230001",
                request_id=application.request_id,
                application_mode="RED_FLUSH",
                source_type="RED_FLUSH",
                source_table="finance_invoice_adjustment_records",
                source_id=adjustment.id,
                source_no=adjustment.adjustment_no,
                invoice_title=application.invoice_title,
                title_type=application.title_type,
                invoice_type=application.invoice_type,
                invoice_amount=-7800,
                issued_amount=-7800,
                status="RED_FLUSHED",
                external_platform="FAPIAOYUN",
                external_serial_no=adjustment.external_serial_no,
                external_status="SUCCEEDED",
                is_deleted=False,
            )
            db.add(red_application)
            db.flush()

        def fail_sync_number(*_args, **_kwargs):
            raise AssertionError("red invoice number sync should not be called")

        monkeypatch.setattr("app.services.fapiaoyun_invoice_client.FapiaoyunInvoiceClient.red_flush_invoice", fake_red_flush)
        monkeypatch.setattr("app.services.fapiaoyun_invoice._apply_red_flush_success", fake_apply_red_flush_success)
        monkeypatch.setattr("app.services.fapiaoyun_invoice._call_sync_red_invoice_number", fail_sync_number)

        record = execute_auto_red_flush(db, application, adjustment, operator_id=1)

        assert record.status == "SUCCEEDED"
        red_application = db.query(FinanceInvoiceApplication).filter(FinanceInvoiceApplication.source_id == adjustment.id).first()
        assert red_application is not None
        assert red_application.invoice_no is None
        assert red_application.external_status == "PROCESSING"
    finally:
        db.close()


def test_fapiaoyun_sync_red_invoice_number_queries_and_fills_red_application(monkeypatch) -> None:
    """Verify Fapiaoyun red invoice number sync actively queries and fills the red application."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606230003",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="RED_FLUSHED",
            invoice_no="25081919842717921280",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "goodsCode": "3070201020000000000",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606230001",
            adjustment_type="RED_FLUSH",
            amount=7800,
            original_invoice_no=application.invoice_no,
            status="DONE",
            external_serial_no="KPTZ202606230001",
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()
        red_application = FinanceInvoiceApplication(
            application_no="KPHC202606230001",
            request_id=1,
            application_mode="RED_FLUSH",
            source_type="RED_FLUSH",
            source_table="finance_invoice_adjustment_records",
            source_id=adjustment.id,
            source_no=adjustment.adjustment_no,
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=-7800,
            issued_amount=-7800,
            status="RED_FLUSHED",
            external_platform="FAPIAOYUN",
            external_serial_no="KPTZ202606230001",
            external_status="PROCESSING",
            is_deleted=False,
        )
        db.add(red_application)
        db.commit()

        def fake_query(self, payload, request_id=None):
            assert payload["serialNo"] == "KPTZ202606230001"
            assert "invoiceNum" not in payload
            return {
                "success": True,
                "status": True,
                "decodedData": {
                    "invoiceList": [{
                        "serialNo": "KPTZ202606230001",
                        "invoiceStatus": "0",
                        "invoiceNum": "25082254632985937920",
                        "invoiceFileUrl": "https://api-dev.piaozone.com/doc/free/fileInfo/preview/red",
                    }]
                },
            }

        monkeypatch.setattr("app.services.fapiaoyun_invoice_client.FapiaoyunInvoiceClient.query_invoice", fake_query)

        record = sync_red_invoice_number(db, application, adjustment, operator_id=1)

        db.refresh(red_application)
        db.refresh(adjustment)
        assert record.status == "SUCCEEDED"
        assert red_application.invoice_no == "25082254632985937920"
        assert red_application.e_invoice_url == "https://api-dev.piaozone.com/doc/free/fileInfo/preview/red"
        assert red_application.pdf_status == "PDF_READY"
        assert red_application.external_status == "SUCCEEDED"
        assert adjustment.adjustment_invoice_no == "25082254632985937920"
    finally:
        db.close()


def test_fapiaoyun_sync_red_flush_does_not_query_by_blue_invoice_number(monkeypatch) -> None:
    """Verify red-flush result queries do not mix the red serial with the blue invoice number."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202607120001",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="PENDING_RED_FLUSH",
            invoice_no="25081919842717921280",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "虚拟开票",
                "goodsCode": "3070201020000000000",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202607120001",
            adjustment_type="RED_FLUSH",
            amount=7800,
            original_invoice_no=application.invoice_no,
            status="PENDING",
            external_serial_no="KPTZ202607120001",
            external_status="PROCESSING",
            is_deleted=False,
        )
        db.add(adjustment)
        db.commit()

        def fake_query(self, payload, request_id=None):
            assert payload == {
                "sellerTaxpayerId": "915001000000000000",
                "serialNo": "KPTZ202607120001",
            }
            return {"success": False, "status": False, "errorCode": "FPY-404", "message": "发票不存在"}

        monkeypatch.setattr("app.services.fapiaoyun_invoice_client.FapiaoyunInvoiceClient.query_invoice", fake_query)

        record = sync_red_flush_result(db, application, adjustment, operator_id=1)

        db.refresh(application)
        db.refresh(adjustment)
        assert record.status == "PROCESSING"
        assert adjustment.external_status == "PROCESSING"
        assert adjustment.external_error_message is None
        assert application.external_error_message is None
        assert application.status == "PENDING_RED_FLUSH"
    finally:
        db.close()


def test_fapiaoyun_sync_red_invoice_number_uses_red_invoice_number_when_present(monkeypatch) -> None:
    """Verify red invoice queries use the red invoice number instead of the original blue number."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202607120002",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="RED_FLUSHED",
            invoice_no="25081919842717921280",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "goodsCode": "3070201020000000000",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202607120002",
            adjustment_type="RED_FLUSH",
            amount=7800,
            original_invoice_no=application.invoice_no,
            adjustment_invoice_no="25082254632985937920",
            status="DONE",
            external_serial_no="KPTZ202607120002",
            external_status="SUCCEEDED",
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()
        red_application = FinanceInvoiceApplication(
            application_no="KPHC202607120002",
            request_id=1,
            application_mode="RED_FLUSH",
            source_type="RED_FLUSH",
            source_table="finance_invoice_adjustment_records",
            source_id=adjustment.id,
            source_no=adjustment.adjustment_no,
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=-7800,
            issued_amount=-7800,
            status="RED_FLUSHED",
            invoice_no="25082254632985937920",
            external_platform="FAPIAOYUN",
            external_serial_no="KPTZ202607120002",
            external_status="SUCCEEDED",
            is_deleted=False,
        )
        db.add(red_application)
        db.commit()

        def fake_query(self, payload, request_id=None):
            assert payload["invoiceNum"] == "25082254632985937920"
            assert payload["invoiceNum"] != application.invoice_no
            return {
                "success": True,
                "status": True,
                "decodedData": {
                    "invoiceList": [{
                        "serialNo": "KPTZ202607120002",
                        "invoiceStatus": "0",
                        "invoiceNum": "25082254632985937920",
                        "invoiceFileUrl": "https://api-dev.piaozone.com/doc/free/fileInfo/preview/red",
                    }]
                },
            }

        monkeypatch.setattr("app.services.fapiaoyun_invoice_client.FapiaoyunInvoiceClient.query_invoice", fake_query)

        record = sync_red_invoice_number(db, application, adjustment, operator_id=1)

        assert record.status == "SUCCEEDED"
    finally:
        db.close()


def test_fapiaoyun_red_callback_updates_standalone_red_application() -> None:
    """Verify red callbacks matched to blue records also fill the standalone red invoice."""
    db = _make_db()
    try:
        blue_application = FinanceInvoiceApplication(
            application_no="KP202606230003",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=7800,
            status="RED_FLUSHED",
            invoice_no="25081919842717921280",
            external_status="SUCCEEDED",
            is_deleted=False,
        )
        db.add(blue_application)
        db.flush()
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=blue_application.id,
            adjustment_no="KPTZ202606230001",
            adjustment_type="RED_FLUSH",
            amount=7800,
            original_invoice_no=blue_application.invoice_no,
            external_serial_no="KPTZ202606230001",
            external_status="SUCCEEDED",
            status="DONE",
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()
        red_application = FinanceInvoiceApplication(
            application_no="KPHC202606230001",
            request_id=1,
            application_mode="RED_FLUSH",
            source_type="RED_FLUSH",
            source_table="finance_invoice_adjustment_records",
            source_id=adjustment.id,
            source_no=adjustment.adjustment_no,
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=-7800,
            issued_amount=-7800,
            status="RED_FLUSHED",
            external_platform="FAPIAOYUN",
            external_serial_no="KPTZ202606230001",
            external_status="SUCCEEDED",
            external_error_code="-10001",
            external_error_message="发票不存在",
            is_deleted=False,
        )
        db.add(red_application)
        db.flush()
        record = FinanceInvoiceExternalRecord(
            application_id=blue_application.id,
            adjustment_id=adjustment.id,
            operation_type="RED_FLUSH",
            external_platform="FAPIAOYUN",
            serial_no="KPTZ202606230001",
            request_id="1782203773790604",
            status="SUCCEEDED",
            created_by=1,
            updated_by=1,
        )
        db.add(record)
        db.commit()

        result = handle_invoice_callback(
            db,
            {
                "interfaceCode": "INVOICE.RED",
                "data": {
                    "serialNo": "KPTZ202606230001",
                    "invoiceNum": "25082254632985937920",
                    "invoiceStatus": "0",
                    "invoiceType": "02",
                    "invoiceFileUrl": "https://api-dev.piaozone.com/doc/free/fileInfo/preview/nf1519018290425548800",
                    "redInfoBillNo": "12345678908397839762",
                    "govRedConfirmBillUuid": "5z60j33141bszegfuxte",
                },
            },
            verify_token=None,
        )

        assert result["success"] is True
        db.refresh(red_application)
        db.refresh(adjustment)
        assert red_application.invoice_no == "25082254632985937920"
        assert red_application.e_invoice_url == "https://api-dev.piaozone.com/doc/free/fileInfo/preview/nf1519018290425548800"
        assert red_application.pdf_status == "PDF_READY"
        assert red_application.external_error_code is None
        assert adjustment.adjustment_invoice_no == "25082254632985937920"
    finally:
        db.close()


def test_fapiaoyun_callback_accepts_bill_no_identifier(monkeypatch) -> None:
    """Verify Fapiaoyun callback can locate the application with billNo."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606220003",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=300,
            issued_amount=0,
            external_serial_no="KP202606220003",
            external_request_id="1782175978789036",
            external_platform="FAPIAOYUN",
            external_status="SUBMITTING",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "张三",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        db.add(
            FinanceInvoiceExternalRecord(
                application_id=application.id,
                operation_type="ISSUE",
                external_platform="FAPIAOYUN",
                serial_no="KP202606220003",
                request_id="1782175978789036",
                status="PROCESSING",
                created_by=1,
                updated_by=1,
            )
        )
        db.commit()

        def fake_apply_issue_success(db, application, success, operator_id):
            application.status = "ISSUED"
            application.external_status = "SUCCEEDED"
            application.external_error_code = None
            application.external_error_message = None
            application.exception_reason = None

        monkeypatch.setattr("app.services.fapiaoyun_invoice._apply_issue_success", fake_apply_issue_success)

        result = handle_invoice_callback(
            db,
            {
                "requestId": "1782175978789036",
                "interfaceCode": "INVOICE.OPEN",
                "data": {
                    "billNo": "KP202606220003",
                    "invoiceStatus": "2",
                    "invoiceNum": "12345678",
                    "invoiceType": "01",
                },
            },
            verify_token=None,
        )

        assert result["success"] is True
        db.refresh(application)
        assert application.external_status == "SUCCEEDED"
    finally:
        db.close()


def test_fapiaoyun_callback_decodes_base64_business_data(monkeypatch) -> None:
    """Verify Fapiaoyun callback data is decoded into business fields."""
    monkeypatch.setenv("FAPIAOYUN_AES_KEY", "configured-but-callback-is-plain-base64")
    monkeypatch.delenv("FAPIAOYUN_CALLBACK_VERIFY_TOKEN", raising=False)
    get_settings.cache_clear()
    try:
        data = (
            "eyJzZXJpYWxObyI6IktQMjAyNjA2MjMwMDAzIiwiaW52b2ljZVN0YXR1cyI6IjAiLCJpbnZvaWNlTnVtIjoi"
            "MjUwODE5MTk4NDI3MTc5MjEyODAifQ=="
        )

        result = FapiaoyunInvoiceClient().handle_callback(
            {"returnCode": "0", "interfaceCode": "INVOICE.OPEN", "data": data},
            verify_token=None,
        )

        assert result["serialNo"] == "KP202606230003"
        assert result["invoiceStatus"] == "0"
        assert result["invoiceNum"] == "25081919842717921280"
    finally:
        get_settings.cache_clear()


def test_fapiaoyun_callback_persists_decoded_payload_and_pdf_url(monkeypatch) -> None:
    """Verify decoded Fapiaoyun callback data updates invoice file fields and call records."""
    monkeypatch.delenv("FAPIAOYUN_AES_KEY", raising=False)
    monkeypatch.delenv("FAPIAOYUN_CALLBACK_VERIFY_TOKEN", raising=False)
    get_settings.cache_clear()
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606230003",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=7800,
            issued_amount=0,
            external_serial_no="KP202606230003",
            external_request_id="1782199784400",
            external_platform="FAPIAOYUN",
            external_status="PROCESSING",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "虚拟开票",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        record = FinanceInvoiceExternalRecord(
            application_id=application.id,
            operation_type="ISSUE",
            external_platform="FAPIAOYUN",
            serial_no="KP202606230003",
            request_id="1782199784400",
            status="PROCESSING",
            created_by=1,
            updated_by=1,
        )
        db.add(record)
        db.commit()

        business_data = {
            "serialNo": "KP202606230003",
            "invoiceStatus": "0",
            "invoiceType": "02",
            "invoiceNum": "25081919842717921280",
            "invoiceFileUrl": "https://api-dev.piaozone.com/doc/free/fileInfo/preview/nf1519001549389615104",
            "invoiceImageUrl": "https://api-dev.piaozone.com/doc/free/fileInfo/preview/ns2026061519001549939068928",
        }
        encoded_data = base64.b64encode(json.dumps(business_data, ensure_ascii=False).encode("utf-8")).decode("utf-8")

        result = handle_invoice_callback(
            db,
            {
                "requestId": "1782199784400",
                "interfaceCode": "INVOICE.OPEN",
                "data": encoded_data,
            },
            verify_token=None,
        )

        assert result["success"] is True
        db.refresh(application)
        db.refresh(record)
        assert application.status == "ISSUED"
        assert application.invoice_no == "25081919842717921280"
        assert application.e_invoice_url == business_data["invoiceFileUrl"]
        assert application.pdf_status == "PDF_READY"
        assert record.callback_payload["data"] == encoded_data
        assert record.callback_payload["decodedData"]["invoiceFileUrl"] == business_data["invoiceFileUrl"]
    finally:
        db.close()
        get_settings.cache_clear()


def test_fapiaoyun_callback_route_does_not_write_audit_log(monkeypatch) -> None:
    """Verify the public callback route no longer writes an operation log."""
    app = create_app()
    engine, db = _make_shared_db()
    try:
        app.dependency_overrides[db_dependency] = lambda: db
        audit_session_factory = sessionmaker(bind=engine)
        monkeypatch.setattr("app.core.operation_audit.SessionLocal", audit_session_factory)
        application = FinanceInvoiceApplication(
            application_no="KP202606230001",
            request_id=1,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李广",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=300,
            issued_amount=0,
            external_serial_no="KP202606230001",
            external_request_id="1782116122395948",
            external_platform="FAPIAOYUN",
            external_status="SUBMITTING",
            invoice_subject_snapshot={
                "subjectName": "重庆瀚联教育科技有限公司",
                "sellerTaxNo": "915001000000000000",
                "drawer": "张三",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        db.add(
            FinanceInvoiceExternalRecord(
                application_id=application.id,
                operation_type="ISSUE",
                external_platform="FAPIAOYUN",
                serial_no="KP202606230001",
                request_id="1782116122395948",
                status="PROCESSING",
                created_by=1,
                updated_by=1,
            )
        )
        db.commit()

        client = TestClient(app)
        response = client.post(
            "/api/public/invoices/callback",
            json={
                "requestId": "1782116122395948",
                "interfaceCode": "INVOICE.OPEN",
                "data": {
                    "billNo": "KP202606230001",
                    "invoiceStatus": "2",
                    "invoiceNum": "12345678",
                    "invoiceType": "01",
                },
            },
        )

        assert response.status_code == 200
        rows = db.query(SystemLog).order_by(SystemLog.id.desc()).all()
        assert rows == []
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_fapiaoyun_callback_route_writes_system_log_on_error(monkeypatch) -> None:
    """Verify a failed invoice callback is persisted in the system log."""
    app = create_app()
    engine, db = _make_shared_db()
    try:
        app.dependency_overrides[db_dependency] = lambda: db
        monkeypatch.setattr("app.api.routes_public.SessionLocal", sessionmaker(bind=engine))

        client = TestClient(app)
        response = client.post(
            "/api/public/invoices/callback",
            json={
                "requestId": "missing-request",
                "interfaceCode": "INVOICE.OPEN",
                "data": {
                    "billNo": "KP404",
                    "invoiceStatus": "2",
                    "invoiceNum": "12345678",
                },
            },
        )

        assert response.status_code == 404
        row = db.query(SystemLog).order_by(SystemLog.id.desc()).first()
        assert row is not None
        assert row.module == "finance"
        assert row.action == "invoice:callback"
        assert row.success is False
        assert row.status_code == 404
        assert row.result_code == "FAPIAOYUN-CALLBACK-APPLICATION-404"
        assert row.content == "发票通知回调失败"
        assert "KP404" in (row.request_params or "")
    finally:
        app.dependency_overrides.clear()
        db.close()
