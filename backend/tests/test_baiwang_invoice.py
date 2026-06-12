from __future__ import annotations

import json
from urllib import parse

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.base import Base
from app.models.business import (
    FinanceInvoiceAdjustmentRecord,
    FinanceInvoiceApplication,
    FinanceInvoiceApplicationItem,
    FinanceInvoiceExternalRecord,
)
from app.models.scheduled_job import ScheduledJob, ScheduledJobRun, ScheduledJobRunLog
from app.services.baiwang_invoice import handle_baiwang_invoice_callback
from app.services.baiwang_invoice import execute_auto_issue, execute_auto_red_flush, sync_invoice_result, sync_red_flush_result
from app.services.baiwang_invoice_client import BaiwangInvoiceClient
from app.services.scheduled_jobs import create_scheduled_job_run


class _FakeHttpResponse:
    """Provide one urllib-compatible JSON response context."""

    def __init__(self, payload: dict) -> None:
        """Store one response payload."""
        self._payload = payload

    def __enter__(self):
        """Return this fake response."""
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        """Close the fake response context."""

    def read(self) -> bytes:
        """Return encoded JSON response bytes."""
        return json.dumps(self._payload).encode("utf-8")


def _make_db():
    """Create one isolated SQLite database for Baiwang invoice tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _seed_application(db) -> tuple[FinanceInvoiceApplication, list[FinanceInvoiceApplicationItem]]:
    """Seed one issued invoice application with two item rows."""
    application = FinanceInvoiceApplication(
        application_no="KP202606020001",
        request_id=1,
        application_mode="BATCH",
        batch_invoice_mode="UNIFIED",
        source_type="C_ORDER_BATCH",
        invoice_title="张三",
        title_type="PERSONAL",
        invoice_type="NORMAL",
        invoice_amount=200,
        issued_amount=200,
        status="PENDING_RED_FLUSH",
        external_status="SUCCEEDED",
        red_flushed_amount=0,
        red_flush_status="PENDING_RED_FLUSH",
        is_deleted=False,
    )
    db.add(application)
    db.flush()
    items = [
        FinanceInvoiceApplicationItem(
            application_id=application.id,
            item_type="ORDER",
            invoice_amount=100,
            issued_amount=100,
            red_flushed_amount=0,
            is_deleted=False,
        ),
        FinanceInvoiceApplicationItem(
            application_id=application.id,
            item_type="ORDER",
            invoice_amount=100,
            issued_amount=100,
            red_flushed_amount=0,
            is_deleted=False,
        ),
    ]
    db.add_all(items)
    db.flush()
    return application, items


def test_baiwang_client_posts_json_body_with_public_query_params(monkeypatch) -> None:
    """Verify Baiwang calls use URL common parameters and a JSON POST body."""
    monkeypatch.setenv("BAIWANG_APP_KEY", "app-key")
    monkeypatch.setenv("BAIWANG_APP_SECRET", "app-secret")
    monkeypatch.setenv("BAIWANG_TOKEN", "token-value")
    monkeypatch.setenv("BAIWANG_ENCRYPT_TYPE", "NONE")
    monkeypatch.setenv("BAIWANG_ENCRYPT_SCOPE", "00")
    get_settings.cache_clear()
    captured: dict[str, object] = {}

    def fake_urlopen(req, timeout):
        captured["url"] = req.full_url
        captured["body"] = req.data
        captured["headers"] = req.headers
        captured["timeout"] = timeout
        return _FakeHttpResponse({"success": True, "response": {"success": []}})

    monkeypatch.setattr("app.services.baiwang_invoice_client.request.urlopen", fake_urlopen)
    try:
        BaiwangInvoiceClient().issue_invoice({"isSplit": False, "data": {"serialNo": "KP001"}}, request_id="REQ001")
    finally:
        get_settings.cache_clear()

    query = parse.parse_qs(parse.urlparse(str(captured["url"])).query)
    assert query["method"] == ["baiwang.s.outputinvoice.invoice"]
    assert query["version"] == ["7.0"]
    assert query["token"] == ["token-value"]
    assert query["requestId"] == ["REQ001"]
    assert query["sign"]
    assert json.loads(bytes(captured["body"]).decode("utf-8")) == {"isSplit": False, "data": {"serialNo": "KP001"}}
    assert captured["headers"]["Content-type"] == "application/json;charset=UTF-8"
    assert "Body" not in captured["headers"]


def test_baiwang_fast_red_uses_documented_version(monkeypatch) -> None:
    """Verify Baiwang fast red uses the documented 6.0 API version."""
    monkeypatch.setenv("BAIWANG_APP_KEY", "app-key")
    monkeypatch.setenv("BAIWANG_APP_SECRET", "app-secret")
    monkeypatch.setenv("BAIWANG_TOKEN", "token-value")
    monkeypatch.setenv("BAIWANG_ENCRYPT_TYPE", "NONE")
    monkeypatch.setenv("BAIWANG_ENCRYPT_SCOPE", "00")
    get_settings.cache_clear()
    captured: dict[str, object] = {}

    def fake_urlopen(req, timeout):
        captured["url"] = req.full_url
        return _FakeHttpResponse({"success": True, "response": {"serialNo": "RED001"}})

    monkeypatch.setattr("app.services.baiwang_invoice_client.request.urlopen", fake_urlopen)
    try:
        BaiwangInvoiceClient().fast_red_invoice({"orderNo": "KPTZ001"}, request_id="REQRED001")
    finally:
        get_settings.cache_clear()

    query = parse.parse_qs(parse.urlparse(str(captured["url"])).query)
    assert query["method"] == ["baiwang.s.outputinvoice.fastRed"]
    assert query["version"] == ["6.0"]


def test_auto_issue_acceptance_keeps_application_processing(monkeypatch) -> None:
    """Verify Baiwang invoice acceptance does not mark a final invoice as issued."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606020009",
            request_id=9,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="张三",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=100,
            issued_amount=0,
            status="PENDING_ISSUE",
            external_status="NOT_SUBMITTED",
            remark="发票备注展示在票面",
            invoice_subject_snapshot={
                "sellerTaxNo": "913301008888888888",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
                "normalInvoiceTypeCode": "02",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        db.add(
            FinanceInvoiceApplicationItem(
                application_id=application.id,
                item_type="ORDER",
                order_id=9,
                product_id=99,
                invoice_amount=100,
                issued_amount=0,
                source_snapshot={"orderQuantity": 3},
                is_deleted=False,
            )
        )
        db.flush()
        captured: dict[str, object] = {}

        def fake_issue(self, payload, request_id=None):
            captured["payload"] = payload
            captured["requestId"] = request_id
            return {"success": True, "response": {"serialNo": "23112413590169005109"}}

        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.issue_invoice", fake_issue)

        record = execute_auto_issue(db, application, operator_id=1)

        assert captured["payload"]["orderNo"] == "KP202606020009"
        assert captured["payload"]["invoiceType"] == "1"
        assert captured["payload"]["remark"] == "发票备注展示在票面"
        assert captured["payload"]["invoiceDetailList"][0]["goodsName"] == "*非学历教育服务*培训费"
        assert captured["payload"]["invoiceDetailList"][0]["goodsQuantity"] == "3"
        assert captured["payload"]["invoiceDetailList"][0]["goodsPrice"] == "33.33333333"
        assert "data" not in captured["payload"]
        assert application.external_serial_no == "23112413590169005109"
        assert application.external_status == "PROCESSING"
        assert application.status == "PENDING_ISSUE"
        assert record.status == "PROCESSING"
    finally:
        db.close()


def test_sync_invoice_result_sends_order_no_and_serial_no(monkeypatch) -> None:
    """Verify Baiwang result query keeps the local orderNo and Baiwang serialNo distinct."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606020010",
            request_id=10,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李四",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=100,
            issued_amount=0,
            status="PENDING_ISSUE",
            external_status="PROCESSING",
            external_serial_no="26060214535756000294",
            invoice_subject_snapshot={
                "sellerTaxNo": "913301008888888888",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
                "normalInvoiceTypeCode": "02",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()
        captured: dict[str, object] = {}

        def fake_query(self, payload, request_id=None):
            captured["payload"] = payload
            return {"success": True, "response": {"serialNo": "26060214535756000294"}}

        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.query_invoice_result", fake_query)

        record = sync_invoice_result(db, application, operator_id=1)

        assert captured["payload"]["orderNos"] == ["KP202606020010"]
        assert captured["payload"]["serialNos"] == ["26060214535756000294"]
        assert captured["payload"]["detailMark"] == "1"
        assert record.status == "PROCESSING"
    finally:
        db.close()


def test_sync_invoice_result_applies_query_array_invoice_result(monkeypatch) -> None:
    """Verify Baiwang query array response updates the local invoice result."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606020011",
            request_id=11,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李四",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=100,
            issued_amount=0,
            status="PENDING_ISSUE",
            external_status="PROCESSING",
            external_serial_no="26060214535756000295",
            invoice_subject_snapshot={
                "sellerTaxNo": "913301008888888888",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
                "normalInvoiceTypeCode": "02",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()

        def fake_query(self, payload, request_id=None):
            return {
                "success": True,
                "response": [
                    {
                        "serialNo": "26060214535756000295",
                        "orderNo": "KP202606020011",
                        "status": "01",
                        "digitInvoiceNo": "25502000000000123456",
                        "pdfUrl": "https://example.com/invoice.pdf",
                    }
                ],
            }

        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.query_invoice_result", fake_query)

        record = sync_invoice_result(db, application, operator_id=1)

        assert record.status == "SUCCEEDED"
        assert application.status == "ISSUED"
        assert application.external_status == "SUCCEEDED"
        assert application.invoice_no == "25502000000000123456"
        assert application.e_invoice_url == "https://example.com/invoice.pdf"
        assert application.pdf_status == "PDF_READY"
    finally:
        db.close()


def test_sync_invoice_result_keeps_accepted_application_processing_on_query_error(monkeypatch) -> None:
    """Verify a Baiwang query parameter error does not block an accepted invoice application."""
    db = _make_db()
    try:
        application = FinanceInvoiceApplication(
            application_no="KP202606020012",
            request_id=12,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李四",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=100,
            issued_amount=0,
            status="PENDING_ISSUE",
            external_status="FAILED",
            external_serial_no="26060214535756000296",
            exception_reason="业务流水号和开票单号不能同时为空",
            invoice_subject_snapshot={
                "sellerTaxNo": "913301008888888888",
                "goodsCode": "3070201020000000000",
                "defaultTaxRate": "0.06",
                "normalInvoiceTypeCode": "02",
            },
            is_deleted=False,
        )
        db.add(application)
        db.flush()

        def fake_query(self, payload, request_id=None):
            return {
                "success": False,
                "method": "baiwang.s.outputinvoice.query",
                "errorResponse": {
                    "subCode": "A0257",
                    "subMessage": "业务流水号和开票单号不能同时为空",
                },
            }

        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.query_invoice_result", fake_query)

        record = sync_invoice_result(db, application, operator_id=1)

        assert record.status == "PROCESSING"
        assert application.status == "PENDING_ISSUE"
        assert application.external_status == "PROCESSING"
        assert application.exception_reason is None
    finally:
        db.close()


def test_auto_fast_red_payload_uses_documented_negative_details(monkeypatch) -> None:
    """Verify Baiwang fast red payload uses original invoice keys and negative details."""
    db = _make_db()
    try:
        application, _items = _seed_application(db)
        application.application_no = "KP202606020013"
        application.external_serial_no = "26060214535756000297"
        application.invoice_no = "25502000000000123457"
        application.source_snapshot = {
            "baiwangInvoiceDetailList": [
                {
                    "goodsLineNo": "1",
                    "goodsName": "培训费",
                    "goodsCode": "3070201020000000000",
                    "goodsTaxRate": "0.06",
                }
            ]
        }
        application.invoice_subject_snapshot = {
            "sellerTaxNo": "913301008888888888",
            "goodsCode": "3070201020000000000",
            "defaultTaxRate": "0.06",
            "normalInvoiceTypeCode": "02",
        }
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606020003",
            adjustment_type="RED_FLUSH",
            trigger_type="REFUND",
            amount=106,
            status="PENDING",
            external_status="NOT_SUBMITTED",
            red_issue_reason="3",
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()
        captured: dict[str, object] = {}

        def fake_fast_red(self, payload, request_id=None):
            captured["payload"] = payload
            return {"success": True, "response": None}

        def fake_query_page(self, payload, request_id=None):
            return {"success": True, "response": {"list": []}}

        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.fast_red_invoice", fake_fast_red)
        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.query_invoice_page", fake_query_page)

        record = execute_auto_red_flush(db, application, adjustment, operator_id=1)

        payload = captured["payload"]
        assert payload["orderNo"] == "KPTZ202606020003"
        assert payload["originalSerialNo"] == "26060214535756000297"
        assert payload["originalOrderNo"] == "KP202606020013"
        assert payload["originalDigitInvoiceNo"] == "25502000000000123457"
        assert payload["fastIssueRedType"] == "1"
        assert payload["entryIdentity"] == "01"
        assert "applyType" not in payload
        assert payload["details"][0]["originalInvoiceDetailNo"] == "1"
        assert payload["details"][0]["goodsName"] == "培训费"
        assert payload["details"][0]["goodsTotalPrice"] == "-100.00"
        assert payload["details"][0]["goodsTotalTax"] == "-6.00"
        assert "invoiceDetailList" not in payload
        assert record.status == "SUCCEEDED"
        assert adjustment.status == "DONE"
        assert adjustment.external_status == "SUCCEEDED"
        assert adjustment.external_serial_no == "KPTZ202606020003"
    finally:
        db.close()


def test_red_flush_callback_updates_affected_item_once(monkeypatch) -> None:
    """Verify a duplicate red-flush callback only updates the refunded item once."""
    monkeypatch.setenv("BAIWANG_CALLBACK_VERIFY_TOKEN", "verify-token")
    get_settings.cache_clear()
    db = _make_db()
    try:
        application, items = _seed_application(db)
        application.invoice_subject_snapshot = {
            "sellerTaxNo": "913301008888888888",
            "goodsCode": "3070201020000000000",
            "defaultTaxRate": "0.06",
            "normalInvoiceTypeCode": "02",
        }
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606020001",
            adjustment_type="RED_FLUSH",
            trigger_type="REFUND",
            amount=50,
            status="PENDING",
            external_status="PROCESSING",
            source_snapshot={"itemAmounts": [{"itemId": items[0].id, "amount": 50}]},
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()
        record = FinanceInvoiceExternalRecord(
            application_id=application.id,
            adjustment_id=adjustment.id,
            operation_type="RED_FLUSH",
            serial_no="KPTZ202606020001",
            request_id="REQRED001",
            status="PENDING",
        )
        db.add(record)
        db.commit()
        payload = {
            "requestId": "REQRED001",
            "response": {"success": [{"invoiceNo": "RED001", "serialNo": "KPTZ202606020001"}]},
        }

        handle_baiwang_invoice_callback(db, payload, "verify-token")
        handle_baiwang_invoice_callback(db, payload, "verify-token")

        db.refresh(application)
        db.refresh(adjustment)
        db.refresh(items[0])
        db.refresh(items[1])
        assert float(application.red_flushed_amount) == 50
        assert application.status == "PARTIAL_RED_FLUSHED"
        assert application.red_flush_status == "PARTIAL_RED_FLUSHED"
        assert adjustment.status == "DONE"
        assert adjustment.external_status == "SUCCEEDED"
        assert float(items[0].red_flushed_amount) == 50
        assert float(items[1].red_flushed_amount) == 0
        red_application = (
            db.query(FinanceInvoiceApplication)
            .filter(
                FinanceInvoiceApplication.source_table == "finance_invoice_adjustment_records",
                FinanceInvoiceApplication.source_id == adjustment.id,
                FinanceInvoiceApplication.is_deleted.is_(False),
            )
            .one()
        )
        assert red_application.status == "RED_FLUSHED"
        assert float(red_application.invoice_amount) == -50
        assert red_application.invoice_no == "RED001"
    finally:
        db.close()
        get_settings.cache_clear()


def test_baiwang_document_callback_updates_red_application_by_order_no(monkeypatch) -> None:
    """Verify documented Baiwang callback data updates standalone red invoice records."""
    monkeypatch.delenv("BAIWANG_CALLBACK_VERIFY_TOKEN", raising=False)
    get_settings.cache_clear()
    db = _make_db()
    try:
        application, items = _seed_application(db)
        application.invoice_subject_snapshot = {
            "sellerTaxNo": "913301008888888888",
            "goodsCode": "3070201020000000000",
            "defaultTaxRate": "0.06",
            "normalInvoiceTypeCode": "02",
        }
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606020011",
            adjustment_type="RED_FLUSH",
            trigger_type="REFUND",
            amount=50,
            status="PENDING",
            external_status="PROCESSING",
            external_serial_no="KPTZ202606020011",
            source_snapshot={"itemAmounts": [{"itemId": items[0].id, "amount": 50}]},
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()
        from app.services.baiwang_invoice import _apply_red_flush_success

        _apply_red_flush_success(db, application, adjustment, {}, operator_id=1)
        db.commit()
        red_application = (
            db.query(FinanceInvoiceApplication)
            .filter(
                FinanceInvoiceApplication.source_table == "finance_invoice_adjustment_records",
                FinanceInvoiceApplication.source_id == adjustment.id,
                FinanceInvoiceApplication.is_deleted.is_(False),
            )
            .one()
        )
        payload = {
            "method": "baiwang.s.callback.invoice",
            "type": "01",
            "taxNo": "913301008888888888",
            "version": "1.0.0",
            "data": json.dumps(
                {
                    "serialNo": "260602180000000001",
                    "orderNo": "KPTZ202606020011",
                    "invoiceType": "2",
                    "status": "01",
                    "invoiceNo": "20006351634800008888",
                    "digitInvoiceNo": "20006351634800008888",
                    "pdfUrl": "https://example.com/red-callback.pdf",
                },
                ensure_ascii=False,
            ),
        }

        result = handle_baiwang_invoice_callback(db, payload, None)

        db.refresh(red_application)
        db.refresh(adjustment)
        assert result["success"] is True
        assert red_application.invoice_no == "20006351634800008888"
        assert red_application.e_invoice_url == "https://example.com/red-callback.pdf"
        assert red_application.pdf_status == "PDF_READY"
        assert adjustment.adjustment_invoice_no == "20006351634800008888"
    finally:
        db.close()
        get_settings.cache_clear()


def test_sync_red_flush_result_treats_null_success_response_as_done(monkeypatch) -> None:
    """Verify Baiwang red query success with null response still completes red flush."""
    db = _make_db()
    try:
        application, items = _seed_application(db)
        application.invoice_subject_snapshot = {
            "sellerTaxNo": "913301008888888888",
            "goodsCode": "3070201020000000000",
            "defaultTaxRate": "0.06",
            "normalInvoiceTypeCode": "02",
        }
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606020004",
            adjustment_type="RED_FLUSH",
            trigger_type="REFUND",
            amount=50,
            status="PENDING",
            external_status="PROCESSING",
            external_serial_no="KPTZ202606020004",
            source_snapshot={"itemAmounts": [{"itemId": items[0].id, "amount": 50}]},
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()

        def fake_query(self, payload, request_id=None):
            return {"success": True, "response": None}

        def fake_query_page(self, payload, request_id=None):
            return {"success": True, "response": {"list": []}}

        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.query_invoice_result", fake_query)
        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.query_invoice_page", fake_query_page)

        record = sync_red_flush_result(db, application, adjustment, operator_id=1)

        assert record.status == "SUCCEEDED"
        assert adjustment.status == "DONE"
        assert adjustment.external_status == "SUCCEEDED"
        assert application.status == "PARTIAL_RED_FLUSHED"
        red_application = (
            db.query(FinanceInvoiceApplication)
            .filter(
                FinanceInvoiceApplication.source_table == "finance_invoice_adjustment_records",
                FinanceInvoiceApplication.source_id == adjustment.id,
                FinanceInvoiceApplication.is_deleted.is_(False),
            )
            .one()
        )
        assert float(red_application.invoice_amount) == -50
    finally:
        db.close()


def test_sync_red_flush_result_fills_red_invoice_number_from_query_page(monkeypatch) -> None:
    """Verify red-flush success queries queryPage and fills the red invoice number."""
    db = _make_db()
    try:
        application, items = _seed_application(db)
        application.application_no = "KP202606020012"
        application.invoice_no = "20006351634800006757"
        application.external_serial_no = "26060217231356000480"
        application.invoice_subject_snapshot = {
            "sellerTaxNo": "913301008888888888",
            "goodsCode": "3070201020000000000",
            "defaultTaxRate": "0.06",
            "normalInvoiceTypeCode": "02",
        }
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606020008",
            adjustment_type="RED_FLUSH",
            trigger_type="REFUND",
            amount=50,
            status="PENDING",
            external_status="PROCESSING",
            external_serial_no="KPTZ202606020008",
            source_snapshot={"itemAmounts": [{"itemId": items[0].id, "amount": 50}]},
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()
        captured: dict[str, object] = {}

        def fake_query(self, payload, request_id=None):
            return {"success": True, "response": None}

        def fake_query_page(self, payload, request_id=None):
            captured["payload"] = payload
            return {
                "success": True,
                "response": {
                    "list": [
                        {
                            "orderNo": "KPTZ202606020008",
                            "status": "01",
                            "digitInvoiceNo": "20006351634800009999",
                            "pdfUrl": "https://example.com/red.pdf",
                        }
                    ]
                },
            }

        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.query_invoice_result", fake_query)
        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.query_invoice_page", fake_query_page)

        record = sync_red_flush_result(db, application, adjustment, operator_id=1)

        red_application = (
            db.query(FinanceInvoiceApplication)
            .filter(
                FinanceInvoiceApplication.source_table == "finance_invoice_adjustment_records",
                FinanceInvoiceApplication.source_id == adjustment.id,
                FinanceInvoiceApplication.is_deleted.is_(False),
            )
            .one()
        )
        assert record.status == "SUCCEEDED"
        assert captured["payload"]["orderNo"] == "KPTZ202606020008"
        assert "serialNo" not in captured["payload"]
        assert red_application.invoice_no == "20006351634800009999"
        assert red_application.e_invoice_url == "https://example.com/red.pdf"
        assert red_application.pdf_status == "PDF_READY"
        assert adjustment.adjustment_invoice_no == "20006351634800009999"
        red_query_record = (
            db.query(FinanceInvoiceExternalRecord)
            .filter(
                FinanceInvoiceExternalRecord.application_id == red_application.id,
                FinanceInvoiceExternalRecord.adjustment_id == adjustment.id,
                FinanceInvoiceExternalRecord.operation_type == "QUERY",
            )
            .one()
        )
        assert red_query_record.status == "SUCCEEDED"
    finally:
        db.close()


def test_auto_red_flush_uses_remaining_original_tax_for_final_amount(monkeypatch) -> None:
    """Verify the final partial red flush uses the original invoice's remaining tax cents."""
    db = _make_db()
    try:
        application, items = _seed_application(db)
        application.application_no = "KP202606020012"
        application.invoice_amount = 8800
        application.issued_amount = 8800
        application.red_flushed_amount = 4000
        application.invoice_no = "20006351634800006757"
        application.external_serial_no = "26060217231356000480"
        application.source_snapshot = {
            "baiwangInvoiceDetailList": [
                {
                    "goodsLineNo": "1",
                    "goodsName": "培训费",
                    "goodsCode": "3070201020000000000",
                    "goodsTaxRate": "0.06",
                    "goodsTotalPriceTax": "8800.00",
                    "goodsTotalPrice": "8301.89",
                    "goodsTotalTax": "498.11",
                }
            ]
        }
        application.invoice_subject_snapshot = {
            "sellerTaxNo": "913301008888888888",
            "goodsCode": "3070201020000000000",
            "defaultTaxRate": "0.06",
            "normalInvoiceTypeCode": "02",
        }
        items[0].issued_amount = 8800
        items[0].red_flushed_amount = 4000
        items[1].issued_amount = 0
        items[1].red_flushed_amount = 0
        prior_adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606020008",
            adjustment_type="RED_FLUSH",
            trigger_type="REFUND",
            amount=4000,
            status="DONE",
            external_status="SUCCEEDED",
            is_deleted=False,
        )
        db.add(prior_adjustment)
        db.flush()
        db.add(
            FinanceInvoiceExternalRecord(
                application_id=application.id,
                adjustment_id=prior_adjustment.id,
                operation_type="RED_FLUSH",
                serial_no="KPTZ202606020008",
                request_id="REQ-RED-OLD",
                status="SUCCEEDED",
                request_payload={
                    "details": [
                        {
                            "goodsTotalPrice": "-3773.58",
                            "goodsTotalTax": "-226.42",
                        }
                    ]
                },
            )
        )
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606020009",
            adjustment_type="RED_FLUSH",
            trigger_type="REFUND",
            amount=4800,
            status="PENDING",
            external_status="NOT_SUBMITTED",
            source_snapshot={"itemAmounts": [{"itemId": items[0].id, "amount": 4800}]},
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()
        captured: dict[str, object] = {}

        def fake_fast_red(self, payload, request_id=None):
            captured["payload"] = payload
            return {"success": True, "response": None}

        def fake_query_page(self, payload, request_id=None):
            return {"success": True, "response": {"list": []}}

        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.fast_red_invoice", fake_fast_red)
        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.query_invoice_page", fake_query_page)

        record = execute_auto_red_flush(db, application, adjustment, operator_id=1)

        detail = captured["payload"]["details"][0]
        assert detail["goodsTotalPrice"] == "-4528.31"
        assert detail["goodsTotalTax"] == "-271.69"
        assert record.status == "SUCCEEDED"
    finally:
        db.close()


def test_auto_red_flush_creates_red_application_when_baiwang_fails(monkeypatch) -> None:
    """Verify failed automatic red flush still leaves a negative red invoice application."""
    db = _make_db()
    try:
        application, items = _seed_application(db)
        application.invoice_subject_snapshot = {
            "sellerTaxNo": "913301008888888888",
            "goodsCode": "3070201020000000000",
            "defaultTaxRate": "0.06",
            "normalInvoiceTypeCode": "02",
        }
        adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=application.id,
            adjustment_no="KPTZ202606020010",
            adjustment_type="RED_FLUSH",
            trigger_type="REFUND",
            amount=50,
            status="PENDING",
            external_status="NOT_SUBMITTED",
            source_snapshot={"itemAmounts": [{"itemId": items[0].id, "amount": 50}]},
            is_deleted=False,
        )
        db.add(adjustment)
        db.flush()

        def fake_fast_red(self, payload, request_id=None):
            return {
                "success": False,
                "errorResponse": {
                    "subCode": "A0319",
                    "subMessage": "蓝票剩余税额不足：-271.69",
                },
            }

        monkeypatch.setattr("app.services.baiwang_invoice_client.BaiwangInvoiceClient.fast_red_invoice", fake_fast_red)

        record = execute_auto_red_flush(db, application, adjustment, operator_id=1)

        red_application = (
            db.query(FinanceInvoiceApplication)
            .filter(
                FinanceInvoiceApplication.source_table == "finance_invoice_adjustment_records",
                FinanceInvoiceApplication.source_id == adjustment.id,
                FinanceInvoiceApplication.is_deleted.is_(False),
            )
            .one()
        )
        assert record.status == "FAILED"
        assert red_application.status == "EXCEPTION"
        assert float(red_application.invoice_amount) == -50
        assert red_application.exception_reason == "蓝票剩余税额不足：-271.69"
    finally:
        db.close()


def test_auto_refund_red_flush_keeps_one_adjustment_for_same_invoice(monkeypatch) -> None:
    """Verify refund red-flush groups multiple affected items in one invoice adjustment."""
    db = _make_db()
    try:
        application, items = _seed_application(db)
        application.status = "ISSUED"
        items[0].order_id = 10
        items[1].order_id = 10
        db.commit()
        calls: list[dict[str, object]] = []

        def fake_execute(db_arg, application_arg, adjustment_arg, *, operator_id=None):
            calls.append(
                {
                    "applicationId": application_arg.id,
                    "amount": float(adjustment_arg.amount),
                    "sourceSnapshot": adjustment_arg.source_snapshot,
                    "operatorId": operator_id,
                }
            )

        monkeypatch.setattr("app.services.baiwang_invoice.execute_auto_red_flush", fake_execute)
        from app.services.finance import auto_adjust_invoices_after_refund

        auto_adjust_invoices_after_refund(
            db,
            order_id=10,
            refund_amount=150,
            refund_application_no="TK202606020001",
            operator=type("User", (), {"id": 1})(),
        )

        adjustment_rows = db.query(FinanceInvoiceAdjustmentRecord).all()
        assert len(adjustment_rows) == 1
        assert float(adjustment_rows[0].amount) == 150
        assert adjustment_rows[0].source_snapshot == {
            "itemAmounts": [{"itemId": items[0].id, "amount": 100.0}, {"itemId": items[1].id, "amount": 50.0}]
        }
        assert len(calls) == 1
        assert calls[0]["amount"] == 150
    finally:
        db.close()


def test_baiwang_compensation_job_scans_blocked_targets() -> None:
    """Verify the compensation job records blocked Baiwang targets without guessing missing APIs."""
    db = _make_db()
    try:
        issue_application = FinanceInvoiceApplication(
            application_no="KP202606020002",
            request_id=2,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="李四",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=100,
            issued_amount=0,
            status="EXCEPTION",
            external_status="PROCESSING",
            pdf_status="NOT_REQUESTED",
            is_deleted=False,
        )
        pdf_application = FinanceInvoiceApplication(
            application_no="KP202606020003",
            request_id=3,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="王五",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=100,
            issued_amount=100,
            status="ISSUED",
            external_status="SUCCEEDED",
            pdf_status="PDF_PENDING",
            is_deleted=False,
        )
        red_application = FinanceInvoiceApplication(
            application_no="KP202606020004",
            request_id=4,
            application_mode="SINGLE",
            source_type="C_ORDER",
            invoice_title="赵六",
            title_type="PERSONAL",
            invoice_type="NORMAL",
            invoice_amount=100,
            issued_amount=100,
            status="PENDING_RED_FLUSH",
            external_status="SUCCEEDED",
            pdf_status="PDF_READY",
            is_deleted=False,
        )
        db.add_all([issue_application, pdf_application, red_application])
        db.flush()
        red_adjustment = FinanceInvoiceAdjustmentRecord(
            application_id=red_application.id,
            adjustment_no="KPTZ202606020002",
            adjustment_type="RED_FLUSH",
            trigger_type="REFUND",
            amount=30,
            status="PENDING",
            external_status="PROCESSING",
            is_deleted=False,
        )
        job = ScheduledJob(
            job_code="BAIWANG_INVOICE_COMPENSATION_TEST",
            job_name="百望开票补偿测试",
            category="PAYMENT",
            handler_key="baiwang_invoice_compensation",
            enabled=False,
            batch_size=20,
        )
        db.add_all([red_adjustment, job])
        db.flush()
        run = create_scheduled_job_run(db, job=job, trigger_type="MANUAL", operator_id=1)

        from app.services.scheduled_job_handlers import get_scheduled_job_handler

        handler = get_scheduled_job_handler("baiwang_invoice_compensation")
        assert handler is not None
        result = handler.run(db, job, run, operator_id=1)

        assert result["scannedCount"] == 3
        assert result["blockedCount"] == 3
        assert result["successCount"] == 0
        assert result["snapshot"]["issueResultApplicationIds"] == [issue_application.id]
        assert result["snapshot"]["pdfApplicationIds"] == [pdf_application.id]
        assert result["snapshot"]["redConfirmAdjustmentIds"] == [red_adjustment.id]
        log_row = db.query(ScheduledJobRunLog).filter(ScheduledJobRunLog.run_id == run.id).one()
        assert log_row.stage == "SCAN"
        assert log_row.level == "WARN"
        assert "PDF补拉" in log_row.detail["blockedReasons"][1]
    finally:
        db.close()
