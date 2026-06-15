from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime

from app.db.session import SessionLocal
from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance
from app.models.business import CContract, COrder
from app.services.approval_engine import (
    _create_action_log,
    _finish_contract_instance,
    _generate_instance_no,
    _get_start_node,
    _next_runtime_steps,
    _notify_pending_approval_tasks,
    _now_iso,
    _build_c_contract_snapshot,
    _build_c_contract_variables,
    validate_approval_dsl,
)
from app.models.auth import UnifiedUser


DEFAULT_ORDER_NO = "CO202606110017"


def backfill_c_contract_approval_instance(order_no: str = DEFAULT_ORDER_NO, dry_run: bool = False) -> dict[str, object]:
    """Backfill a missing C-end contract approval instance for one deal order."""
    db = SessionLocal()
    try:
        order = (
            db.query(COrder)
            .filter(COrder.order_no == order_no, COrder.is_deleted.is_(False))
            .first()
        )
        if order is None:
            return {"status": "not_found", "orderNo": order_no}
        contract = (
            db.query(CContract)
            .filter(CContract.order_id == order.id, CContract.is_deleted.is_(False))
            .first()
        )
        if contract is None:
            return {"status": "no_contract", "orderNo": order_no, "orderId": order.id}
        existing = (
            db.query(ApprovalInstance)
            .filter(
                ApprovalInstance.biz_type == "crm_c_contract",
                ApprovalInstance.biz_id == contract.id,
                ApprovalInstance.is_deleted.is_(False),
            )
            .order_by(ApprovalInstance.id.desc())
            .first()
        )
        if existing is not None:
            return {
                "status": "already_exists",
                "orderNo": order_no,
                "orderId": order.id,
                "contractId": contract.id,
                "instanceId": existing.id,
            }

        definition = (
            db.query(ApprovalDefinition)
            .filter(
                ApprovalDefinition.biz_type == "crm_c_contract",
                ApprovalDefinition.status == "ACTIVE",
                ApprovalDefinition.is_deleted.is_(False),
            )
            .order_by(ApprovalDefinition.id.asc())
            .first()
        )
        if definition is None or definition.current_version_id is None:
            return {"status": "no_definition", "orderNo": order_no, "contractId": contract.id}

        version = (
            db.query(ApprovalDefinitionVersion)
            .filter(
                ApprovalDefinitionVersion.id == definition.current_version_id,
                ApprovalDefinitionVersion.is_deleted.is_(False),
            )
            .first()
        )
        if version is None:
            return {"status": "no_version", "orderNo": order_no, "contractId": contract.id}
        dsl_json = version.dsl_json
        validate_approval_dsl(dsl_json)

        operator = (
            db.query(UnifiedUser)
            .filter(UnifiedUser.id == (contract.created_by or order.created_by or 1))
            .first()
        )
        if operator is None:
            operator = db.query(UnifiedUser).filter(UnifiedUser.id == 1).first()
        if operator is None:
            return {"status": "no_operator", "orderNo": order_no, "contractId": contract.id}

        instance = ApprovalInstance(
            instance_no=_generate_instance_no(db),
            definition_id=definition.id,
            version_id=definition.current_version_id,
            biz_type="crm_c_contract",
            biz_id=contract.id,
            biz_code=contract.contract_no,
            title=f"C端合同审批 - {contract.contract_no}",
            status="RUNNING",
            applicant_id=operator.id,
            applicant_department_id=operator.department_id,
            submit_source="AUTO",
            snapshot_json=_build_c_contract_snapshot(db, contract, operator),
            variables_json=_build_c_contract_variables(contract, operator),
            latest_action="AUTO_SUBMIT",
            latest_action_at=_now_iso(),
            feishu_approval_code=definition.feishu_approval_code,
            submitted_at=_now_iso(),
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(instance)
        db.flush()
        start_node = _get_start_node(dsl_json)
        runtime = _next_runtime_steps(
            db=db,
            instance=instance,
            version=version,
            current_node_key=start_node["key"],
            applicant=operator,
            operator=operator,
        )
        _create_action_log(
            db,
            instance.id,
            "AUTO_SUBMIT",
            operator.id,
            operator.real_name,
            None,
            "RUNNING",
            "历史订单补发C端合同审批实例",
            extra_json={"orderNo": order.order_no, "contractNo": contract.contract_no},
        )
        if runtime["finished"]:
            _finish_contract_instance(db, instance, "APPROVED", operator)
        else:
            contract.status = "PENDING_REVIEW"
            contract.updated_by = operator.id
            db.add(contract)
            _notify_pending_approval_tasks(db, instance=instance, applicant=operator, operator_id=operator.id)
        if dry_run:
            db.rollback()
        else:
            db.commit()
        return {
            "status": "created",
            "orderNo": order_no,
            "orderId": order.id,
            "contractId": contract.id,
            "instanceId": instance.id,
            "instanceStatus": instance.status,
        }
    finally:
        db.close()


def main() -> None:
    """Run the contract approval backfill script."""
    parser = argparse.ArgumentParser(description="Backfill missing C-end contract approval instances")
    parser.add_argument("--order-no", default=DEFAULT_ORDER_NO, help="Target order number")
    parser.add_argument("--dry-run", action="store_true", help="Preview without committing")
    args = parser.parse_args()
    print(json.dumps(backfill_c_contract_approval_instance(args.order_no, dry_run=args.dry_run), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
