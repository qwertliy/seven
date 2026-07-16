from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.session import SessionLocal
from app.models.approval import ApprovalActionLog, ApprovalInstance, ApprovalTask
from app.models.auth import UnifiedUser
from app.models.business import (
    CContract,
    COrder,
    COrderProductChangeApplication,
    COrderRefundApplication,
    COrderStudentReplacementApplication,
    Contract,
    FinanceAppraisalFeeApplication,
    FinanceInvoiceApprovalRequest,
    FinanceRebateApplication,
    FinanceSupplierExpenseApplication,
    StudentChangeApplication,
    SystemOrderChannelChangeRequest,
)
from app.services.feishu_approval import sync_feishu_approval_instance_after_commit


DEFAULT_STATUSES = {"RUNNING", "APPROVED", "REJECTED", "CANCELED", "TERMINATED", "SYNC_FAILED"}
FINAL_STATUSES = {"APPROVED", "REJECTED", "CANCELED", "TERMINATED"}

BIZ_MODEL_MAP = {
    "crm_contract": Contract,
    "crm_c_contract": CContract,
    "crm_c_free_service": COrder,
    "crm_c_service_first": COrder,
    "crm_c_order_low_price": COrder,
    "crm_c_order_fund_ledger": COrder,
    "finance_invoice": FinanceInvoiceApprovalRequest,
    "finance_refund": COrderRefundApplication,
    "finance_rebate": FinanceRebateApplication,
    "finance_supplier_expense": FinanceSupplierExpenseApplication,
    "finance_appraisal_fee": FinanceAppraisalFeeApplication,
    "system_order_channel": SystemOrderChannelChangeRequest,
    "crm_c_order_product_change": COrderProductChangeApplication,
    "crm_c_order_student_replacement": COrderStudentReplacementApplication,
    "education_student_basic_change": StudentChangeApplication,
    "education_student_replacement": StudentChangeApplication,
}


def _now_iso() -> str:
    """Return the current UTC timestamp string."""
    return datetime.now(UTC).isoformat()


def _parse_csv_values(values: list[str] | None) -> list[str]:
    """Expand repeated comma-separated CLI values into a normalized list."""
    result: list[str] = []
    for value in values or []:
        for item in str(value).split(","):
            normalized = item.strip()
            if normalized:
                result.append(normalized)
    return list(dict.fromkeys(result))


def _instance_query(db: Session, args: argparse.Namespace):
    """Build the approval instance query for Feishu resync candidates."""
    query = db.query(ApprovalInstance)
    if not args.include_deleted_instance:
        query = query.filter(ApprovalInstance.is_deleted.is_(False))

    ids = [int(item) for item in _parse_csv_values(args.ids)]
    if ids:
        query = query.filter(ApprovalInstance.id.in_(ids))

    instance_nos = _parse_csv_values(args.instance_no)
    if instance_nos:
        query = query.filter(ApprovalInstance.instance_no.in_(instance_nos))

    biz_types = _parse_csv_values(args.biz_type)
    if biz_types:
        query = query.filter(ApprovalInstance.biz_type.in_(biz_types))

    statuses = _parse_csv_values(args.status)
    if statuses:
        query = query.filter(ApprovalInstance.status.in_([item.upper() for item in statuses]))
    elif not args.cleanup_orphan:
        query = query.filter(ApprovalInstance.status.in_(sorted(DEFAULT_STATUSES)))

    if args.only_missing_code:
        query = query.filter(ApprovalInstance.feishu_instance_code.is_(None))
    if args.only_failed:
        query = query.filter(ApprovalInstance.status == "SYNC_FAILED")
    if args.only_running:
        query = query.filter(ApprovalInstance.status == "RUNNING")
    if args.has_feishu_code:
        query = query.filter(ApprovalInstance.feishu_approval_code.isnot(None))

    return query.order_by(ApprovalInstance.id.asc()).limit(args.limit)


def _business_row_exists(db: Session, instance: ApprovalInstance) -> bool | None:
    """Return whether the business row backing one approval instance still exists."""
    model = BIZ_MODEL_MAP.get(instance.biz_type)
    if model is None:
        return None
    query = db.query(model).filter(model.id == instance.biz_id)
    if hasattr(model, "is_deleted"):
        query = query.filter(model.is_deleted.is_(False))
    return query.first() is not None


def _mark_instance_terminated(db: Session, instance: ApprovalInstance, reason: str, operator_id: int) -> None:
    """Mark one local approval instance as terminated before syncing deletion to Feishu."""
    before_status = instance.status
    now = _now_iso()
    instance.status = "TERMINATED"
    instance.latest_action = "TERMINATE"
    instance.latest_action_at = now
    instance.finished_at = now
    instance.updated_by = operator_id
    db.add(instance)
    (
        db.query(ApprovalTask)
        .filter(
            ApprovalTask.instance_id == instance.id,
            ApprovalTask.status == "PENDING",
            ApprovalTask.is_deleted.is_(False),
        )
        .update(
            {
                "status": "CANCELED",
                "action_comment": reason,
                "acted_at": now,
                "updated_by": operator_id,
            },
            synchronize_session=False,
        )
    )
    db.add(
        ApprovalActionLog(
            instance_id=instance.id,
            task_id=None,
            action="TERMINATE",
            operator_id=operator_id,
            operator_name="系统补偿脚本",
            from_status=before_status,
            to_status="TERMINATED",
            comment=reason,
            extra_json={"source": "resync_feishu_approval_instances"},
            created_by=operator_id,
            updated_by=operator_id,
        )
    )


def _can_sync_instance(instance: ApprovalInstance) -> tuple[bool, str | None]:
    """Return whether one approval instance has enough local data to sync to Feishu."""
    if not instance.feishu_approval_code:
        return False, "missing_feishu_approval_code"
    if not instance.applicant_id:
        return False, "missing_applicant_id"
    return True, None


def _serialize_result(result: dict[str, Any]) -> str:
    """Serialize one result row for CLI output."""
    return json.dumps(result, ensure_ascii=False, default=str)


def _process_instance(db: Session, instance: ApprovalInstance, args: argparse.Namespace) -> dict[str, Any]:
    """Process one approval instance for dry-run, resync, or cleanup."""
    business_exists = _business_row_exists(db, instance)
    cleanup_target = bool(args.cleanup_orphan and business_exists is False)
    can_sync, skip_reason = _can_sync_instance(instance)
    result: dict[str, Any] = {
        "instanceId": instance.id,
        "instanceNo": instance.instance_no,
        "bizType": instance.biz_type,
        "bizId": instance.biz_id,
        "status": instance.status,
        "feishuApprovalCode": instance.feishu_approval_code,
        "feishuInstanceCode": instance.feishu_instance_code,
        "businessExists": business_exists,
        "cleanupTarget": cleanup_target,
    }

    if args.cleanup_orphan and not cleanup_target:
        result["statusText"] = "skipped"
        result["reason"] = "business_exists_or_unknown"
        return result
    if not can_sync:
        result["statusText"] = "skipped"
        result["reason"] = skip_reason
        return result
    if args.dry_run or not args.execute:
        result["statusText"] = "dry_run"
        result["plannedAction"] = "cleanup_terminate_and_sync" if cleanup_target else "resync"
        return result

    try:
        if cleanup_target:
            _mark_instance_terminated(
                db,
                instance,
                args.cleanup_reason,
                operator_id=args.operator_id,
            )
            db.commit()
        sync_result = sync_feishu_approval_instance_after_commit(
            db,
            instance_id=instance.id,
            source="cleanup_orphan" if cleanup_target else "manual_resync",
            raise_on_error=False,
            include_deleted_instance=args.include_deleted_instance,
        )
        result["statusText"] = "success"
        result["syncResult"] = sync_result
    except Exception as exc:
        db.rollback()
        result["statusText"] = "failed"
        result["error"] = str(exc)
        if isinstance(exc, AppError):
            result["details"] = exc.details
    return result


def run(args: argparse.Namespace) -> dict[str, Any]:
    """Run the Feishu approval instance resync script."""
    if args.execute and args.dry_run:
        raise SystemExit("--execute 和 --dry-run 不能同时使用")
    if not args.execute:
        args.dry_run = True

    db = SessionLocal()
    try:
        rows = _instance_query(db, args).all()
        results = [_process_instance(db, row, args) for row in rows]
        summary = {
            "mode": "execute" if args.execute else "dry_run",
            "cleanupOrphan": args.cleanup_orphan,
            "total": len(results),
            "success": sum(1 for item in results if item.get("statusText") == "success"),
            "dryRun": sum(1 for item in results if item.get("statusText") == "dry_run"),
            "skipped": sum(1 for item in results if item.get("statusText") == "skipped"),
            "failed": sum(1 for item in results if item.get("statusText") == "failed"),
        }
        for item in results:
            print(_serialize_result(item))
        print(_serialize_result({"summary": summary}))
        return summary
    finally:
        db.close()


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Resync or cleanup Feishu external approval instances")
    parser.add_argument("--execute", action="store_true", help="真正执行同步/清理；不传时默认 dry-run")
    parser.add_argument("--dry-run", action="store_true", help="只输出候选和计划动作")
    parser.add_argument("--cleanup-orphan", action="store_true", help="只处理业务对象已不存在的飞书残留审批")
    parser.add_argument("--cleanup-reason", default="本地业务数据已删除，补偿清理飞书审批待办", help="清理残留时写入的终止原因")
    parser.add_argument("--include-deleted-instance", action="store_true", help="包含本地已软删的审批实例")
    parser.add_argument("--only-missing-code", action="store_true", help="只处理 feishu_instance_code 为空的审批")
    parser.add_argument("--only-failed", action="store_true", help="只处理状态为 SYNC_FAILED 的审批")
    parser.add_argument("--only-running", action="store_true", help="只处理状态为 RUNNING 的审批")
    parser.add_argument("--has-feishu-code", action="store_true", default=True, help="只处理已有飞书审批定义编码的审批")
    parser.add_argument("--biz-type", action="append", help="审批业务类型，可重复或逗号分隔")
    parser.add_argument("--status", action="append", help="审批状态，可重复或逗号分隔")
    parser.add_argument("--ids", action="append", help="审批实例 ID，可重复或逗号分隔")
    parser.add_argument("--instance-no", action="append", help="审批编号，可重复或逗号分隔")
    parser.add_argument("--operator-id", type=int, default=1, help="清理残留时写入的操作人 ID")
    parser.add_argument("--limit", type=int, default=100, help="最多处理数量")
    return parser.parse_args()


if __name__ == "__main__":
    run(parse_args())
