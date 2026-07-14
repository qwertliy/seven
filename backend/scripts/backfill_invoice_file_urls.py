from __future__ import annotations

import argparse
import base64
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.session import SessionLocal
from app.models.business import FinanceInvoiceApplication, FinanceInvoiceExternalRecord
from app.services.invoice_common import _invoice_download_url, _invoice_file_assets
from app.services.invoice_platform_service import sync_invoice_result


INVOICE_FILE_SOURCE_KEYS = {
    "invoiceFileUrl",
    "invoiceImageUrl",
    "invoicePdfFileUrl",
    "invoiceXmlFileUrl",
    "ofdFileUrl",
}

FAPIAOYUN_CALLBACK_FILE_SOURCE_KEYS = {
    "invoiceFileUrl",
    "invoiceImageUrl",
    "invoiceXmlFileUrl",
    "ofdFileUrl",
}


@dataclass
class BackfillItemResult:
    application_id: int
    application_no: str
    status: str
    message: str
    before_file_count: int
    after_file_count: int
    file_types: list[str]


def _file_items(row: FinanceInvoiceApplication) -> list[dict]:
    """Return normalized dict file items saved on one invoice application."""
    return [item for item in (row.invoice_files or []) if isinstance(item, dict)]


def _saved_file_source_keys(row: FinanceInvoiceApplication) -> set[str]:
    """Return known platform file source keys already saved on one application."""
    keys: set[str] = set()
    for item in _file_items(row):
        source_key = str(item.get("sourceKey") or "").strip()
        if source_key:
            keys.add(source_key)
    return keys


def _saved_file_types(row: FinanceInvoiceApplication) -> list[str]:
    """Return human-readable saved file types for report output."""
    labels: list[str] = []
    for item in _file_items(row):
        source_key = str(item.get("sourceKey") or "").strip()
        file_type = str(item.get("type") or "").strip()
        label = source_key or file_type or str(item.get("name") or "").strip()
        if label and label not in labels:
            labels.append(label)
    return labels


def _needs_file_backfill(row: FinanceInvoiceApplication, only_empty: bool) -> bool:
    """Return whether one invoice application should query platform files again."""
    saved_files = _file_items(row)
    if only_empty:
        return not saved_files
    saved_keys = _saved_file_source_keys(row)
    if saved_keys.issuperset(FAPIAOYUN_CALLBACK_FILE_SOURCE_KEYS):
        return False
    return saved_keys.issuperset(INVOICE_FILE_SOURCE_KEYS) is False


def _build_query(
    db: Session,
    *,
    application_ids: Iterable[int] | None,
    application_nos: Iterable[str] | None,
    only_empty: bool,
):
    """Build the scoped historical invoice query for file URL backfill."""
    query = db.query(FinanceInvoiceApplication).filter(
        FinanceInvoiceApplication.is_deleted.is_(False),
        FinanceInvoiceApplication.status == "ISSUED",
        FinanceInvoiceApplication.source_type != "RED_FLUSH",
        FinanceInvoiceApplication.external_serial_no.isnot(None),
        or_(
            FinanceInvoiceApplication.external_platform.is_(None),
            FinanceInvoiceApplication.external_platform == "",
            FinanceInvoiceApplication.external_platform == "FAPIAOYUN",
        ),
    )
    ids = [item for item in (application_ids or []) if item]
    if ids:
        query = query.filter(FinanceInvoiceApplication.id.in_(ids))
    nos = [item.strip() for item in (application_nos or []) if item.strip()]
    if nos:
        query = query.filter(FinanceInvoiceApplication.application_no.in_(nos))
    return query.order_by(FinanceInvoiceApplication.issued_at.desc().nullslast(), FinanceInvoiceApplication.id.desc())


def _decode_json_base64(value: str) -> dict[str, Any]:
    """Decode one plain base64 JSON string from Fapiaoyun callback payload."""
    try:
        text = base64.b64decode(value.encode("utf-8")).decode("utf-8")
        decoded = json.loads(text)
    except Exception:
        return {}
    return decoded if isinstance(decoded, dict) else {}


def _callback_decoded_data(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Return decoded invoice callback data from one stored or exported callback payload."""
    if not isinstance(payload, dict):
        return {}
    decoded = payload.get("decodedData")
    if isinstance(decoded, dict):
        return decoded
    data = payload.get("data")
    if isinstance(data, dict):
        return data
    if isinstance(data, str):
        decoded_data = _decode_json_base64(data.strip())
        if decoded_data:
            return decoded_data
    if any(payload.get(key) for key in FAPIAOYUN_CALLBACK_FILE_SOURCE_KEYS):
        return payload
    return {}


def _callback_payload_matches_row(row: FinanceInvoiceApplication, decoded: dict[str, Any]) -> bool:
    """Return whether one decoded callback payload belongs to the invoice application."""
    row_keys = {str(row.application_no or "").strip(), str(row.external_serial_no or "").strip()}
    row_keys.discard("")
    if not row_keys:
        return False
    payload_keys = {
        str(decoded.get("serialNo") or "").strip(),
        str(decoded.get("applicationNo") or "").strip(),
        str(decoded.get("billNo") or "").strip(),
        str(decoded.get("orderNo") or "").strip(),
    }
    payload_keys.discard("")
    return bool(row_keys.intersection(payload_keys))


def _apply_decoded_callback_payload(row: FinanceInvoiceApplication, decoded: dict[str, Any]) -> bool:
    """Apply invoice file URLs from one decoded callback payload onto one application."""
    invoice_files = _invoice_file_assets(decoded)
    if not invoice_files:
        return False
    row.invoice_files = invoice_files
    row.e_invoice_url = _invoice_download_url(decoded) or row.e_invoice_url
    return True


def _backfill_from_callback_payloads(row: FinanceInvoiceApplication, payloads: list[dict[str, Any]]) -> bool:
    """Backfill one invoice application's files from exported callback payloads if possible."""
    for payload in payloads:
        decoded = _callback_decoded_data(payload)
        if not decoded or not _callback_payload_matches_row(row, decoded):
            continue
        if _apply_decoded_callback_payload(row, decoded):
            return True
    return False


def _backfill_from_stored_callback_payload(db: Session, row: FinanceInvoiceApplication) -> bool:
    """Backfill one invoice application's files from stored callback payload if possible."""
    records = (
        db.query(FinanceInvoiceExternalRecord)
        .filter(
            FinanceInvoiceExternalRecord.application_id == row.id,
            FinanceInvoiceExternalRecord.callback_payload.isnot(None),
        )
        .order_by(FinanceInvoiceExternalRecord.completed_at.desc().nullslast(), FinanceInvoiceExternalRecord.id.desc())
        .limit(10)
        .all()
    )
    for record in records:
        decoded = _callback_decoded_data(record.callback_payload if isinstance(record.callback_payload, dict) else None)
        if not decoded:
            continue
        if _apply_decoded_callback_payload(row, decoded):
            db.add(row)
            return True
    return False


def _load_callback_payload_file(path: str | None) -> list[dict[str, Any]]:
    """Load exported callback payloads from one JSON file."""
    if not path:
        return []
    content = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = content if isinstance(content, list) else [content]
    return [row for row in rows if isinstance(row, dict)]


def _parse_csv_ints(value: str | None) -> list[int]:
    """Parse a comma-separated integer list."""
    if not value:
        return []
    result: list[int] = []
    for item in value.split(","):
        text = item.strip()
        if not text:
            continue
        result.append(int(text))
    return result


def _parse_csv_strings(value: str | None) -> list[str]:
    """Parse a comma-separated string list."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def backfill_invoice_file_urls(
    *,
    dry_run: bool = False,
    limit: int = 100,
    application_ids: Iterable[int] | None = None,
    application_nos: Iterable[str] | None = None,
    only_empty: bool = False,
    callback_payload_file: str | None = None,
) -> dict[str, object]:
    """Backfill historical Fapiaoyun invoice file URLs from callback payloads or platform query."""
    db = SessionLocal()
    results: list[BackfillItemResult] = []
    callback_payloads = _load_callback_payload_file(callback_payload_file)
    scanned = 0
    skipped = 0
    failed = 0
    updated = 0
    no_files = 0
    try:
        query = _build_query(
            db,
            application_ids=application_ids,
            application_nos=application_nos,
            only_empty=only_empty,
        )
        rows = query.limit(limit).all()
        for row in rows:
            scanned += 1
            before_count = len(_file_items(row))
            if not _needs_file_backfill(row, only_empty):
                skipped += 1
                results.append(
                    BackfillItemResult(
                        application_id=row.id,
                        application_no=row.application_no,
                        status="skipped",
                        message="已包含平台文件类型，跳过",
                        before_file_count=before_count,
                        after_file_count=before_count,
                        file_types=_saved_file_types(row),
                    )
                )
                continue
            try:
                source = "callback_payload"
                if callback_payloads and _backfill_from_callback_payloads(row, callback_payloads):
                    db.add(row)
                    source = "callback_payload_file"
                elif not _backfill_from_stored_callback_payload(db, row):
                    source = "platform_query"
                    sync_invoice_result(db, row, operator_id=row.updated_by or row.created_by)
                db.flush()
                after_count = len(_file_items(row))
                after_file_types = _saved_file_types(row)
                if dry_run:
                    db.rollback()
                else:
                    db.commit()
                if after_count > 0:
                    updated += 1
                    item_status = "updated"
                    message = f"已通过{source}回填发票文件"
                else:
                    no_files += 1
                    item_status = "no_files"
                    message = f"{source}未返回可回填的发票文件"
                results.append(
                    BackfillItemResult(
                        application_id=row.id,
                        application_no=row.application_no,
                        status=item_status,
                        message=message,
                        before_file_count=before_count,
                        after_file_count=after_count,
                        file_types=after_file_types,
                    )
                )
            except AppError as exc:
                db.rollback()
                failed += 1
                results.append(
                    BackfillItemResult(
                        application_id=row.id,
                        application_no=row.application_no,
                        status="failed",
                        message=f"{exc.code}: {exc.message}",
                        before_file_count=before_count,
                        after_file_count=before_count,
                        file_types=_saved_file_types(row),
                    )
                )
            except Exception as exc:  # noqa: BLE001 - one-off script must keep processing later rows.
                db.rollback()
                failed += 1
                results.append(
                    BackfillItemResult(
                        application_id=row.id,
                        application_no=row.application_no,
                        status="failed",
                        message=str(exc),
                        before_file_count=before_count,
                        after_file_count=before_count,
                        file_types=_saved_file_types(row),
                    )
                )
        return {
            "dryRun": dry_run,
            "limit": limit,
            "callbackPayloadFile": callback_payload_file,
            "scanned": scanned,
            "updated": updated,
            "skipped": skipped,
            "noFiles": no_files,
            "failed": failed,
            "results": [asdict(item) for item in results],
        }
    finally:
        db.close()


def main() -> None:
    """Run historical invoice file URL backfill."""
    parser = argparse.ArgumentParser(description="Backfill historical invoice file URLs from Fapiaoyun")
    parser.add_argument("--dry-run", action="store_true", help="Preview without committing database changes")
    parser.add_argument("--limit", type=int, default=100, help="Maximum invoice applications to scan")
    parser.add_argument("--ids", help="Comma-separated invoice application IDs")
    parser.add_argument("--application-nos", help="Comma-separated invoice application numbers")
    parser.add_argument("--only-empty", action="store_true", help="Only process rows whose invoiceFiles is empty")
    parser.add_argument("--callback-payload-file", help="JSON file exported from Fapiaoyun callback payload")
    args = parser.parse_args()
    result = backfill_invoice_file_urls(
        dry_run=args.dry_run,
        limit=args.limit,
        application_ids=_parse_csv_ints(args.ids),
        application_nos=_parse_csv_strings(args.application_nos),
        only_empty=args.only_empty,
        callback_payload_file=args.callback_payload_file,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
