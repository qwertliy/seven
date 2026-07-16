from __future__ import annotations

from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import false, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.approval import (
    ApprovalActionLog,
    ApprovalCcRecord,
    ApprovalDefinition,
    ApprovalDefinitionVersion,
    ApprovalInstance,
    ApprovalSyncLog,
    ApprovalTask,
    ApprovalTrigger,
)
from app.models.auth import UnifiedDepartment, UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.business import CContract, COrder, COrderFeeItem, COrderProductChangeApplication, COrderRefundApplication, COrderSkuItem, CPaymentOrder, Contract, ContractEntity, ContractProduct, Customer, EnterpriseCustomer, FinanceAppraisalFeeApplicationItem, FinanceFundLedger, Notification, Project, Student, SystemOrderChannel
from app.services.feishu_approval import (
    find_feishu_user_id,
    find_local_user_by_feishu_identity,
    is_feishu_approval_sync_enabled as is_feishu_approval_enabled,
    sync_feishu_approval_definition,
    sync_feishu_approval_instance,
    sync_feishu_approval_task_action,
    update_feishu_approval_instance_status,
)
from app.services.data_scope import resolve_data_scope, resolve_operation_data_scope
from app.services.c_order_events import order_status_snapshot, record_c_order_event
from app.services.notifications import create_notification, send_feishu_notification


APPROVAL_DEFINITION_STATUSES = {"DRAFT", "ACTIVE", "INACTIVE"}
APPROVAL_VERSION_STATUSES = {"DRAFT", "PUBLISHED", "DISABLED"}
APPROVAL_INSTANCE_STATUSES = {"RUNNING", "APPROVED", "REJECTED", "CANCELED", "TERMINATED", "SYNC_FAILED"}
APPROVAL_TASK_STATUSES = {"PENDING", "APPROVED", "REJECTED", "TRANSFERRED", "CANCELED", "SKIPPED"}
APPROVAL_TRIGGER_TYPES = {"MANUAL", "ON_CREATE", "ON_UPDATE", "ON_STATUS_CHANGE", "ON_ACTION"}
APPROVAL_ACTIONS = {
    "SUBMIT",
    "AUTO_SUBMIT",
    "AUTO_APPROVE",
    "APPROVE",
    "REJECT",
    "TRANSFER",
    "CANCEL",
    "SYNC_FEISHU",
    "SYNC_FEISHU_FAILED",
}
APPROVAL_ACTION_LABELS = {
    "SUBMIT": "提交审批",
    "AUTO_SUBMIT": "自动提交审批",
    "AUTO_APPROVE": "自动通过",
    "APPROVE": "审批通过",
    "REJECT": "审批驳回",
    "TRANSFER": "审批转交",
    "CANCEL": "撤回审批",
    "SYNC_FEISHU": "同步飞书",
    "SYNC_FEISHU_FAILED": "同步飞书失败",
}
APPROVAL_SUBMIT_SOURCE_LABELS = {
    "AUTO": "自动提交",
    "MANUAL": "手动提交",
}
APPROVAL_TRIGGER_TYPE_LABELS = {
    "MANUAL": "手动触发",
    "ON_CREATE": "创建时触发",
    "ON_UPDATE": "更新时触发",
    "ON_STATUS_CHANGE": "状态变更触发",
    "ON_ACTION": "操作触发",
}

APPROVAL_BIZ_TYPE_LABELS = {
    "crm_contract": "合同审批",
    "crm_c_contract": "C端合同审批",
    "finance_refund": "退费审批",
    "finance_rebate": "返费审批",
    "finance_supplier_expense": "供应商支出审批",
    "finance_appraisal_fee": "鉴定费支出审批",
    "finance_invoice": "开票审批",
    "system_order_channel": "渠道审核",
    "crm_c_order_low_price": "成交低价审批",
    "crm_c_free_service": "免费服务审批",
    "crm_c_service_first": "先服务后收费审批",
    "crm_c_order_fund_ledger": "订单流水确认审批",
    "crm_c_order_product_change": "产品变更审批",
    "crm_c_order_student_replacement": "订单换人审批",
    "education_student_basic_change": "学员基础信息变更审批",
    "education_student_replacement": "学员换人审批",
    "finance_expense": "费用审批",
}
APPROVAL_TASK_NOTIFICATION_BIZ_TYPE = "approval_task"
APPROVAL_INSTANCE_VIEW_DATA_SCOPE_MODULE = "approval:instance:view"
APPROVAL_INSTANCE_LEGACY_DATA_SCOPE_MODULE = "approval:instance"
CHANNEL_TYPE_LABELS = {
    "PRIVATE_ENTERPRISE": "私企",
    "STATE_OWNED_ENTERPRISE": "国企",
    "SOCIAL_ORGANIZATION": "社会组织",
    "INDIVIDUAL": "个人",
    "B_CONTRACT": "B端合同",
    "SPECIAL": "特殊渠道",
}


def _now_iso() -> str:
    """Return the current UTC timestamp string."""
    return datetime.now(UTC).isoformat()


def _approval_action_label(action: str | None) -> str | None:
    """Return the Chinese label for one approval action code."""
    if not action:
        return None
    return APPROVAL_ACTION_LABELS.get(action, action)


def _approval_submit_source_label(submit_source: str | None) -> str | None:
    """Return the Chinese label for one approval submit source code."""
    if not submit_source:
        return None
    return APPROVAL_SUBMIT_SOURCE_LABELS.get(submit_source, submit_source)


def _approval_trigger_type_label(trigger_type: str | None) -> str | None:
    """Return the Chinese label for one approval trigger type code."""
    if not trigger_type:
        return None
    return APPROVAL_TRIGGER_TYPE_LABELS.get(trigger_type, trigger_type)


def _serialize_approval_log_extra_json(extra_json: Any) -> Any:
    """Add display labels to approval log extension fields without removing raw codes."""
    if not isinstance(extra_json, dict):
        return extra_json
    result = dict(extra_json)
    submit_source = result.get("submitSource") or result.get("submit_source")
    trigger_type = result.get("triggerType") or result.get("trigger_type")
    if submit_source is not None:
        result["submitSourceLabel"] = _approval_submit_source_label(str(submit_source))
    if trigger_type is not None:
        result["triggerTypeLabel"] = _approval_trigger_type_label(str(trigger_type))
    return result


def _normalize_text(value: str | None) -> str | None:
    """Trim text and convert blanks into None."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _refund_subject_name(order: COrder | None) -> str | None:
    """Resolve the payment or receipt subject for one refund approval."""
    if order is None:
        return None
    receipt_snapshot = order.receipt_account_snapshot if isinstance(order.receipt_account_snapshot, dict) else {}
    return _normalize_text(order.payment_business_subject_name) or _normalize_text(
        receipt_snapshot.get("businessSubjectName") or receipt_snapshot.get("business_subject_name")
    )


def _get_approval_biz_type_label(biz_type: str | None) -> str:
    """Return one human-readable label for approval business type."""
    normalized = str(biz_type or "").strip()
    return APPROVAL_BIZ_TYPE_LABELS.get(normalized, normalized or "-")


def _apply_approval_instance_data_scope(
    query: Any,
    db: Session,
    current_user: UnifiedUser | None,
    module: str = APPROVAL_INSTANCE_VIEW_DATA_SCOPE_MODULE,
) -> Any:
    """Apply role data permission to approval instance queries."""
    if current_user is None:
        return query
    task_for_user = (
        db.query(ApprovalTask.id)
        .filter(
            ApprovalTask.instance_id == ApprovalInstance.id,
            ApprovalTask.assignee_id == current_user.id,
            ApprovalTask.is_deleted.is_(False),
        )
        .exists()
    )
    cc_for_user = (
        db.query(ApprovalCcRecord.id)
        .filter(
            ApprovalCcRecord.instance_id == ApprovalInstance.id,
            ApprovalCcRecord.user_id == current_user.id,
            ApprovalCcRecord.is_deleted.is_(False),
        )
        .exists()
    )
    if module == APPROVAL_INSTANCE_VIEW_DATA_SCOPE_MODULE:
        scope = resolve_operation_data_scope(
            db,
            current_user,
            APPROVAL_INSTANCE_VIEW_DATA_SCOPE_MODULE,
            APPROVAL_INSTANCE_LEGACY_DATA_SCOPE_MODULE,
        )
    else:
        scope = resolve_data_scope(db, current_user, module)
    scope_type = scope.get("type")
    if scope_type == "ALL":
        return query
    if scope_type == "NONE":
        return query.filter(false())
    if scope_type == "SELF":
        return query.filter(or_(ApprovalInstance.applicant_id == current_user.id, task_for_user, cc_for_user))
    if scope_type in {"DEPT", "DEPT_AND_CHILD", "CUSTOM"}:
        dept_ids = scope.get("deptIds") or []
        if not dept_ids:
            return query.filter(false())
        task_in_dept = (
            db.query(ApprovalTask.id)
            .join(UnifiedUser, UnifiedUser.id == ApprovalTask.assignee_id)
            .filter(
                ApprovalTask.instance_id == ApprovalInstance.id,
                ApprovalTask.is_deleted.is_(False),
                UnifiedUser.department_id.in_(dept_ids),
                UnifiedUser.is_deleted.is_(False),
            )
            .exists()
        )
        cc_in_dept = (
            db.query(ApprovalCcRecord.id)
            .join(UnifiedUser, UnifiedUser.id == ApprovalCcRecord.user_id)
            .filter(
                ApprovalCcRecord.instance_id == ApprovalInstance.id,
                ApprovalCcRecord.is_deleted.is_(False),
                UnifiedUser.department_id.in_(dept_ids),
                UnifiedUser.is_deleted.is_(False),
            )
            .exists()
        )
        return query.filter(or_(ApprovalInstance.applicant_department_id.in_(dept_ids), task_in_dept, cc_in_dept))
    return query.filter(ApprovalInstance.applicant_id == current_user.id)


def _assert_approval_instance_visible(db: Session, instance_id: int, current_user: UnifiedUser | None) -> None:
    """Raise when the current user cannot view one approval instance."""
    if current_user is None:
        return
    instance_query = db.query(ApprovalInstance.id).filter(
        ApprovalInstance.id == instance_id,
        ApprovalInstance.is_deleted.is_(False),
    )
    visible = _apply_approval_instance_data_scope(
        instance_query,
        db,
        current_user,
        module=APPROVAL_INSTANCE_VIEW_DATA_SCOPE_MODULE,
    ).first()
    if visible is not None:
        return
    raise AppError("APPROVAL-INSTANCE-403", "无权查看该审批实例", 403)


def _validate_condition_item(item: dict[str, Any], path: str) -> None:
    """Validate one condition item."""
    field = item.get("field")
    operator = item.get("operator")
    if not field or not isinstance(field, str):
        raise AppError("APPROVAL-DSL-ITEM-001", f"{path} 缺少合法 field", 400)
    if operator not in {
        "EQ",
        "NE",
        "GT",
        "GTE",
        "LT",
        "LTE",
        "IN",
        "NOT_IN",
        "CONTAINS",
        "NOT_CONTAINS",
        "IS_TRUE",
        "IS_FALSE",
    }:
        raise AppError("APPROVAL-DSL-ITEM-002", f"{path} operator 不合法", 400)


def _validate_condition_group(group: dict[str, Any], path: str) -> None:
    """Validate one condition group recursively."""
    logic = group.get("logic")
    items = group.get("items", [])
    if logic not in {"AND", "OR"}:
        raise AppError("APPROVAL-DSL-COND-001", f"{path} logic 不合法", 400)
    if not isinstance(items, list) or not items:
        raise AppError("APPROVAL-DSL-COND-002", f"{path} items 不可为空", 400)
    for index, item in enumerate(items):
        item_path = f"{path}.items[{index}]"
        if "logic" in item:
            _validate_condition_group(item, item_path)
            continue
        _validate_condition_item(item, item_path)


def validate_approval_dsl(dsl_json: dict[str, Any]) -> None:
    """Validate one approval DSL payload before saving or publishing."""
    if not isinstance(dsl_json, dict):
        raise AppError("APPROVAL-DSL-001", "流程 DSL 必须为对象", 400)
    nodes = dsl_json.get("nodes", [])
    edges = dsl_json.get("edges", [])
    if not isinstance(nodes, list) or not nodes:
        raise AppError("APPROVAL-DSL-002", "流程节点不可为空", 400)
    if not isinstance(edges, list):
        raise AppError("APPROVAL-DSL-003", "流程连线格式不正确", 400)

    node_keys: set[str] = set()
    start_count = 0
    end_count = 0
    for index, node in enumerate(nodes):
        node_type = node.get("type")
        node_key = node.get("key")
        if not node_key or not isinstance(node_key, str):
            raise AppError("APPROVAL-DSL-004", f"nodes[{index}] 缺少 key", 400)
        if node_key in node_keys:
            raise AppError("APPROVAL-DSL-005", f"节点 key 重复: {node_key}", 400)
        node_keys.add(node_key)
        if node_type not in {"start", "approval", "condition", "parallel", "cc", "end"}:
            raise AppError("APPROVAL-DSL-006", f"节点类型不支持: {node_type}", 400)
        if node_type == "start":
            start_count += 1
        if node_type == "end":
            end_count += 1
        if node_type == "approval":
            assignee_rule = node.get("assigneeRule")
            if not isinstance(assignee_rule, dict) or assignee_rule.get("type") is None:
                raise AppError("APPROVAL-DSL-007", f"审批节点 {node_key} 缺少审批人规则", 400)
        if node_type == "condition":
            branches = node.get("branches", [])
            if not isinstance(branches, list) or not branches:
                raise AppError("APPROVAL-DSL-008", f"条件节点 {node_key} 缺少分支", 400)
            has_default = False
            for branch_index, branch in enumerate(branches):
                target_node_key = branch.get("targetNodeKey")
                if not target_node_key or not isinstance(target_node_key, str):
                    raise AppError(
                        "APPROVAL-DSL-009",
                        f"条件节点 {node_key} 分支 {branch_index} 缺少目标节点",
                        400,
                    )
                if branch.get("isDefault"):
                    has_default = True
                elif isinstance(branch.get("conditionGroup"), dict):
                    _validate_condition_group(
                        branch["conditionGroup"],
                        f"nodes[{index}].branches[{branch_index}].conditionGroup",
                    )
            if not has_default:
                raise AppError("APPROVAL-DSL-010", f"条件节点 {node_key} 必须存在默认分支", 400)

    if start_count != 1:
        raise AppError("APPROVAL-DSL-011", "流程必须且只能有一个开始节点", 400)
    if end_count < 1:
        raise AppError("APPROVAL-DSL-012", "流程至少需要一个结束节点", 400)

    for index, edge in enumerate(edges):
        source = edge.get("source")
        target = edge.get("target")
        if source not in node_keys or target not in node_keys:
            raise AppError("APPROVAL-DSL-013", f"edges[{index}] 存在无效节点引用", 400)


def _normalize_approval_dsl(dsl_json: dict[str, Any]) -> dict[str, Any]:
    """Normalize designer DSL into a runtime-safe graph."""
    if not isinstance(dsl_json, dict):
        return dsl_json
    normalized = deepcopy(dsl_json)
    nodes = normalized.get("nodes", [])
    edges = normalized.get("edges", [])
    if not isinstance(nodes, list) or not isinstance(edges, list):
        return normalized

    node_keys = {str(node.get("key")) for node in nodes if isinstance(node, dict) and node.get("key")}
    edge_pairs = {
        (str(edge.get("source")), str(edge.get("target")))
        for edge in edges
        if isinstance(edge, dict) and edge.get("source") and edge.get("target")
    }
    edge_targets_by_source: dict[str, list[str]] = {}
    for source, target in edge_pairs:
        edge_targets_by_source.setdefault(source, []).append(target)

    for node in nodes:
        if not isinstance(node, dict) or node.get("type") != "condition":
            continue
        node_key = str(node.get("key") or "")
        branches = node.get("branches", [])
        if not node_key or not isinstance(branches, list):
            continue
        direct_targets = edge_targets_by_source.get(node_key, [])
        concrete_branch_targets = {
            str(branch.get("targetNodeKey"))
            for branch in branches
            if isinstance(branch, dict) and str(branch.get("targetNodeKey") or "") in node_keys
        }
        fallback_targets = [target for target in direct_targets if target not in concrete_branch_targets]
        for branch in branches:
            if not isinstance(branch, dict):
                continue
            target_node_key = str(branch.get("targetNodeKey") or "").strip()
            if target_node_key not in node_keys and fallback_targets:
                target_node_key = fallback_targets[0]
                branch["targetNodeKey"] = target_node_key
            if target_node_key in node_keys and (node_key, target_node_key) not in edge_pairs:
                edges.append({"source": node_key, "target": target_node_key})
                edge_pairs.add((node_key, target_node_key))
                edge_targets_by_source.setdefault(node_key, []).append(target_node_key)
    return normalized


def _evaluate_condition_item(item: dict[str, Any], variables: dict[str, Any]) -> bool:
    """Evaluate one condition item against runtime variables."""
    field = item.get("field")
    operator = item.get("operator")
    current = variables.get(field)
    expected = item.get("value")
    if operator == "EQ":
        return current == expected
    if operator == "NE":
        return current != expected
    if operator == "GT":
        return current is not None and current > expected
    if operator == "GTE":
        return current is not None and current >= expected
    if operator == "LT":
        return current is not None and current < expected
    if operator == "LTE":
        return current is not None and current <= expected
    if operator == "IN":
        return current in (expected or [])
    if operator == "NOT_IN":
        return current not in (expected or [])
    if operator == "CONTAINS":
        if isinstance(current, list):
            return expected in current
        if isinstance(current, str):
            return str(expected) in current
        return False
    if operator == "NOT_CONTAINS":
        if isinstance(current, list):
            return expected not in current
        if isinstance(current, str):
            return str(expected) not in current
        return True
    if operator == "IS_TRUE":
        return bool(current) is True
    if operator == "IS_FALSE":
        return bool(current) is False
    return False


def _evaluate_condition_group(group: dict[str, Any], variables: dict[str, Any]) -> bool:
    """Evaluate nested condition groups."""
    logic = group.get("logic", "AND")
    results: list[bool] = []
    for item in group.get("items", []):
        if "logic" in item:
            results.append(_evaluate_condition_group(item, variables))
            continue
        results.append(_evaluate_condition_item(item, variables))
    if logic == "OR":
        return any(results)
    return all(results)


def _generate_instance_no(db: Session) -> str:
    """Generate one readable approval instance number."""
    prefix = datetime.now(UTC).strftime("AP%Y%m%d")
    latest_no = db.query(ApprovalInstance.instance_no).filter(ApprovalInstance.instance_no.like(f"{prefix}%")).order_by(ApprovalInstance.instance_no.desc()).first()
    if latest_no and latest_no[0]:
        suffix = str(latest_no[0])[-4:]
        if suffix.isdigit():
            return f"{prefix}{int(suffix) + 1:04d}"
    return f"{prefix}0001"


def _get_latest_biz_approval_instance(
    db: Session,
    *,
    biz_type: str,
    biz_id: int,
) -> ApprovalInstance | None:
    """Return the latest approval instance for one business record."""
    return (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.biz_type == biz_type,
            ApprovalInstance.biz_id == biz_id,
            ApprovalInstance.is_deleted.is_(False),
        )
        .order_by(ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .first()
    )


def _node_map(dsl_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Index nodes by key."""
    return {node["key"]: node for node in dsl_json.get("nodes", [])}


def _edge_targets(dsl_json: dict[str, Any], source_key: str) -> list[str]:
    """Return next node keys by source key."""
    return [edge["target"] for edge in dsl_json.get("edges", []) if edge.get("source") == source_key]


def _get_start_node(dsl_json: dict[str, Any]) -> dict[str, Any]:
    """Return the unique start node."""
    for node in dsl_json.get("nodes", []):
        if node.get("type") == "start":
            return node
    raise AppError("APPROVAL-DSL-014", "未找到开始节点", 400)


def _resolve_role_user_ids(db: Session, role_codes: list[str]) -> list[int]:
    """Resolve active users by role codes."""
    if not role_codes:
        return []
    role_ids = [
        row[0]
        for row in db.query(UnifiedRole.id)
        .filter(
            UnifiedRole.code.in_(role_codes),
            UnifiedRole.is_deleted.is_(False),
            UnifiedRole.status == "ACTIVE",
        )
        .all()
    ]
    if not role_ids:
        return []
    rows = (
        db.query(UnifiedUserRole.user_id)
        .join(UnifiedUser, UnifiedUser.id == UnifiedUserRole.user_id)
        .filter(
            UnifiedUserRole.role_id.in_(role_ids),
            UnifiedUser.is_deleted.is_(False),
            UnifiedUser.status == "ACTIVE",
        )
        .all()
    )
    return sorted({row[0] for row in rows})


def _resolve_user_role_codes(db: Session, user_id: int) -> list[str]:
    """Resolve active role codes for one user."""
    rows = (
        db.query(UnifiedRole.code)
        .join(UnifiedUserRole, UnifiedUserRole.role_id == UnifiedRole.id)
        .filter(
            UnifiedUserRole.user_id == user_id,
            UnifiedRole.is_deleted.is_(False),
            UnifiedRole.status == "ACTIVE",
        )
        .all()
    )
    return sorted({row[0] for row in rows if row[0]})


def _find_direct_manager_user_id(db: Session, applicant: UnifiedUser) -> int | None:
    """Resolve a practical direct-manager fallback using department leader."""
    if applicant.department_id is None:
        return None
    department = (
        db.query(UnifiedDepartment)
        .filter(
            UnifiedDepartment.id == applicant.department_id,
            UnifiedDepartment.is_deleted.is_(False),
            UnifiedDepartment.status == "ACTIVE",
        )
        .first()
    )
    if department is None:
        return None
    return department.leader_user_id


def _resolve_assignee_user_ids(
    db: Session,
    assignee_rule: dict[str, Any],
    applicant: UnifiedUser,
) -> list[int]:
    """Resolve concrete user ids from one assignee rule."""
    rule_type = assignee_rule.get("type")
    if rule_type == "USER":
        user_ids = assignee_rule.get("userIds", [])
        return [user_id for user_id in user_ids if isinstance(user_id, int)]
    if rule_type == "ROLE":
        return _resolve_role_user_ids(db, assignee_rule.get("roleCodes", []))
    if rule_type == "DIRECT_MANAGER":
        manager_user_id = _find_direct_manager_user_id(db, applicant)
        return [manager_user_id] if manager_user_id is not None else []
    if rule_type == "DEPT_LEADER":
        manager_user_id = _find_direct_manager_user_id(db, applicant)
        return [manager_user_id] if manager_user_id is not None else []
    return []


def _deduplicate_user_ids(user_ids: list[int]) -> list[int]:
    """Return user ids with duplicates removed while preserving configured order."""
    unique_user_ids: list[int] = []
    seen_user_ids: set[int] = set()
    for user_id in user_ids:
        if user_id in seen_user_ids:
            continue
        seen_user_ids.add(user_id)
        unique_user_ids.append(user_id)
    return unique_user_ids


def _is_auto_approve_submitter_enabled(node: dict[str, Any]) -> bool:
    """Return whether one approval node can auto-approve submitter tasks."""
    actions = node.get("actions")
    return (
        isinstance(actions, dict)
        and actions.get("autoApproveWhenSubmitterIsApprover") is True
    )


def _get_node_approval_mode(node: dict[str, Any]) -> str:
    """Return the supported approval mode for one approval node."""
    return "ALL" if node.get("approvalMode") == "ALL" else "ANY_ONE"


def _is_approval_node_complete(db: Session, instance_id: int, node_key: str, approval_mode: str) -> bool:
    """Return whether tasks for the current node have satisfied its approval mode."""
    pending_count = (
        db.query(ApprovalTask.id)
        .filter(
            ApprovalTask.instance_id == instance_id,
            ApprovalTask.node_key == node_key,
            ApprovalTask.status == "PENDING",
            ApprovalTask.is_deleted.is_(False),
        )
        .count()
    )
    if approval_mode == "ALL":
        return pending_count == 0
    approved_count = (
        db.query(ApprovalTask.id)
        .filter(
            ApprovalTask.instance_id == instance_id,
            ApprovalTask.node_key == node_key,
            ApprovalTask.status == "APPROVED",
            ApprovalTask.is_deleted.is_(False),
        )
        .count()
    )
    return approved_count > 0


def _has_user_approved_previous_node(
    db: Session,
    *,
    instance_id: int,
    current_node_key: str,
    user_id: int,
) -> bool:
    """Return whether one user has already approved an earlier node in this instance."""
    return (
        db.query(ApprovalTask.id)
        .filter(
            ApprovalTask.instance_id == instance_id,
            ApprovalTask.node_key != current_node_key,
            ApprovalTask.assignee_id == user_id,
            ApprovalTask.status == "APPROVED",
            ApprovalTask.is_deleted.is_(False),
        )
        .first()
        is not None
    )


def _skip_other_pending_node_tasks(
    db: Session,
    *,
    instance_id: int,
    node_key: str,
    exclude_task_ids: set[int],
    operator_id: int | None,
) -> None:
    """Skip remaining pending tasks in an any-one approval node."""
    query = db.query(ApprovalTask).filter(
        ApprovalTask.instance_id == instance_id,
        ApprovalTask.node_key == node_key,
        ApprovalTask.status == "PENDING",
        ApprovalTask.is_deleted.is_(False),
    )
    if exclude_task_ids:
        query = query.filter(ApprovalTask.id.notin_(exclude_task_ids))
    query.update({"status": "SKIPPED", "updated_by": operator_id}, synchronize_session=False)


def _create_approval_tasks_for_node(
    db: Session,
    *,
    instance: ApprovalInstance,
    node: dict[str, Any],
    assignee_ids: list[int],
    sequence_no: int,
    applicant: UnifiedUser,
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Create pending or auto-approved runtime tasks for one approval node."""
    approval_mode = _get_node_approval_mode(node)
    auto_approve_submitter = _is_auto_approve_submitter_enabled(node)
    created_tasks: list[ApprovalTask] = []
    auto_approved_tasks: list[ApprovalTask] = []
    now = _now_iso()
    for assignee_id in _deduplicate_user_ids(assignee_ids):
        is_submitter_auto_approval = auto_approve_submitter and assignee_id == applicant.id
        is_repeated_approver_auto_approval = _has_user_approved_previous_node(
            db,
            instance_id=instance.id,
            current_node_key=node["key"],
            user_id=assignee_id,
        )
        should_auto_approve = is_submitter_auto_approval or is_repeated_approver_auto_approval
        action_comment = None
        if is_submitter_auto_approval:
            action_comment = "提交人与审批人相同，系统自动通过"
        elif is_repeated_approver_auto_approval:
            action_comment = "审批人已在前序节点审批通过，系统自动通过"
        task = ApprovalTask(
            instance_id=instance.id,
            node_key=node["key"],
            node_name=node["name"],
            assignee_type=node.get("assigneeRule", {}).get("type", "USER"),
            assignee_id=assignee_id,
            status="APPROVED" if should_auto_approve else "PENDING",
            sequence_no=sequence_no,
            action_comment=action_comment,
            acted_at=now if should_auto_approve else None,
            created_by=operator.id,
            updated_by=operator.id,
        )
        db.add(task)
        db.flush()
        created_tasks.append(task)
        if should_auto_approve:
            auto_approved_tasks.append(task)
            _create_action_log(
                db,
                instance.id,
                "AUTO_APPROVE",
                applicant.id,
                applicant.real_name,
                "RUNNING",
                "RUNNING",
                action_comment,
                task_id=task.id,
                extra_json={
                    "nodeKey": node["key"],
                    "nodeName": node["name"],
                    "approvalMode": approval_mode,
                },
            )

    completed = bool(auto_approved_tasks)
    if approval_mode == "ALL":
        completed = bool(auto_approved_tasks) and all(task.status == "APPROVED" for task in created_tasks)
    elif completed:
        _skip_other_pending_node_tasks(
            db,
            instance_id=instance.id,
            node_key=node["key"],
            exclude_task_ids={task.id for task in auto_approved_tasks},
            operator_id=operator.id,
        )
    return {
        "createdTasks": created_tasks,
        "autoApprovedTasks": auto_approved_tasks,
        "completed": completed,
        "approvalMode": approval_mode,
    }


def _create_action_log(
    db: Session,
    instance_id: int,
    action: str,
    operator_id: int | None,
    operator_name: str | None,
    from_status: str | None,
    to_status: str | None,
    comment: str | None = None,
    task_id: int | None = None,
    extra_json: dict[str, Any] | None = None,
) -> ApprovalActionLog:
    """Append one action log row."""
    if action not in APPROVAL_ACTIONS:
        raise AppError("APPROVAL-ACTION-001", "审批动作不合法", 400)
    item = ApprovalActionLog(
        instance_id=instance_id,
        task_id=task_id,
        action=action,
        operator_id=operator_id,
        operator_name=operator_name,
        from_status=from_status,
        to_status=to_status,
        comment=_normalize_text(comment),
        extra_json=extra_json,
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    return item


def _create_sync_log(
    db: Session,
    instance_id: int | None,
    direction: str,
    event_type: str,
    request_payload: dict[str, Any] | None,
    response_payload: dict[str, Any] | None,
    status: str,
    external_request_id: str | None = None,
) -> ApprovalSyncLog:
    """Persist one sync interaction log."""
    item = ApprovalSyncLog(
        instance_id=instance_id,
        direction=direction,
        event_type=event_type,
        request_payload=request_payload,
        response_payload=response_payload,
        status=status,
        external_request_id=external_request_id,
        created_by=1,
        updated_by=1,
    )
    db.add(item)
    db.flush()
    return item


def _build_feishu_definition_form_items(version: ApprovalDefinitionVersion) -> list[dict[str, Any]]:
    """Build Feishu external approval form items from one published version."""
    dsl_json = version.dsl_json or {}
    variables_schema = version.variables_schema if isinstance(version.variables_schema, list) else []
    form_items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for field in variables_schema:
        field_key = str(field.get("key") or field.get("id") or "").strip()
        if not field_key or field_key in seen_ids:
            continue
        seen_ids.add(field_key)
        label = str(field.get("label") or field.get("name") or field_key)
        field_type = str(field.get("type") or "text").lower()
        if field_type in {"number", "amount", "currency"}:
            item_type = "number"
        elif field_type in {"date", "datetime"}:
            item_type = "date"
        elif field_type in {"textarea", "richtext"}:
            item_type = "textarea"
        else:
            item_type = "input"
        form_items.append(
            {
                "id": field_key,
                "name": label,
                "type": item_type,
                "required": bool(field.get("required")),
            }
        )

    snapshot_defaults = [
        ("contractNo", "合同编号"),
        ("contractName", "合同名称"),
        ("amount", "合同金额"),
        ("contractType", "合同类型"),
        ("applicantName", "提交人"),
        ("remark", "备注"),
    ]
    for field_key, label in snapshot_defaults:
        if field_key in seen_ids:
            continue
        form_items.append({"id": field_key, "name": label, "type": "input", "required": False})

    if not form_items:
        meta = dsl_json.get("meta") if isinstance(dsl_json, dict) else {}
        definition_code = meta.get("definitionCode") if isinstance(meta, dict) else version.definition_id
        form_items.append({"id": "title", "name": f"{definition_code} 审批内容", "type": "input", "required": False})
    return form_items


def _get_instance_pending_tasks(db: Session, instance_id: int) -> list[ApprovalTask]:
    """Return current pending approval tasks for one instance."""
    return (
        db.query(ApprovalTask)
        .filter(
            ApprovalTask.instance_id == instance_id,
            ApprovalTask.status == "PENDING",
            ApprovalTask.is_deleted.is_(False),
        )
        .order_by(ApprovalTask.sequence_no.asc(), ApprovalTask.id.asc())
        .all()
    )


def _serialize_trigger(item: ApprovalTrigger) -> dict[str, Any]:
    """Serialize one trigger entity."""
    return {
        "id": item.id,
        "definitionId": item.definition_id,
        "triggerType": item.trigger_type,
        "triggerAction": item.trigger_action,
        "triggerStatusFrom": item.trigger_status_from,
        "triggerStatusTo": item.trigger_status_to,
        "conditionGroup": item.condition_group,
        "enabled": item.enabled,
        "sort": item.sort,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def serialize_approval_definition(item: ApprovalDefinition, current_version: ApprovalDefinitionVersion | None) -> dict[str, Any]:
    """Serialize one approval definition."""
    return {
        "id": item.id,
        "code": item.code,
        "name": item.name,
        "bizType": item.biz_type,
        "bizTypeLabel": _get_approval_biz_type_label(item.biz_type),
        "category": item.category,
        "status": item.status,
        "currentVersionId": item.current_version_id,
        "currentVersionNo": current_version.version_no if current_version else None,
        "feishuApprovalCode": item.feishu_approval_code,
        "description": item.description,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def serialize_approval_definition_version(item: ApprovalDefinitionVersion) -> dict[str, Any]:
    """Serialize one approval definition version."""
    return {
        "id": item.id,
        "definitionId": item.definition_id,
        "versionNo": item.version_no,
        "status": item.status,
        "dslJson": item.dsl_json,
        "variablesSchema": item.variables_schema,
        "publishedAt": item.published_at,
        "publishedBy": item.published_by,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def serialize_approval_task(
    item: ApprovalTask,
    assignee_name: str | None = None,
    assignee_avatar: str | None = None,
) -> dict[str, Any]:
    """Serialize one approval task."""
    return {
        "id": item.id,
        "instanceId": item.instance_id,
        "nodeKey": item.node_key,
        "nodeName": item.node_name,
        "assigneeType": item.assignee_type,
        "assigneeId": item.assignee_id,
        "assigneeName": assignee_name,
        "assigneeAvatar": assignee_avatar,
        "status": item.status,
        "sequenceNo": item.sequence_no,
        "transferFromUserId": item.transfer_from_user_id,
        "actionComment": item.action_comment,
        "actedAt": item.acted_at,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _serialize_pending_approval_node(
    *,
    instance: ApprovalInstance,
    node: dict[str, Any],
    sequence_no: int,
    preview_id: int,
    assignee_id: int | None,
    assignee_name: str | None,
    assignee_avatar: str | None,
) -> dict[str, Any]:
    """Serialize one not-yet-created approval node for process preview."""
    return {
        "id": preview_id,
        "instanceId": instance.id,
        "nodeKey": node["key"],
        "nodeName": node.get("name") or "审批",
        "assigneeType": node.get("assigneeRule", {}).get("type", "USER"),
        "assigneeId": assignee_id,
        "assigneeName": assignee_name,
        "assigneeAvatar": assignee_avatar,
        "status": "PENDING",
        "sequenceNo": sequence_no,
        "transferFromUserId": None,
        "actionComment": None,
        "actedAt": None,
        "createdAt": None,
        "updatedAt": None,
        "previewOnly": True,
    }


def _walk_approval_nodes_for_instance(version: ApprovalDefinitionVersion | None, instance: ApprovalInstance) -> list[dict[str, Any]]:
    """Return approval nodes on the runtime path selected by this instance."""
    if version is None:
        return []
    dsl_json = _normalize_approval_dsl(version.dsl_json)
    nodes = _node_map(dsl_json)
    start_node = _get_start_node(dsl_json)
    result: list[dict[str, Any]] = []
    visited: set[str] = set()

    def walk_from(source_key: str) -> None:
        for target_key in _edge_targets(dsl_json, source_key):
            node = nodes.get(target_key)
            if node is None or node["key"] in visited:
                continue
            visited.add(node["key"])
            node_type = node.get("type")
            if node_type == "approval":
                result.append(node)
                walk_from(node["key"])
                continue
            if node_type == "parallel":
                for branch_key in _edge_targets(dsl_json, node["key"]):
                    branch_node = nodes.get(branch_key)
                    if branch_node is None or branch_node["key"] in visited:
                        continue
                    visited.add(branch_node["key"])
                    if branch_node.get("type") == "approval":
                        result.append(branch_node)
                        walk_from(branch_node["key"])
                continue
            if node_type == "condition":
                selected_target = None
                for branch in node.get("branches", []):
                    if branch.get("isDefault"):
                        if selected_target is None:
                            selected_target = branch.get("targetNodeKey")
                        continue
                    if _evaluate_condition_group(branch.get("conditionGroup", {}), instance.variables_json):
                        selected_target = branch.get("targetNodeKey")
                        break
                if selected_target:
                    branch_node = nodes.get(selected_target)
                    if branch_node is not None and branch_node["key"] not in visited:
                        visited.add(branch_node["key"])
                        if branch_node.get("type") == "approval":
                            result.append(branch_node)
                        walk_from(branch_node["key"])
                continue
            if node_type == "cc":
                walk_from(node["key"])

    visited.add(start_node["key"])
    walk_from(start_node["key"])
    return result


def _build_approval_process_tasks(
    *,
    db: Session,
    instance: ApprovalInstance,
    applicant: UnifiedUser | None,
    version: ApprovalDefinitionVersion | None,
    tasks: list[ApprovalTask],
    task_assignee_map: dict[int, str],
    task_assignee_avatar_map: dict[int, str | None] | None = None,
) -> list[dict[str, Any]]:
    """Merge created tasks with all approval nodes configured on the selected path."""
    serialized_tasks_by_node: dict[str, list[dict[str, Any]]] = {}
    for task in tasks:
        serialized_tasks_by_node.setdefault(task.node_key, []).append(
            serialize_approval_task(
                task,
                task_assignee_map.get(task.assignee_id),
                (task_assignee_avatar_map or {}).get(task.assignee_id),
            )
        )
    process_tasks: list[dict[str, Any]] = []
    used_node_keys: set[str] = set()
    for sequence_no, node in enumerate(_walk_approval_nodes_for_instance(version, instance), start=1):
        node_tasks = serialized_tasks_by_node.get(node["key"]) or []
        if node_tasks:
            process_tasks.extend(node_tasks)
        else:
            assignee_ids = _resolve_assignee_user_ids(db, node.get("assigneeRule", {}), applicant) if applicant else []
            assignee_map = {
                row.id: {"name": row.real_name, "avatar": row.avatar}
                for row in db.query(UnifiedUser)
                .filter(UnifiedUser.id.in_(assignee_ids or [-1]))
                .all()
            }
            if assignee_ids:
                for offset, assignee_id in enumerate(assignee_ids, start=1):
                    process_tasks.append(
                        _serialize_pending_approval_node(
                            instance=instance,
                            node=node,
                            sequence_no=sequence_no,
                            preview_id=-(sequence_no * 1000 + offset),
                            assignee_id=assignee_id,
                            assignee_name=assignee_map.get(assignee_id, {}).get("name"),
                            assignee_avatar=assignee_map.get(assignee_id, {}).get("avatar"),
                        )
                    )
            else:
                process_tasks.append(
                    _serialize_pending_approval_node(
                        instance=instance,
                        node=node,
                        sequence_no=sequence_no,
                        preview_id=-sequence_no,
                        assignee_id=None,
                        assignee_name=None,
                        assignee_avatar=None,
                    )
                )
        used_node_keys.add(node["key"])

    for task in tasks:
        if task.node_key not in used_node_keys:
            process_tasks.append(
                serialize_approval_task(
                    task,
                    task_assignee_map.get(task.assignee_id),
                    (task_assignee_avatar_map or {}).get(task.assignee_id),
                )
            )
    return process_tasks


def serialize_approval_instance(
    item: ApprovalInstance,
    applicant_name: str | None = None,
    applicant_avatar: str | None = None,
    applicant_department_name: str | None = None,
    todo_count: int | None = None,
    db: Session | None = None,
) -> dict[str, Any]:
    """Serialize one approval instance."""
    snapshot_json = _serialize_instance_snapshot_json(item, db)
    return {
        "id": item.id,
        "instanceNo": item.instance_no,
        "definitionId": item.definition_id,
        "versionId": item.version_id,
        "bizType": item.biz_type,
        "bizTypeLabel": _get_approval_biz_type_label(item.biz_type),
        "bizId": item.biz_id,
        "bizCode": item.biz_code,
        "title": item.title,
        "status": item.status,
        "currentNodeKey": item.current_node_key,
        "currentNodeName": item.current_node_name,
        "applicantId": item.applicant_id,
        "applicantName": applicant_name,
        "applicantAvatar": applicant_avatar,
        "applicantDepartmentId": item.applicant_department_id,
        "applicantDepartmentName": applicant_department_name,
        "submitSource": item.submit_source,
        "submitSourceLabel": _approval_submit_source_label(item.submit_source),
        "snapshotJson": snapshot_json,
        "variablesJson": item.variables_json,
        "latestAction": item.latest_action,
        "latestActionLabel": _approval_action_label(item.latest_action),
        "latestActionAt": item.latest_action_at,
        "submittedAt": item.submitted_at,
        "finishedAt": item.finished_at,
        "feishuApprovalCode": item.feishu_approval_code,
        "feishuInstanceCode": item.feishu_instance_code,
        "feishuInstanceLink": item.feishu_instance_link,
        "todoCount": todo_count,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _serialize_instance_snapshot_json(item: ApprovalInstance, db: Session | None = None) -> dict[str, Any]:
    """Return display-friendly snapshot JSON for one approval instance."""
    snapshot = deepcopy(item.snapshot_json) if isinstance(item.snapshot_json, dict) else {}
    if item.biz_type in {"crm_c_order_low_price", "crm_c_free_service", "crm_c_service_first"}:
        return _serialize_c_order_approval_snapshot_json(snapshot, db)
    if item.biz_type == "crm_c_order_product_change":
        return _serialize_product_change_snapshot_json(item, snapshot, db)
    if item.biz_type == "finance_refund":
        return _serialize_refund_snapshot_json(item, snapshot, db)
    if item.biz_type != "finance_appraisal_fee":
        return snapshot
    items = snapshot.get("appraisalFeeItems") or snapshot.get("appraisal_fee_items")
    if not isinstance(items, list):
        return snapshot
    normalized_items = [dict(value) for value in items if isinstance(value, dict)]
    if db is not None:
        order_nos = [str(value.get("orderNo") or value.get("order_no") or "").strip() for value in normalized_items]
        order_rows = (
            db.query(COrder.order_no, COrder.certificate_name)
            .filter(COrder.order_no.in_([order_no for order_no in order_nos if order_no]))
            .all()
        )
        certificate_map = {row.order_no: row.certificate_name for row in order_rows}
        app_item_rows = (
            db.query(FinanceAppraisalFeeApplicationItem.order_no, FinanceAppraisalFeeApplicationItem.source_snapshot)
            .filter(
                FinanceAppraisalFeeApplicationItem.application_id == item.biz_id,
                FinanceAppraisalFeeApplicationItem.is_deleted.is_(False),
            )
            .all()
        )
        snapshot_map = {row.order_no: row.source_snapshot if isinstance(row.source_snapshot, dict) else {} for row in app_item_rows}
        for value in normalized_items:
            order_no = str(value.get("orderNo") or value.get("order_no") or "").strip()
            source_snapshot = snapshot_map.get(order_no) or {}
            value["certificateName"] = value.get("certificateName") or value.get("certificate_name") or source_snapshot.get("certificateName") or certificate_map.get(order_no)
            value["examSite"] = value.get("examSite") or value.get("exam_site") or source_snapshot.get("examSite")
    site_summaries = snapshot.get("siteSummaries") or snapshot.get("site_summaries")
    if isinstance(site_summaries, list):
        site_names = [
            str(value.get("examSite") or value.get("exam_site") or "").strip()
            for value in site_summaries
            if isinstance(value, dict) and (value.get("examSite") or value.get("exam_site"))
        ]
        if site_names:
            snapshot["appraisalOrgName"] = "、".join(site_names)
    snapshot["appraisalFeeItems"] = normalized_items
    snapshot.pop("appraisal_fee_items", None)
    snapshot.pop("businessSubjectId", None)
    snapshot.pop("business_subject_id", None)
    return snapshot


def _serialize_c_order_approval_snapshot_json(snapshot: dict[str, Any], db: Session | None = None) -> dict[str, Any]:
    """Fill display fields for C-end order approval snapshots."""
    items = snapshot.get("orderItems") or snapshot.get("order_items")
    if not isinstance(items, list):
        return snapshot
    normalized_items = [dict(value) for value in items if isinstance(value, dict)]
    if db is not None:
        order_ids: list[int] = []
        for value in normalized_items:
            raw_id = value.get("orderId") or value.get("order_id")
            try:
                order_id = int(raw_id)
            except (TypeError, ValueError):
                continue
            if order_id > 0 and order_id not in order_ids:
                order_ids.append(order_id)
        if order_ids:
            fee_rows = (
                db.query(COrderFeeItem.order_id, COrderFeeItem.component_type, COrderFeeItem.amount)
                .filter(COrderFeeItem.order_id.in_(order_ids), COrderFeeItem.is_deleted.is_(False))
                .all()
            )
            fee_map: dict[int, dict[str, float]] = {}
            for order_id, component_type, amount in fee_rows:
                values = fee_map.setdefault(order_id, {"trainingFeeAmount": 0, "appraisalFeeAmount": 0})
                if component_type == "COURSE_FEE":
                    values["trainingFeeAmount"] += float(amount or 0)
                elif component_type == "APPRAISAL_FEE":
                    values["appraisalFeeAmount"] += float(amount or 0)
            for value in normalized_items:
                raw_id = value.get("orderId") or value.get("order_id")
                try:
                    order_id = int(raw_id)
                except (TypeError, ValueError):
                    continue
                values = fee_map.get(order_id)
                if not values:
                    continue
                value["trainingFeeAmount"] = value.get("trainingFeeAmount") if value.get("trainingFeeAmount") is not None else values["trainingFeeAmount"]
                value["appraisalFeeAmount"] = value.get("appraisalFeeAmount") if value.get("appraisalFeeAmount") is not None else values["appraisalFeeAmount"]
    snapshot["orderItems"] = normalized_items
    snapshot.pop("order_items", None)
    return snapshot


def _serialize_refund_snapshot_json(
    item: ApprovalInstance,
    snapshot: dict[str, Any],
    db: Session | None = None,
) -> dict[str, Any]:
    """Return a refund approval snapshot with current refund display fields."""
    if db is None:
        return snapshot
    application = (
        db.query(COrderRefundApplication)
        .filter(
            COrderRefundApplication.id == item.biz_id,
            COrderRefundApplication.is_deleted.is_(False),
        )
        .first()
    )
    if application is None:
        return snapshot
    if not snapshot.get("attachmentFiles") and not snapshot.get("attachment_files"):
        attachment_files = getattr(application, "attachment_files", None) or []
        if attachment_files:
            snapshot["attachmentFiles"] = attachment_files
    if not snapshot.get("refundSubjectName") and not snapshot.get("refund_subject_name"):
        order = db.query(COrder).filter(COrder.id == application.order_id, COrder.is_deleted.is_(False)).first()
        subject_name = _refund_subject_name(order)
        if subject_name:
            snapshot["refundSubjectName"] = subject_name
    return snapshot


def _serialize_product_change_snapshot_json(
    item: ApprovalInstance,
    snapshot: dict[str, Any],
    db: Session | None = None,
) -> dict[str, Any]:
    """Return a product-change snapshot with current payment markers and student basics."""
    if db is None:
        return snapshot
    application = (
        db.query(COrderProductChangeApplication)
        .filter(
            COrderProductChangeApplication.id == item.biz_id,
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .first()
    )
    if application is not None:
        snapshot["extraPaymentPaid"] = application.extra_fund_ledger_id is not None
        snapshot["extraFundLedgerId"] = application.extra_fund_ledger_id
        snapshot["extraPaymentOrderId"] = application.extra_payment_order_id
    if (
        (snapshot.get("studentName") or snapshot.get("student_name"))
        and (snapshot.get("phone") or snapshot.get("studentPhone") or snapshot.get("student_phone"))
        and ("idCardNo" in snapshot or "id_card_no" in snapshot)
    ):
        return snapshot
    order = (
        db.query(COrder)
        .filter(COrder.id == application.order_id, COrder.is_deleted.is_(False))
        .first()
        if application
        else None
    )
    student_id = application.student_id if application else None
    if student_id is None and order is not None:
        student_id = order.student_id
    if order is None and student_id is None:
        return snapshot
    student = (
        db.query(Student)
        .filter(Student.id == student_id, Student.is_deleted.is_(False))
        .first()
        if student_id
        else None
    )
    snapshot.setdefault("studentId", student.id if student else student_id)
    snapshot.setdefault("studentNo", student.student_no if student else None)
    snapshot.setdefault("studentName", student.student_name if student else (order.customer_name if order else None))
    snapshot.setdefault("phone", student.phone if student else (order.phone if order else None))
    snapshot.setdefault("idCardNo", student.id_card_no if student else None)
    return snapshot


def _get_definition_or_404(db: Session, definition_id: int) -> ApprovalDefinition:
    """Fetch one approval definition by id."""
    item = (
        db.query(ApprovalDefinition)
        .filter(ApprovalDefinition.id == definition_id, ApprovalDefinition.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("APPROVAL-DEF-404", "审批定义不存在", 404)
    return item


def _get_version_or_404(db: Session, version_id: int) -> ApprovalDefinitionVersion:
    """Fetch one approval version by id."""
    item = (
        db.query(ApprovalDefinitionVersion)
        .filter(ApprovalDefinitionVersion.id == version_id, ApprovalDefinitionVersion.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("APPROVAL-VERSION-404", "审批版本不存在", 404)
    return item


def _get_trigger_or_404(db: Session, trigger_id: int) -> ApprovalTrigger:
    """Fetch one approval trigger by id."""
    item = (
        db.query(ApprovalTrigger)
        .filter(ApprovalTrigger.id == trigger_id, ApprovalTrigger.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("APPROVAL-TRIGGER-404", "审批触发器不存在", 404)
    return item


def _get_instance_or_404(db: Session, instance_id: int) -> ApprovalInstance:
    """Fetch one approval instance by id."""
    item = (
        db.query(ApprovalInstance)
        .filter(ApprovalInstance.id == instance_id, ApprovalInstance.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("APPROVAL-INSTANCE-404", "审批实例不存在", 404)
    return item


def _get_task_or_404(db: Session, task_id: int) -> ApprovalTask:
    """Fetch one approval task by id."""
    item = (
        db.query(ApprovalTask)
        .filter(ApprovalTask.id == task_id, ApprovalTask.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("APPROVAL-TASK-404", "审批任务不存在", 404)
    return item


def create_approval_definition(
    db: Session,
    *,
    code: str,
    name: str,
    biz_type: str,
    category: str,
    description: str | None,
    operator: UnifiedUser,
) -> ApprovalDefinition:
    """Create one approval definition."""
    normalized_code = code.strip().upper()
    existing = (
        db.query(ApprovalDefinition)
        .filter(ApprovalDefinition.code == normalized_code, ApprovalDefinition.is_deleted.is_(False))
        .first()
    )
    if existing is not None:
        raise AppError("APPROVAL-DEF-001", "审批定义编码已存在", 409)
    item = ApprovalDefinition(
        code=normalized_code,
        name=name.strip(),
        biz_type=biz_type.strip(),
        category=category.strip(),
        status="DRAFT",
        description=_normalize_text(description),
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(item)
    db.flush()
    initial_dsl = {
        "meta": {
            "definitionCode": normalized_code,
            "version": 1,
            "bizType": biz_type.strip(),
        },
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 120, "y": 140},
            {"key": "end_1", "type": "end", "name": "结束", "x": 620, "y": 140},
        ],
        "edges": [],
        "variables": [],
        "settings": {
            "allowCancelByApplicant": True,
            "rejectToApplicantOnly": True,
        },
    }
    version = ApprovalDefinitionVersion(
        definition_id=item.id,
        version_no=1,
        status="DRAFT",
        dsl_json=initial_dsl,
        variables_schema=[],
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(version)
    db.flush()
    item.current_version_id = version.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_approval_definition(
    db: Session,
    definition_id: int,
    *,
    name: str,
    category: str,
    status: str,
    description: str | None,
    operator: UnifiedUser,
) -> ApprovalDefinition:
    """Update one approval definition."""
    if status not in APPROVAL_DEFINITION_STATUSES:
        raise AppError("APPROVAL-DEF-002", "审批定义状态不合法", 400)
    item = _get_definition_or_404(db, definition_id)
    item.name = name.strip()
    item.category = category.strip()
    item.status = status
    item.description = _normalize_text(description)
    item.updated_by = operator.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def list_approval_definitions(
    db: Session,
    *,
    keyword: str | None,
    biz_type: str | None,
    status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    """List approval definitions."""
    query = db.query(ApprovalDefinition).filter(ApprovalDefinition.is_deleted.is_(False))
    if keyword:
        query = query.filter(
            (ApprovalDefinition.code.ilike(f"%{keyword}%")) | (ApprovalDefinition.name.ilike(f"%{keyword}%"))
        )
    if biz_type:
        query = query.filter(ApprovalDefinition.biz_type == biz_type)
    if status:
        query = query.filter(ApprovalDefinition.status == status)
    total = query.count()
    rows = (
        query.order_by(ApprovalDefinition.created_at.desc(), ApprovalDefinition.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    current_version_ids = [row.current_version_id for row in rows if row.current_version_id]
    version_map = {
        row.id: row
        for row in db.query(ApprovalDefinitionVersion)
        .filter(ApprovalDefinitionVersion.id.in_(current_version_ids or [-1]))
        .all()
    }
    return [serialize_approval_definition(item, version_map.get(item.current_version_id)) for item in rows], total


def get_approval_definition_detail(db: Session, definition_id: int) -> dict[str, Any]:
    """Return one approval definition detail."""
    item = _get_definition_or_404(db, definition_id)
    current_version = None
    if item.current_version_id:
        current_version = _get_version_or_404(db, item.current_version_id)
    draft_version = get_or_create_definition_draft_version(db, definition_id, operator_id=item.updated_by)
    triggers = (
        db.query(ApprovalTrigger)
        .filter(
            ApprovalTrigger.definition_id == definition_id,
            ApprovalTrigger.is_deleted.is_(False),
        )
        .order_by(ApprovalTrigger.sort.asc(), ApprovalTrigger.id.asc())
        .all()
    )
    return {
        "definition": serialize_approval_definition(item, current_version),
        "currentVersion": serialize_approval_definition_version(current_version) if current_version else None,
        "draftVersion": serialize_approval_definition_version(draft_version),
        "triggers": [_serialize_trigger(trigger) for trigger in triggers],
    }


def list_approval_definition_versions(db: Session, definition_id: int) -> list[dict[str, Any]]:
    """List one definition's versions."""
    _get_definition_or_404(db, definition_id)
    rows = (
        db.query(ApprovalDefinitionVersion)
        .filter(
            ApprovalDefinitionVersion.definition_id == definition_id,
            ApprovalDefinitionVersion.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinitionVersion.version_no.desc(), ApprovalDefinitionVersion.id.desc())
        .all()
    )
    return [serialize_approval_definition_version(item) for item in rows]


def create_approval_definition_version(
    db: Session,
    definition_id: int,
    *,
    remark: str | None,
    operator: UnifiedUser,
) -> ApprovalDefinitionVersion:
    """Create one new draft version from the current version."""
    definition = _get_definition_or_404(db, definition_id)
    last_version = (
        db.query(ApprovalDefinitionVersion)
        .filter(
            ApprovalDefinitionVersion.definition_id == definition_id,
            ApprovalDefinitionVersion.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinitionVersion.version_no.desc())
        .first()
    )
    next_version_no = (last_version.version_no if last_version else 0) + 1
    dsl_json = last_version.dsl_json if last_version else {
        "meta": {"definitionCode": definition.code, "version": next_version_no, "bizType": definition.biz_type},
        "nodes": [{"key": "start_1", "type": "start", "name": "开始"}, {"key": "end_1", "type": "end", "name": "结束"}],
        "edges": [],
        "variables": [],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }
    version = ApprovalDefinitionVersion(
        definition_id=definition_id,
        version_no=next_version_no,
        status="DRAFT",
        dsl_json=dsl_json,
        variables_schema=last_version.variables_schema if last_version else [],
        remark=_normalize_text(remark),
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def get_or_create_definition_draft_version(
    db: Session,
    definition_id: int,
    *,
    operator_id: int | None,
) -> ApprovalDefinitionVersion:
    """Get one editable draft version, or create it from the latest published/current version."""
    draft = (
        db.query(ApprovalDefinitionVersion)
        .filter(
            ApprovalDefinitionVersion.definition_id == definition_id,
            ApprovalDefinitionVersion.is_deleted.is_(False),
            ApprovalDefinitionVersion.status == "DRAFT",
        )
        .order_by(ApprovalDefinitionVersion.version_no.desc(), ApprovalDefinitionVersion.id.desc())
        .first()
    )
    if draft is not None:
        return draft

    definition = _get_definition_or_404(db, definition_id)
    last_version = (
        db.query(ApprovalDefinitionVersion)
        .filter(
            ApprovalDefinitionVersion.definition_id == definition_id,
            ApprovalDefinitionVersion.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinitionVersion.version_no.desc(), ApprovalDefinitionVersion.id.desc())
        .first()
    )
    next_version_no = (last_version.version_no if last_version else 0) + 1
    source_version = None
    if definition.current_version_id:
        source_version = _get_version_or_404(db, definition.current_version_id)
    elif last_version is not None:
        source_version = last_version

    dsl_json = source_version.dsl_json if source_version else {
        "meta": {"definitionCode": definition.code, "version": next_version_no, "bizType": definition.biz_type},
        "nodes": [{"key": "start_1", "type": "start", "name": "开始"}, {"key": "end_1", "type": "end", "name": "结束"}],
        "edges": [],
        "variables": [],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }
    version = ApprovalDefinitionVersion(
        definition_id=definition_id,
        version_no=next_version_no,
        status="DRAFT",
        dsl_json=dsl_json,
        variables_schema=source_version.variables_schema if source_version else [],
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def save_approval_definition_version(
    db: Session,
    version_id: int,
    *,
    dsl_json: dict[str, Any],
    variables_schema: list[dict[str, Any]],
    remark: str | None,
    operator: UnifiedUser,
) -> ApprovalDefinitionVersion:
    """Save one draft approval version."""
    dsl_json = _normalize_approval_dsl(dsl_json)
    validate_approval_dsl(dsl_json)
    item = _get_version_or_404(db, version_id)
    if item.status == "PUBLISHED":
        raise AppError("APPROVAL-VERSION-001", "已发布版本不可直接修改", 400)
    item.dsl_json = dsl_json
    item.variables_schema = variables_schema
    item.remark = _normalize_text(remark)
    item.updated_by = operator.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def save_approval_definition_draft(
    db: Session,
    definition_id: int,
    *,
    dsl_json: dict[str, Any],
    variables_schema: list[dict[str, Any]],
    remark: str | None,
    operator: UnifiedUser,
) -> ApprovalDefinitionVersion:
    """Save one definition's editable draft version."""
    draft = get_or_create_definition_draft_version(db, definition_id, operator_id=operator.id)
    return save_approval_definition_version(
        db,
        draft.id,
        dsl_json=dsl_json,
        variables_schema=variables_schema,
        remark=remark,
        operator=operator,
    )


def publish_approval_definition_version(
    db: Session,
    version_id: int,
    *,
    remark: str | None,
    operator: UnifiedUser,
) -> ApprovalDefinitionVersion:
    """Publish one approval version and make it current."""
    item = _get_version_or_404(db, version_id)
    item.dsl_json = _normalize_approval_dsl(item.dsl_json)
    validate_approval_dsl(item.dsl_json)
    definition = _get_definition_or_404(db, item.definition_id)
    if is_feishu_approval_enabled():
        sync_log = _create_sync_log(
            db,
            None,
            direction="OUTBOUND",
            event_type="FEISHU_APPROVAL_DEFINITION_SYNC",
            request_payload={
                "definitionId": definition.id,
                "versionId": item.id,
                "definitionCode": definition.code,
            },
            response_payload=None,
            status="PENDING",
        )
        try:
            feishu_result = sync_feishu_approval_definition(
                db,
                definition=definition,
                process_name=definition.name,
                form_items=_build_feishu_definition_form_items(item),
            )
            sync_log.response_payload = feishu_result
            sync_log.status = "SUCCESS"
            db.add(sync_log)
        except Exception as exc:
            details = exc.details if isinstance(exc, AppError) else None
            sync_log.response_payload = {"message": str(exc), "details": details}
            sync_log.status = "FAILED"
            db.add(sync_log)
            db.commit()
            raise
    (
        db.query(ApprovalDefinitionVersion)
        .filter(
            ApprovalDefinitionVersion.definition_id == item.definition_id,
            ApprovalDefinitionVersion.is_deleted.is_(False),
            ApprovalDefinitionVersion.id != version_id,
            ApprovalDefinitionVersion.status == "PUBLISHED",
        )
        .update({"status": "DISABLED", "updated_by": operator.id}, synchronize_session=False)
    )
    item.status = "PUBLISHED"
    item.published_at = _now_iso()
    item.published_by = operator.id
    item.remark = _normalize_text(remark) or item.remark
    item.updated_by = operator.id
    definition.current_version_id = item.id
    definition.status = "ACTIVE"
    definition.updated_by = operator.id
    db.add(item)
    db.add(definition)
    db.commit()
    db.refresh(item)
    return item


def publish_approval_definition_draft(
    db: Session,
    definition_id: int,
    *,
    remark: str | None,
    operator: UnifiedUser,
) -> ApprovalDefinitionVersion:
    """Publish the current editable draft and immediately prepare the next draft."""
    draft = (
        db.query(ApprovalDefinitionVersion)
        .filter(
            ApprovalDefinitionVersion.definition_id == definition_id,
            ApprovalDefinitionVersion.is_deleted.is_(False),
            ApprovalDefinitionVersion.status == "DRAFT",
        )
        .order_by(ApprovalDefinitionVersion.version_no.desc(), ApprovalDefinitionVersion.id.desc())
        .first()
    )
    if draft is None:
        draft = get_or_create_definition_draft_version(db, definition_id, operator_id=operator.id)
    published = publish_approval_definition_version(
        db,
        draft.id,
        remark=remark,
        operator=operator,
    )
    get_or_create_definition_draft_version(db, definition_id, operator_id=operator.id)
    return published


def disable_approval_definition_version(
    db: Session,
    version_id: int,
    *,
    operator: UnifiedUser,
) -> ApprovalDefinitionVersion:
    """Disable one approval version."""
    item = _get_version_or_404(db, version_id)
    item.status = "DISABLED"
    item.updated_by = operator.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def list_approval_triggers(db: Session, definition_id: int) -> list[dict[str, Any]]:
    """List triggers by definition."""
    _get_definition_or_404(db, definition_id)
    rows = (
        db.query(ApprovalTrigger)
        .filter(ApprovalTrigger.definition_id == definition_id, ApprovalTrigger.is_deleted.is_(False))
        .order_by(ApprovalTrigger.sort.asc(), ApprovalTrigger.id.asc())
        .all()
    )
    return [_serialize_trigger(item) for item in rows]


def create_approval_trigger(
    db: Session,
    definition_id: int,
    *,
    trigger_type: str,
    trigger_action: str | None,
    trigger_status_from: str | None,
    trigger_status_to: str | None,
    condition_group: dict[str, Any] | None,
    enabled: bool,
    sort: int,
    remark: str | None,
    operator: UnifiedUser,
) -> ApprovalTrigger:
    """Create one approval trigger."""
    if trigger_type not in APPROVAL_TRIGGER_TYPES:
        raise AppError("APPROVAL-TRIGGER-001", "审批触发器类型不合法", 400)
    _get_definition_or_404(db, definition_id)
    if condition_group is not None:
        _validate_condition_group(condition_group, "conditionGroup")
    item = ApprovalTrigger(
        definition_id=definition_id,
        trigger_type=trigger_type,
        trigger_action=_normalize_text(trigger_action),
        trigger_status_from=_normalize_text(trigger_status_from),
        trigger_status_to=_normalize_text(trigger_status_to),
        condition_group=condition_group,
        enabled=enabled,
        sort=sort,
        remark=_normalize_text(remark),
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_approval_trigger(
    db: Session,
    trigger_id: int,
    *,
    trigger_type: str,
    trigger_action: str | None,
    trigger_status_from: str | None,
    trigger_status_to: str | None,
    condition_group: dict[str, Any] | None,
    enabled: bool,
    sort: int,
    remark: str | None,
    operator: UnifiedUser,
) -> ApprovalTrigger:
    """Update one approval trigger."""
    if trigger_type not in APPROVAL_TRIGGER_TYPES:
        raise AppError("APPROVAL-TRIGGER-002", "审批触发器类型不合法", 400)
    if condition_group is not None:
        _validate_condition_group(condition_group, "conditionGroup")
    item = _get_trigger_or_404(db, trigger_id)
    item.trigger_type = trigger_type
    item.trigger_action = _normalize_text(trigger_action)
    item.trigger_status_from = _normalize_text(trigger_status_from)
    item.trigger_status_to = _normalize_text(trigger_status_to)
    item.condition_group = condition_group
    item.enabled = enabled
    item.sort = sort
    item.remark = _normalize_text(remark)
    item.updated_by = operator.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def delete_approval_trigger(db: Session, trigger_id: int, *, operator: UnifiedUser) -> None:
    """Soft delete one approval trigger."""
    item = _get_trigger_or_404(db, trigger_id)
    item.is_deleted = True
    item.updated_by = operator.id
    db.add(item)
    db.commit()


def _build_contract_snapshot(db: Session, item: Contract, applicant: UnifiedUser) -> dict[str, Any]:
    """Build one contract approval snapshot."""
    enterprise_name = None
    if item.enterprise_id is not None:
        enterprise = (
            db.query(EnterpriseCustomer.enterprise_name)
            .filter(
                EnterpriseCustomer.id == item.enterprise_id,
                EnterpriseCustomer.is_deleted.is_(False),
            )
            .first()
        )
        enterprise_name = enterprise[0] if enterprise else None

    project_name = None
    if item.project_id is not None:
        project = (
            db.query(Project.project_name)
            .filter(
                Project.id == item.project_id,
                Project.is_deleted.is_(False),
            )
            .first()
        )
        project_name = project[0] if project else None

    owner_name = None
    if item.owner_id is not None:
        owner = (
            db.query(UnifiedUser.real_name)
            .filter(
                UnifiedUser.id == item.owner_id,
                UnifiedUser.is_deleted.is_(False),
            )
            .first()
        )
        owner_name = owner[0] if owner else None

    attachment_count = len(item.attachments or []) if isinstance(item.attachments, list) else None
    entity = db.query(ContractEntity).filter(ContractEntity.id == item.entity_id, ContractEntity.is_deleted.is_(False)).first() if item.entity_id else None
    products = (
        db.query(ContractProduct)
        .filter(ContractProduct.contract_id == item.id, ContractProduct.is_deleted.is_(False))
        .order_by(ContractProduct.sort.asc(), ContractProduct.id.asc())
        .all()
    )
    return {
        "contractNo": item.contract_no,
        "contractName": item.contract_name,
        "contractType": item.contract_type,
        "subjectType": item.contract_subject_type,
        "entityName": item.entity_name_snapshot or (entity.entity_name if entity else None),
        "entityType": entity.entity_type if entity else item.contract_subject_type,
        "enterpriseName": enterprise_name,
        "projectName": project_name,
        "amount": float(item.amount) if item.amount is not None else None,
        "currency": item.currency,
        "signMethod": item.sign_method,
        "signDate": item.sign_date,
        "startDate": item.start_date,
        "endDate": item.end_date,
        "validityYears": item.validity_years,
        "ownerName": owner_name,
        "attachmentCount": attachment_count,
        "attachments": item.attachments if isinstance(item.attachments, list) else [],
        "products": [
            {
                "productNameSnapshot": product.product_name_snapshot,
                "productPrice": float(product.product_price) if product.product_price is not None else None,
                "contractPrice": float(product.contract_price) if product.contract_price is not None else None,
                "channelBasePrice": float(product.channel_base_price) if product.channel_base_price is not None else None,
                "remark": product.remark,
            }
            for product in products
        ],
        "remark": item.remark,
        "applicantName": applicant.real_name,
    }


def _build_contract_variables(db: Session, item: Contract, applicant: UnifiedUser) -> dict[str, Any]:
    """Build one contract variable payload."""
    return {
        "amount": float(item.amount) if item.amount is not None else 0,
        "contractType": item.contract_type,
        "entityId": item.entity_id,
        "subjectType": item.contract_subject_type,
        "enterpriseId": item.enterprise_id,
        "projectId": item.project_id,
        "ownerId": item.owner_id,
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
        "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
    }


def _build_contract_title(item: Contract) -> str:
    """Build one contract approval title."""
    suffix = item.contract_name or "-"
    return f"合同审批 - {item.contract_no} - {suffix}"


def _build_c_contract_snapshot(db: Session, item: CContract, applicant: UnifiedUser) -> dict[str, Any]:
    """Build one C-end electronic contract approval snapshot."""
    order = db.query(COrder).filter(COrder.id == item.order_id).first()
    customer = db.query(Customer).filter(Customer.id == item.customer_id).first()
    owner_name = None
    if item.owner_id is not None:
        owner = db.query(UnifiedUser.real_name).filter(UnifiedUser.id == item.owner_id, UnifiedUser.is_deleted.is_(False)).first()
        owner_name = owner[0] if owner else None
    return {
        "contractNo": item.contract_no,
        "contractName": item.contract_name,
        "orderNo": order.order_no if order else None,
        "customerName": customer.customer_name if customer else order.customer_name if order else None,
        "phone": customer.phone if customer else order.phone if order else None,
        "productName": order.product_name if order else None,
        "amount": float(item.amount) if item.amount is not None else None,
        "standardAmount": float(item.standard_amount) if item.standard_amount is not None else None,
        "hasSpecialTerms": item.has_special_terms,
        "specialTerms": item.special_terms,
        "signMethod": item.sign_method,
        "ownerName": owner_name,
        "applicantName": applicant.real_name,
    }


def _build_c_contract_variables(db: Session, item: CContract, applicant: UnifiedUser) -> dict[str, Any]:
    """Build one C-end contract variable payload."""
    return {
        "amount": float(item.amount) if item.amount is not None else 0,
        "standardAmount": float(item.standard_amount) if item.standard_amount is not None else 0,
        "hasSpecialTerms": item.has_special_terms,
        "ownerId": item.owner_id,
        "customerId": item.customer_id,
        "orderId": item.order_id,
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
        "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
    }


def _build_c_contract_title(item: CContract) -> str:
    """Build one C-end contract approval title."""
    return f"C端合同审批 - {item.contract_no} - {item.contract_name}"


def _build_c_free_service_snapshot(db: Session, item: COrder, applicant: UnifiedUser) -> dict[str, Any]:
    """Build one C-end free service approval snapshot."""
    owner_name = None
    if item.owner_id is not None:
        owner = db.query(UnifiedUser.real_name).filter(UnifiedUser.id == item.owner_id, UnifiedUser.is_deleted.is_(False)).first()
        owner_name = owner[0] if owner else None
    student_snapshot = item.student_material_snapshot if isinstance(item.student_material_snapshot, dict) else {}
    student_name = item.customer_name
    if item.student_id:
        student = db.query(Student).filter(Student.id == item.student_id, Student.is_deleted.is_(False)).first()
        if student is not None:
            student_name = student.student_name
    return {
        "orderNo": item.order_no,
        "studentName": student_name,
        "phone": item.phone,
        "idCardNo": student_snapshot.get("idCardNo"),
        "sex": student_snapshot.get("sexLabel") or student_snapshot.get("sex"),
        "studentRegionType": student_snapshot.get("studentRegionTypeLabel") or student_snapshot.get("studentRegionType"),
        "isEmployed": student_snapshot.get("isEmployedLabel") or ("是" if student_snapshot.get("isEmployed") else "否"),
        "productName": item.product_name,
        "amount": float(item.amount) if item.amount is not None else 0,
        "dealPayMethod": "免费服务",
        "channelName": db.query(SystemOrderChannel.channel_name).filter(SystemOrderChannel.id == item.channel_id).scalar() if item.channel_id else None,
        "applicationReason": item.remark,
        "ownerName": owner_name,
        "applicantName": applicant.real_name,
    }


def _build_c_free_service_variables(db: Session, item: COrder, applicant: UnifiedUser) -> dict[str, Any]:
    """Build one C-end free service approval variable payload."""
    return {
        "amount": float(item.amount) if item.amount is not None else 0,
        "ownerId": item.owner_id,
        "customerId": item.customer_id,
        "orderId": item.id,
        "channelId": item.channel_id,
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
        "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
    }


def _build_c_free_service_title(item: COrder) -> str:
    """Build one C-end free service approval title."""
    return f"免费服务审批 - {item.order_no} - {item.customer_name}"


def _order_ids_from_snapshot(instance: ApprovalInstance) -> list[int]:
    """Return related C-end order ids from one approval snapshot or biz id."""
    snapshot = instance.snapshot_json if isinstance(instance.snapshot_json, dict) else {}
    raw_ids = snapshot.get("orderIds") or snapshot.get("order_ids")
    result: list[int] = []
    if isinstance(raw_ids, list):
        for raw_id in raw_ids:
            try:
                order_id = int(raw_id)
            except (TypeError, ValueError):
                continue
            if order_id > 0 and order_id not in result:
                result.append(order_id)
    if not result and instance.biz_id:
        result.append(int(instance.biz_id))
    return result


def _is_import_batch_instance(instance: ApprovalInstance) -> bool:
    """Return whether one approval instance was created for imported batch orders."""
    snapshot = instance.snapshot_json if isinstance(instance.snapshot_json, dict) else {}
    return snapshot.get("sourceType") == "IMPORT_BATCH" or snapshot.get("source_type") == "IMPORT_BATCH"


def _c_order_snapshot_item(
    db: Session,
    item: COrder,
    *,
    applicant: UnifiedUser,
    approval_base_price: float | None = None,
    product_base_price: float | None = None,
    product_sale_price: float | None = None,
    channel_base_price: float | None = None,
    channel_type: str | None = None,
) -> dict[str, Any]:
    """Build one compact C-end order item for batch approval snapshots."""
    fee_rows = (
        db.query(COrderFeeItem.component_type, COrderFeeItem.amount)
        .filter(COrderFeeItem.order_id == item.id, COrderFeeItem.is_deleted.is_(False))
        .all()
    )
    training_fee_amount = sum(float(amount or 0) for component_type, amount in fee_rows if component_type == "COURSE_FEE")
    appraisal_fee_amount = sum(float(amount or 0) for component_type, amount in fee_rows if component_type == "APPRAISAL_FEE")
    snapshot = _build_c_order_low_price_snapshot(
        db,
        item,
        applicant,
        approval_base_price=approval_base_price,
        product_base_price=product_base_price,
        product_sale_price=product_sale_price,
        channel_base_price=channel_base_price,
        channel_type=channel_type,
    )
    snapshot["orderId"] = item.id
    snapshot["trainingFeeAmount"] = training_fee_amount
    snapshot["appraisalFeeAmount"] = appraisal_fee_amount
    snapshot["serviceFirstReason"] = item.service_first_reason
    snapshot["applicationReason"] = item.remark
    return snapshot


def _build_c_order_batch_snapshot(
    db: Session,
    orders: list[COrder],
    applicant: UnifiedUser,
    *,
    biz_type: str,
    approval_base_price_map: dict[int, float | None] | None = None,
    product_base_price_map: dict[int, float | None] | None = None,
    product_sale_price_map: dict[int, float | None] | None = None,
    channel_base_price_map: dict[int, float | None] | None = None,
    channel_type_map: dict[int, str | None] | None = None,
) -> dict[str, Any]:
    """Build one unified import-batch snapshot for C-end order approvals."""
    approval_base_price_map = approval_base_price_map or {}
    product_base_price_map = product_base_price_map or {}
    product_sale_price_map = product_sale_price_map or {}
    channel_base_price_map = channel_base_price_map or {}
    channel_type_map = channel_type_map or {}
    order_items = [
        _c_order_snapshot_item(
            db,
            item,
            applicant=applicant,
            approval_base_price=approval_base_price_map.get(item.id),
            product_base_price=product_base_price_map.get(item.id),
            product_sale_price=product_sale_price_map.get(item.id),
            channel_base_price=channel_base_price_map.get(item.id),
            channel_type=channel_type_map.get(item.id),
        )
        for item in orders
    ]
    total_amount = sum(float(item.amount or 0) for item in orders)
    return {
        "sourceType": "IMPORT_BATCH",
        "sourceTypeLabel": "导入批量审批",
        "approvalType": biz_type,
        "approvalTypeLabel": APPROVAL_BIZ_TYPE_LABELS.get(biz_type, biz_type),
        "orderCount": len(orders),
        "totalAmount": total_amount,
        "orderIds": [item.id for item in orders],
        "orderNos": [item.order_no for item in orders],
        "orderItems": order_items,
        "applicantName": applicant.real_name,
    }


def _first_number_from_map(values: dict[int, float | None] | None, order_ids: list[int]) -> float:
    """Return the first configured numeric batch variable value."""
    values = values or {}
    for order_id in order_ids:
        value = values.get(order_id)
        if value is not None:
            return float(value)
    return 0


def _build_c_order_batch_variables(
    db: Session,
    orders: list[COrder],
    applicant: UnifiedUser,
    *,
    approval_base_price_map: dict[int, float | None] | None = None,
    product_base_price_map: dict[int, float | None] | None = None,
    product_sale_price_map: dict[int, float | None] | None = None,
    channel_base_price_map: dict[int, float | None] | None = None,
) -> dict[str, Any]:
    """Build variables for one unified import-batch C-end order approval."""
    first = orders[0]
    order_ids = [item.id for item in orders]
    return {
        "amount": sum(float(item.amount or 0) for item in orders),
        "orderCount": len(orders),
        "orderIds": order_ids,
        "approvalBasePrice": _first_number_from_map(approval_base_price_map, order_ids),
        "productBasePrice": _first_number_from_map(product_base_price_map, order_ids),
        "productSalePrice": _first_number_from_map(product_sale_price_map, order_ids),
        "channelBasePrice": _first_number_from_map(channel_base_price_map, order_ids),
        "ownerId": first.owner_id,
        "customerId": first.customer_id,
        "orderId": first.id,
        "channelId": first.channel_id,
        "dealPayMethod": first.deal_pay_method,
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
        "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
    }


def _build_c_order_batch_title(biz_type: str, orders: list[COrder]) -> str:
    """Build one approval title for import-batch C-end order approvals."""
    label = APPROVAL_BIZ_TYPE_LABELS.get(biz_type, biz_type)
    first = orders[0]
    return f"{label} - 导入批量{len(orders)}单 - {first.order_no}"


def _build_c_order_low_price_snapshot(
    db: Session,
    item: COrder,
    applicant: UnifiedUser,
    *,
    approval_base_price: float | None,
    product_base_price: float | None,
    product_sale_price: float | None,
    channel_base_price: float | None,
    channel_type: str | None,
) -> dict[str, Any]:
    """Build one C-end low-price deal approval snapshot."""
    owner_name = None
    if item.owner_id is not None:
        owner = db.query(UnifiedUser.real_name).filter(UnifiedUser.id == item.owner_id, UnifiedUser.is_deleted.is_(False)).first()
        owner_name = owner[0] if owner else None
    student_snapshot = item.student_material_snapshot if isinstance(item.student_material_snapshot, dict) else {}
    channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == item.channel_id, SystemOrderChannel.is_deleted.is_(False)).first() if item.channel_id else None
    normalized_channel_type = channel.channel_type if channel else channel_type
    return {
        "orderNo": item.order_no,
        "studentName": item.customer_name,
        "phone": item.phone,
        "idCardNo": student_snapshot.get("idCardNo"),
        "productName": item.product_name,
        "amount": float(item.amount) if item.amount is not None else 0,
        "approvalBasePrice": approval_base_price,
        "productBasePrice": product_base_price,
        "productSalePrice": product_sale_price,
        "channelBasePrice": channel_base_price,
        "dealPayMethod": _deal_pay_method_label(item.deal_pay_method),
        "channelName": channel.channel_name if channel else None,
        "channelCode": channel.channel_code if channel else None,
        "channelTypeLabel": CHANNEL_TYPE_LABELS.get(normalized_channel_type, normalized_channel_type) if normalized_channel_type else None,
        "ownerName": owner_name,
        "applicantName": applicant.real_name,
    }


def _build_c_order_low_price_variables(
    db: Session,
    item: COrder,
    applicant: UnifiedUser,
    *,
    approval_base_price: float | None,
    product_base_price: float | None,
    product_sale_price: float | None,
    channel_base_price: float | None,
) -> dict[str, Any]:
    """Build one C-end low-price deal approval variable payload."""
    return {
        "amount": float(item.amount) if item.amount is not None else 0,
        "approvalBasePrice": approval_base_price or 0,
        "productBasePrice": product_base_price or 0,
        "productSalePrice": product_sale_price or 0,
        "channelBasePrice": channel_base_price or 0,
        "ownerId": item.owner_id,
        "customerId": item.customer_id,
        "orderId": item.id,
        "channelId": item.channel_id,
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
        "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
    }


def _build_c_order_low_price_title(item: COrder) -> str:
    """Build one C-end low-price deal approval title."""
    return f"成交低价审批 - {item.order_no} - {item.customer_name}"


def _deal_pay_method_label(value: str | None) -> str | None:
    """Return the Chinese label for one deal payment method."""
    return {"ONLINE": "在线支付", "SCAN_PAY": "扫码支付", "BANK_TRANSFER": "对公转账", "FREE_SERVICE": "免费服务"}.get(value or "", value)


def _build_c_service_first_snapshot(db: Session, item: COrder, applicant: UnifiedUser) -> dict[str, Any]:
    """Build one C-end service-first approval snapshot."""
    owner_name = None
    if item.owner_id is not None:
        owner = db.query(UnifiedUser.real_name).filter(UnifiedUser.id == item.owner_id, UnifiedUser.is_deleted.is_(False)).first()
        owner_name = owner[0] if owner else None
    student_snapshot = item.student_material_snapshot if isinstance(item.student_material_snapshot, dict) else {}
    return {
        "orderNo": item.order_no,
        "studentName": item.customer_name,
        "phone": item.phone,
        "idCardNo": student_snapshot.get("idCardNo"),
        "productName": item.product_name,
        "amount": float(item.amount) if item.amount is not None else 0,
        "dealPayMethod": item.deal_pay_method,
        "channelName": db.query(SystemOrderChannel.channel_name).filter(SystemOrderChannel.id == item.channel_id).scalar() if item.channel_id else None,
        "serviceFirstReason": item.service_first_reason,
        "serviceFirstAttachmentFiles": item.service_first_attachment_files or [],
        "ownerName": owner_name,
        "applicantName": applicant.real_name,
    }


def _build_c_service_first_variables(db: Session, item: COrder, applicant: UnifiedUser) -> dict[str, Any]:
    """Build one C-end service-first approval variable payload."""
    return {
        "amount": float(item.amount) if item.amount is not None else 0,
        "ownerId": item.owner_id,
        "customerId": item.customer_id,
        "orderId": item.id,
        "channelId": item.channel_id,
        "dealPayMethod": item.deal_pay_method,
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
        "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
    }


def _build_c_service_first_title(item: COrder) -> str:
    """Build one C-end service-first approval title."""
    return f"先服务后收费审批 - {item.order_no} - {item.customer_name}"


def submit_c_order_import_batch_for_approval(
    db: Session,
    *,
    biz_type: str,
    order_ids: list[int],
    operator: UnifiedUser,
    submit_source: str,
    comment: str | None = None,
    trigger_type: str | None = None,
    approval_base_price_map: dict[int, float | None] | None = None,
    product_base_price_map: dict[int, float | None] | None = None,
    product_sale_price_map: dict[int, float | None] | None = None,
    channel_base_price_map: dict[int, float | None] | None = None,
    channel_type_map: dict[int, str | None] | None = None,
) -> ApprovalInstance:
    """Create one unified approval instance for imported C-end orders of the same type."""
    if biz_type not in {"crm_c_order_low_price", "crm_c_free_service", "crm_c_service_first"}:
        raise AppError("APPROVAL-C-ORDER-BATCH-001", "不支持的批量审批类型", 400)
    unique_order_ids = [int(order_id) for order_id in dict.fromkeys(order_ids) if order_id]
    if not unique_order_ids:
        raise AppError("APPROVAL-C-ORDER-BATCH-002", "批量审批订单不能为空", 400)
    orders = (
        db.query(COrder)
        .filter(COrder.id.in_(unique_order_ids), COrder.is_deleted.is_(False))
        .order_by(COrder.id.asc())
        .all()
    )
    if len(orders) != len(unique_order_ids):
        raise AppError("APPROVAL-C-ORDER-BATCH-404", "部分批量审批订单不存在", 404)
    running = (
        db.query(ApprovalInstance.id)
        .filter(
            ApprovalInstance.biz_type == biz_type,
            ApprovalInstance.biz_id.in_(unique_order_ids),
            ApprovalInstance.status == "RUNNING",
            ApprovalInstance.is_deleted.is_(False),
        )
        .first()
    )
    if running is not None:
        raise AppError("APPROVAL-C-ORDER-BATCH-003", "导入订单中存在审批进行中的订单", 409)

    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == biz_type,
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("APPROVAL-C-ORDER-BATCH-004", f"未找到启用中的{APPROVAL_BIZ_TYPE_LABELS.get(biz_type, '')}定义", 400)
    version = _get_version_or_404(db, definition.current_version_id)
    validate_approval_dsl(version.dsl_json)
    applicant = operator
    first_order = orders[0]
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type=biz_type,
        biz_id=first_order.id,
        biz_code=first_order.order_no,
        title=_build_c_order_batch_title(biz_type, orders),
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source=submit_source,
        snapshot_json=_build_c_order_batch_snapshot(
            db,
            orders,
            applicant,
            biz_type=biz_type,
            approval_base_price_map=approval_base_price_map,
            product_base_price_map=product_base_price_map,
            product_sale_price_map=product_sale_price_map,
            channel_base_price_map=channel_base_price_map,
            channel_type_map=channel_type_map,
        ),
        variables_json=_build_c_order_batch_variables(
            db,
            orders,
            applicant,
            approval_base_price_map=approval_base_price_map,
            product_base_price_map=product_base_price_map,
            product_sale_price_map=product_sale_price_map,
            channel_base_price_map=channel_base_price_map,
        ),
        latest_action="AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        latest_action_at=_now_iso(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now_iso(),
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(instance)
    db.flush()

    start_node = _get_start_node(version.dsl_json)
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=start_node["key"],
        applicant=applicant,
        operator=operator,
    )
    _create_action_log(
        db,
        instance.id,
        "AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        operator.id,
        operator.real_name,
        None,
        "RUNNING",
        comment,
        extra_json={"triggerType": trigger_type, "submitSource": submit_source, "orderIds": unique_order_ids},
    )
    for order in orders:
        if biz_type == "crm_c_free_service":
            order.free_service_approval_instance_id = instance.id
        elif biz_type == "crm_c_service_first":
            order.service_first_approval_instance_id = instance.id
        db.add(order)
    service_first_notify_instance: ApprovalInstance | None = None
    if runtime["finished"]:
        _finish_contract_instance(db, instance, "APPROVED", operator)
        if biz_type == "crm_c_service_first":
            service_first_notify_instance = instance
    else:
        for order in orders:
            if biz_type == "crm_c_free_service":
                _sync_c_free_service_approval_state(db, order, approval_status="PENDING_REVIEW", operator_id=operator.id)
            elif biz_type == "crm_c_service_first":
                _sync_c_service_first_approval_state(db, order, approval_status="PENDING_REVIEW", operator_id=operator.id)
        _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=operator.id)
    db.add(instance)
    db.commit()
    db.refresh(instance)
    if service_first_notify_instance is not None:
        _notify_service_first_approval_deal_success_after_commit(db, service_first_notify_instance, operator)
    if is_feishu_approval_enabled():
        sync_log = _create_sync_log(
            db,
            instance.id,
            direction="OUTBOUND",
            event_type="FEISHU_INSTANCE_CREATE",
            request_payload={"instanceId": instance.id, "runtimeFinished": runtime["finished"]},
            response_payload=None,
            status="PENDING",
        )
        try:
            pending_tasks = _get_instance_pending_tasks(db, instance.id)
            feishu_result = sync_feishu_approval_instance(db, instance=instance, applicant=applicant, tasks=pending_tasks)
            sync_log.response_payload = feishu_result
            sync_log.status = "SUCCESS"
            db.add(sync_log)
            db.commit()
            db.refresh(instance)
        except Exception as exc:
            sync_log.response_payload = {"message": str(exc)}
            sync_log.status = "FAILED"
            instance.status = "SYNC_FAILED"
            instance.updated_by = operator.id
            db.add(sync_log)
            db.add(instance)
            db.commit()
            raise
    return instance


def _build_c_order_fund_ledger_snapshot(db: Session, item: COrder, applicant: UnifiedUser) -> dict[str, Any]:
    """Build one C-end order fund-ledger confirmation approval snapshot."""
    ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == item.fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
    channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == item.channel_id, SystemOrderChannel.is_deleted.is_(False)).first() if item.channel_id else None
    student_snapshot = item.student_material_snapshot if isinstance(item.student_material_snapshot, dict) else {}
    ledger_snapshot = item.fund_ledger_snapshot if isinstance(item.fund_ledger_snapshot, dict) else {}
    return {
        "orderNo": item.order_no,
        "studentName": item.customer_name,
        "phone": item.phone,
        "idCardNo": student_snapshot.get("idCardNo"),
        "productName": item.product_name,
        "amount": float(item.amount) if item.amount is not None else 0,
        "dealPayMethod": _deal_pay_method_label(item.deal_pay_method),
        "channelName": channel.channel_name if channel else None,
        "channelCode": channel.channel_code if channel else None,
        "channelTypeLabel": CHANNEL_TYPE_LABELS.get(channel.channel_type, channel.channel_type) if channel else None,
        "ledgerNo": ledger.ledger_no if ledger else ledger_snapshot.get("ledgerNo"),
        "ledgerAmount": float(ledger.amount) if ledger and ledger.amount is not None else ledger_snapshot.get("amount"),
        "ledgerUnsettledAmount": float(ledger.unsettled_amount) if ledger and ledger.unsettled_amount is not None else ledger_snapshot.get("unsettledAmount"),
        "ledgerCounterpartyName": ledger.counterparty_name if ledger else ledger_snapshot.get("counterpartyName"),
        "ledgerAccountName": ledger.account_name if ledger else ledger_snapshot.get("accountName"),
        "ledgerAccountNoMasked": ledger.account_no_masked if ledger else ledger_snapshot.get("accountNoMasked"),
        "ledgerTransactionNo": ledger.transaction_no if ledger else ledger_snapshot.get("transactionNo"),
        "receiptAccountName": (item.receipt_account_snapshot or {}).get("accountName") if isinstance(item.receipt_account_snapshot, dict) else None,
        "applicantName": applicant.real_name,
    }


def _build_c_order_fund_ledger_variables(db: Session, item: COrder, applicant: UnifiedUser) -> dict[str, Any]:
    """Build one C-end order fund-ledger confirmation approval variable payload."""
    return {
        "amount": float(item.amount) if item.amount is not None else 0,
        "ownerId": item.owner_id,
        "customerId": item.customer_id,
        "orderId": item.id,
        "channelId": item.channel_id,
        "fundLedgerId": item.fund_ledger_id,
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
        "applicantRoleCodes": _resolve_user_role_codes(db, applicant.id),
    }


def _build_c_order_fund_ledger_title(item: COrder) -> str:
    """Build one C-end order fund-ledger confirmation approval title."""
    return f"订单流水确认审批 - {item.order_no} - {item.customer_name}"


def _sync_contract_approval_state(
    db: Session,
    contract: Contract,
    *,
    approval_status: str,
    operator_id: int | None,
) -> None:
    """Persist contract approval state using current compatible business fields."""
    contract.updated_by = operator_id
    if approval_status == "PENDING_REVIEW":
        contract.status = "PENDING_REVIEW"
    elif approval_status == "APPROVED":
        contract.status = "APPROVED"
    elif approval_status in {"REJECTED", "CANCELED"}:
        contract.status = "DRAFT"
    db.add(contract)


def _sync_c_contract_approval_state(
    db: Session,
    contract: CContract,
    *,
    approval_status: str,
    operator_id: int | None,
) -> None:
    """Persist C-end contract approval state."""
    contract.updated_by = operator_id
    if approval_status == "PENDING_REVIEW":
        contract.status = "PENDING_REVIEW"
    elif approval_status == "APPROVED":
        contract.status = "APPROVED"
        contract.approved_at = _now_iso()
    elif approval_status in {"REJECTED", "CANCELED"}:
        contract.status = "DRAFT"
        contract.approved_at = None
    db.add(contract)


def _sync_c_free_service_approval_state(
    db: Session,
    order: COrder,
    *,
    approval_status: str,
    operator_id: int | None,
) -> None:
    """Persist C-end free service approval state on the order."""
    order.updated_by = operator_id
    if approval_status == "PENDING_REVIEW":
        order.free_service_approval_status = "APPROVING"
    elif approval_status == "APPROVED":
        order.free_service_approval_status = "APPROVED"
        from app.services.crm_c import ensure_c_order_effective_side_effects

        operator = db.query(UnifiedUser).filter(UnifiedUser.id == operator_id).first() if operator_id else None
        ensure_c_order_effective_side_effects(db, order, operator, source="FREE_SERVICE_APPROVED")
    elif approval_status == "REJECTED":
        order.free_service_approval_status = "APPROVAL_REJECTED"
        _delete_c_order_after_creation_approval_finished(
            db,
            order,
            reason="免费服务审批被驳回，系统自动删除订单",
            operator_id=operator_id,
        )
    elif approval_status == "CANCELED":
        order.free_service_approval_status = "CANCELED"
        _delete_c_order_after_creation_approval_finished(
            db,
            order,
            reason="免费服务审批被撤回，系统自动删除订单",
            operator_id=operator_id,
        )
    db.add(order)


def _sync_c_service_first_approval_state(
    db: Session,
    order: COrder,
    *,
    approval_status: str,
    operator_id: int | None,
) -> None:
    """Persist C-end service-first approval state and apply approved effects."""
    order.updated_by = operator_id
    if approval_status == "PENDING_REVIEW":
        order.service_first_approval_status = "APPROVING"
    elif approval_status == "APPROVED":
        from app.services.finance import activate_service_first_order

        order.service_first_approval_status = "APPROVED"
        order.service_first_approved_at = datetime.now(UTC)
        operator = db.query(UnifiedUser).filter(UnifiedUser.id == operator_id).first() if operator_id else None
        activate_service_first_order(db, order, operator)
    elif approval_status == "REJECTED":
        order.service_first_approval_status = "APPROVAL_REJECTED"
        _delete_c_order_after_creation_approval_finished(
            db,
            order,
            reason="先服务后收费审批被驳回，系统自动删除订单",
            operator_id=operator_id,
        )
    elif approval_status == "CANCELED":
        order.service_first_approval_status = "CANCELED"
        _delete_c_order_after_creation_approval_finished(
            db,
            order,
            reason="先服务后收费审批被撤回，系统自动删除订单",
            operator_id=operator_id,
        )
    db.add(order)


def _sync_c_order_low_price_approval_state(
    db: Session,
    order: COrder,
    *,
    approval_status: str,
    operator_id: int | None,
    approval_instance_id: int | None = None,
) -> None:
    """Apply C-end low-price approval side effects after the approval finishes."""
    order.updated_by = operator_id
    if approval_status == "APPROVED":
        from app.services.crm_c import ensure_c_order_effective_side_effects, sync_c_order_low_price_effect_status

        operator = db.query(UnifiedUser).filter(UnifiedUser.id == operator_id).first() if operator_id else None
        sync_c_order_low_price_effect_status(
            db,
            order,
            approved_low_price_instance_id=approval_instance_id,
        )
        student = ensure_c_order_effective_side_effects(
            db,
            order,
            operator,
            source="LOW_PRICE_APPROVED",
            approved_low_price_instance_id=approval_instance_id,
        )
        if student is not None:
            from app.services.hanlian_academy_sync import sync_paid_order_to_hanlian_academy

            sync_paid_order_to_hanlian_academy(db, order, student, operator)
    elif approval_status == "REJECTED":
        operator = db.query(UnifiedUser).filter(UnifiedUser.id == operator_id).first() if operator_id else None
        from app.services.crm_c import LOW_PRICE_REJECTED_EFFECT_REASON

        order.order_effect_status = "INVALID"
        order.order_effect_reason = LOW_PRICE_REJECTED_EFFECT_REASON
        if operator is not None:
            from app.services.c_order_refunds import create_low_price_rejected_auto_refund

            create_low_price_rejected_auto_refund(db, order, operator)
        if order.payment_status in {"PAID", "PARTIAL", "REFUNDED"}:
            _cancel_c_order_after_creation_approval_finished(
                db,
                order,
                reason="成交低价审批被驳回，系统自动取消订单",
                operator_id=operator_id,
            )
        else:
            _delete_c_order_after_creation_approval_finished(
                db,
                order,
                reason="成交低价审批被驳回，系统自动删除订单",
                operator_id=operator_id,
            )
    elif approval_status == "CANCELED":
        from app.services.crm_c import LOW_PRICE_CANCELED_EFFECT_REASON, LOW_PRICE_PENDING_EFFECT_REASON

        if order.order_effect_status == "PENDING_APPROVAL" and order.order_effect_reason == LOW_PRICE_PENDING_EFFECT_REASON:
            order.order_effect_status = "INVALID"
            order.order_effect_reason = LOW_PRICE_CANCELED_EFFECT_REASON
        if order.payment_status in {"PAID", "PARTIAL", "REFUNDED"}:
            _cancel_c_order_after_creation_approval_finished(
                db,
                order,
                reason="成交低价审批被撤回，系统自动取消订单",
                operator_id=operator_id,
            )
        else:
            _delete_c_order_after_creation_approval_finished(
                db,
                order,
                reason="成交低价审批被撤回，系统自动删除订单",
                operator_id=operator_id,
            )
    db.add(order)


def _delete_c_order_after_creation_approval_finished(
    db: Session,
    order: COrder,
    *,
    reason: str,
    operator_id: int | None,
) -> None:
    """Soft delete an order after its creation approval is rejected or canceled."""
    if order.is_deleted:
        return
    now = datetime.now(UTC)
    before_snapshot = order_status_snapshot(order)
    actor_id = operator_id or order.updated_by
    order.status = "CANCELLED"
    order.payment_status = "CANCELLED"
    order.canceled_at = now
    order.cancel_reason = reason
    order.expire_at = order.expire_at or now
    order.order_effect_status = "INVALID"
    order.order_effect_reason = order.order_effect_reason or "APPROVAL_REJECTED"
    order.is_deleted = True
    order.updated_by = actor_id
    db.add(order)
    (
        db.query(CPaymentOrder)
        .filter(
            CPaymentOrder.order_id == order.id,
            CPaymentOrder.status.in_(["INIT", "QR_CREATED", "WAIT_PAY"]),
        )
        .update(
            {
                "status": "CANCELLED",
                "updated_by": actor_id,
            },
            synchronize_session=False,
        )
    )
    (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id == order.id, COrderFeeItem.is_deleted.is_(False))
        .update({"is_deleted": True, "updated_by": actor_id}, synchronize_session=False)
    )
    (
        db.query(COrderSkuItem)
        .filter(COrderSkuItem.order_id == order.id, COrderSkuItem.is_deleted.is_(False))
        .update({"is_deleted": True, "updated_by": actor_id}, synchronize_session=False)
    )
    (
        db.query(CContract)
        .filter(CContract.order_id == order.id, CContract.is_deleted.is_(False))
        .update(
            {
                "status": "DRAFT",
                "approved_at": None,
                "is_deleted": True,
                "updated_by": actor_id,
            },
            synchronize_session=False,
        )
    )
    record_c_order_event(
        db,
        order,
        event_type="ORDER_CANCELED",
        title="订单已取消",
        content=reason,
        before=before_snapshot,
        operator_type="SYSTEM",
        operator_id=actor_id,
        source="APPROVAL",
        source_table="approval_instances",
        source_id=order.low_price_approval_instance_id,
        occurred_at=now,
    )


def _cancel_c_order_after_creation_approval_finished(
    db: Session,
    order: COrder,
    *,
    reason: str,
    operator_id: int | None,
) -> None:
    """Cancel a paid order after its creation approval is rejected or canceled."""
    if order.status in {"CANCELLED", "CANCELED"} or order.payment_status in {"CANCELLED", "CANCELED"}:
        return
    now = datetime.now(UTC)
    before_snapshot = order_status_snapshot(order)
    order.status = "CANCELLED"
    order.canceled_at = now
    order.cancel_reason = reason
    order.expire_at = order.expire_at or now
    order.updated_by = operator_id or order.updated_by
    db.add(order)
    record_c_order_event(
        db,
        order,
        event_type="ORDER_CANCELED",
        title="订单已取消",
        content=reason,
        before=before_snapshot,
        operator_type="SYSTEM",
        operator_id=operator_id or order.updated_by,
        source="APPROVAL",
        source_table="approval_instances",
        source_id=order.low_price_approval_instance_id,
        occurred_at=now,
    )


def _notify_service_first_deal_success_after_commit(db: Session, order_id: int, operator: UnifiedUser) -> None:
    """Send Feishu deal success card after a service-first approval transaction commits."""
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        return
    from app.services.feishu_deal_success import TRIGGER_SERVICE_FIRST_APPROVED, notify_c_order_deal_success

    try:
        notify_c_order_deal_success(db, order, trigger_scene=TRIGGER_SERVICE_FIRST_APPROVED, operator=operator)
        db.commit()
    except Exception:
        db.rollback()


def _notify_service_first_approval_deal_success_after_commit(db: Session, instance: ApprovalInstance, operator: UnifiedUser) -> None:
    """Send Feishu deal success card after a service-first approval instance is approved."""
    order_ids = _order_ids_from_snapshot(instance)
    if _is_import_batch_instance(instance):
        from app.services.feishu_deal_success import TRIGGER_IMPORT_BATCH_SERVICE_FIRST_APPROVED, notify_c_order_import_batch_deal_success

        orders = (
            db.query(COrder)
            .filter(COrder.id.in_(order_ids or [-1]), COrder.is_deleted.is_(False))
            .order_by(COrder.id.asc())
            .all()
        )
        try:
            notify_c_order_import_batch_deal_success(
                db,
                orders,
                trigger_scene=TRIGGER_IMPORT_BATCH_SERVICE_FIRST_APPROVED,
                operator=operator,
                event_key=f"c_order_deal_success:service_first_batch:{instance.id}",
            )
            db.commit()
        except Exception:
            db.rollback()
        return
    for order_id in order_ids:
        _notify_service_first_deal_success_after_commit(db, order_id, operator)


def _sync_c_order_fund_ledger_approval_state(
    db: Session,
    order: COrder,
    *,
    approval_status: str,
    operator_id: int | None,
) -> None:
    """Persist C-end order fund-ledger approval state and apply approved payment effects."""
    order.updated_by = operator_id
    if approval_status == "PENDING_REVIEW":
        order.fund_ledger_approval_status = "APPROVING"
    elif approval_status == "APPROVED":
        from app.services.crm_c import c_order_fund_ledger_match_amount
        from app.services.finance import allocate_order_bank_transfer_ledger

        operator = db.query(UnifiedUser).filter(UnifiedUser.id == operator_id).first() if operator_id else None
        if operator is None:
            raise AppError("APPROVAL-C-ORDER-FUND-LEDGER-OPERATOR-001", "审批操作人不存在，无法确认订单流水", 400)
        if order.fund_ledger_id is None:
            raise AppError("APPROVAL-C-ORDER-FUND-LEDGER-LEDGER-001", "订单未关联待确认流水", 400)
        channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == order.channel_id, SystemOrderChannel.is_deleted.is_(False)).first() if order.channel_id else None
        allocate_order_bank_transfer_ledger(
            db,
            order,
            channel,
            fund_ledger_id=order.fund_ledger_id,
            allocated_amount=c_order_fund_ledger_match_amount(order),
            current_user=operator,
            remark=f"订单流水确认审批通过【{order.order_no}】",
            commit=False,
        )
        order.fund_ledger_approval_status = "APPROVED"
    elif approval_status == "REJECTED":
        order.fund_ledger_approval_status = "APPROVAL_REJECTED"
    elif approval_status == "CANCELED":
        order.fund_ledger_approval_status = "CANCELED"
    db.add(order)


def _create_cc_records(
    db: Session,
    *,
    instance_id: int,
    cc_rule: dict[str, Any] | None,
    applicant: UnifiedUser,
    operator_id: int | None,
) -> int:
    """Create CC records from one cc rule while avoiding duplicate active rows."""
    if not isinstance(cc_rule, dict):
        return 0
    created_count = 0
    for user_id in _resolve_assignee_user_ids(db, cc_rule, applicant):
        exists = (
            db.query(ApprovalCcRecord.id)
            .filter(
                ApprovalCcRecord.instance_id == instance_id,
                ApprovalCcRecord.user_id == user_id,
                ApprovalCcRecord.is_deleted.is_(False),
            )
            .first()
        )
        if exists is not None:
            continue
        db.add(
            ApprovalCcRecord(
                instance_id=instance_id,
                user_id=user_id,
                status="UNREAD",
                created_by=operator_id,
                updated_by=operator_id,
            )
        )
        created_count += 1
    return created_count


def _build_approval_detail_link(instance_id: int) -> str:
    """Build the internal approval todo route used by pending task notifications."""
    return f"/approval/todo?instanceId={instance_id}"


def _build_approval_instance_detail_link(instance_id: int) -> str:
    """Build the internal approval instance route used by result notifications."""
    return f"/approval/instances?instanceId={instance_id}"


def _has_site_task_notification(db: Session, task_id: int) -> bool:
    """Return whether one pending approval task already has a site notification."""
    return (
        db.query(Notification.id)
        .filter(
            Notification.message_type == "APPROVAL",
            Notification.biz_type == APPROVAL_TASK_NOTIFICATION_BIZ_TYPE,
            Notification.biz_id == task_id,
            Notification.is_deleted.is_(False),
        )
        .first()
        is not None
    )


def _create_task_site_notification(
    db: Session,
    *,
    instance: ApprovalInstance,
    task: ApprovalTask,
    applicant: UnifiedUser,
    operator_id: int | None,
) -> None:
    """Create one site notification for a pending approval task."""
    if task.assignee_id is None or _has_site_task_notification(db, task.id):
        return
    create_notification(
        db,
        message_type="APPROVAL",
        title=f"待审批：{instance.title}",
        content=f"{applicant.real_name} 提交的 {instance.title} 需要你处理，当前节点：{task.node_name}",
        receiver_id=task.assignee_id,
        sender_id=applicant.id,
        biz_type=APPROVAL_TASK_NOTIFICATION_BIZ_TYPE,
        biz_id=task.id,
        link_url=_build_approval_detail_link(instance.id),
        operator_id=operator_id,
    )


def _notify_pending_approval_tasks(
    db: Session,
    *,
    instance: ApprovalInstance,
    applicant: UnifiedUser,
    operator_id: int | None,
) -> None:
    """Create site notifications for all unnotified pending approval tasks."""
    db.flush()
    for task in _get_instance_pending_tasks(db, instance.id):
        _create_task_site_notification(
            db,
            instance=instance,
            task=task,
            applicant=applicant,
            operator_id=operator_id,
        )


def _create_rejected_result_notification(
    db: Session,
    *,
    instance: ApprovalInstance,
    applicant: UnifiedUser,
    operator: UnifiedUser,
    reason: str | None,
) -> None:
    """Notify the applicant after an approval instance is rejected."""
    normalized_reason = _normalize_text(reason) or "未填写驳回原因"
    notification = create_notification(
        db,
        message_type="APPROVAL",
        title=f"审批被驳回：{instance.title}",
        content=f"你提交的 {instance.title} 已被 {operator.real_name} 驳回，驳回原因：{normalized_reason}",
        receiver_id=applicant.id,
        sender_id=operator.id,
        biz_type="approval_instance",
        biz_id=instance.id,
        link_url=_build_approval_instance_detail_link(instance.id),
        operator_id=operator.id,
    )
    try:
        send_feishu_notification(db, notification)
    except Exception:
        # 飞书发送失败已写入投递日志，不阻断审批驳回主流程。
        return


def _next_runtime_steps(
    *,
    db: Session,
    instance: ApprovalInstance,
    version: ApprovalDefinitionVersion,
    current_node_key: str,
    applicant: UnifiedUser,
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Advance runtime after one node has completed."""
    dsl_json = _normalize_approval_dsl(version.dsl_json)
    nodes = _node_map(dsl_json)
    next_keys = _edge_targets(dsl_json, current_node_key)
    while next_keys:
        next_node = nodes.get(next_keys[0])
        if next_node is None:
            raise AppError("APPROVAL-RUNTIME-001", "流程节点配置异常", 500)
        next_type = next_node.get("type")
        if next_type == "end":
            _create_cc_records(
                db,
                instance_id=instance.id,
                cc_rule=next_node.get("ccRule"),
                applicant=applicant,
                operator_id=operator.id,
            )
            instance.status = "APPROVED"
            instance.current_node_key = next_node["key"]
            instance.current_node_name = next_node.get("name")
            instance.latest_action = "APPROVE"
            instance.latest_action_at = _now_iso()
            instance.finished_at = instance.latest_action_at
            db.add(instance)
            return {"finished": True, "nextNode": next_node}
        if next_type == "cc":
            _create_cc_records(
                db,
                instance_id=instance.id,
                cc_rule=next_node.get("ccRule"),
                applicant=applicant,
                operator_id=operator.id,
            )
            next_keys = _edge_targets(dsl_json, next_node["key"])
            continue
        if next_type == "condition":
            selected_target = None
            for branch in next_node.get("branches", []):
                if branch.get("isDefault"):
                    if selected_target is None:
                        selected_target = branch.get("targetNodeKey")
                    continue
                if _evaluate_condition_group(branch.get("conditionGroup", {}), instance.variables_json):
                    selected_target = branch.get("targetNodeKey")
                    break
            if selected_target is None:
                raise AppError("APPROVAL-RUNTIME-002", "条件节点未命中任何分支", 400)
            next_keys = [selected_target]
            continue
        if next_type == "parallel":
            branch_targets = _edge_targets(dsl_json, next_node["key"])
            if not branch_targets:
                raise AppError("APPROVAL-RUNTIME-003", "并行节点缺少下游分支", 400)
            instance.current_node_key = next_node["key"]
            instance.current_node_name = next_node.get("name")
            db.add(instance)
            auto_completed_count = 0
            for sequence_no, branch_key in enumerate(branch_targets, start=1):
                branch_node = nodes.get(branch_key)
                if branch_node is None or branch_node.get("type") != "approval":
                    raise AppError("APPROVAL-RUNTIME-004", "并行分支仅支持审批节点", 400)
                assignee_ids = _resolve_assignee_user_ids(db, branch_node.get("assigneeRule", {}), applicant)
                if not assignee_ids:
                    raise AppError("APPROVAL-RUNTIME-005", f"节点 {branch_node['name']} 未解析到审批人", 400)
                task_result = _create_approval_tasks_for_node(
                    db,
                    instance=instance,
                    node=branch_node,
                    assignee_ids=assignee_ids,
                    sequence_no=sequence_no,
                    applicant=applicant,
                    operator=operator,
                )
                if task_result["completed"]:
                    auto_completed_count += 1
            if auto_completed_count == len(branch_targets):
                next_keys = []
                for branch_key in branch_targets:
                    next_keys.extend(_edge_targets(dsl_json, branch_key))
                continue
            return {"finished": False, "nextNode": next_node}
        if next_type == "approval":
            assignee_ids = _resolve_assignee_user_ids(db, next_node.get("assigneeRule", {}), applicant)
            if not assignee_ids:
                raise AppError("APPROVAL-RUNTIME-006", f"节点 {next_node['name']} 未解析到审批人", 400)
            instance.current_node_key = next_node["key"]
            instance.current_node_name = next_node.get("name")
            db.add(instance)
            task_result = _create_approval_tasks_for_node(
                db,
                instance=instance,
                node=next_node,
                assignee_ids=assignee_ids,
                sequence_no=1,
                applicant=applicant,
                operator=operator,
            )
            if task_result["completed"]:
                next_keys = _edge_targets(dsl_json, next_node["key"])
                continue
            return {"finished": False, "nextNode": next_node}
        raise AppError("APPROVAL-RUNTIME-007", "当前节点类型不支持继续流转", 400)
    raise AppError("APPROVAL-RUNTIME-008", "流程不存在有效下游节点", 400)


def submit_contract_for_approval(
    db: Session,
    *,
    contract_id: int,
    operator: UnifiedUser,
    submit_source: str,
    comment: str | None = None,
    trigger_type: str | None = None,
) -> ApprovalInstance:
    """Create a contract approval instance and first task."""
    contract = (
        db.query(Contract)
        .filter(Contract.id == contract_id, Contract.is_deleted.is_(False))
        .first()
    )
    if contract is None:
        raise AppError("APPROVAL-CONTRACT-404", "合同不存在", 404)
    latest_instance = _get_latest_biz_approval_instance(
        db,
        biz_type="crm_contract",
        biz_id=contract.id,
    )
    if latest_instance is not None and latest_instance.status == "RUNNING":
        raise AppError("APPROVAL-CONTRACT-001", "该合同已有审批进行中", 409)
    if latest_instance is not None and latest_instance.status == "APPROVED":
        raise AppError("APPROVAL-CONTRACT-003", "该合同审批已通过，不允许再次发起审批", 409)
    product_count = (
        db.query(ContractProduct.id)
        .filter(ContractProduct.contract_id == contract.id, ContractProduct.is_deleted.is_(False))
        .count()
    )
    if product_count == 0:
        raise AppError("APPROVAL-CONTRACT-PRODUCT-001", "请先配置合同签约产品和渠道底价", 400)

    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == "crm_contract",
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("APPROVAL-CONTRACT-002", "未找到启用中的合同审批定义", 400)
    version = _get_version_or_404(db, definition.current_version_id)
    validate_approval_dsl(version.dsl_json)
    applicant = operator
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type="crm_contract",
        biz_id=contract.id,
        biz_code=contract.contract_no,
        title=_build_contract_title(contract),
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source=submit_source,
        snapshot_json=_build_contract_snapshot(db, contract, applicant),
        variables_json=_build_contract_variables(db, contract, applicant),
        latest_action="AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        latest_action_at=_now_iso(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now_iso(),
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(instance)
    db.flush()

    start_node = _get_start_node(version.dsl_json)
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=start_node["key"],
        applicant=applicant,
        operator=operator,
    )

    _create_action_log(
        db,
        instance.id,
        "AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        operator.id,
        operator.real_name,
        None,
        "RUNNING",
        comment,
        extra_json={"triggerType": trigger_type, "submitSource": submit_source},
    )
    if runtime["finished"]:
        _finish_contract_instance(db, instance, "APPROVED", operator)
    else:
        _sync_contract_approval_state(
            db,
            contract,
            approval_status="PENDING_REVIEW",
            operator_id=operator.id,
        )
        _notify_pending_approval_tasks(
            db,
            instance=instance,
            applicant=applicant,
            operator_id=operator.id,
        )
    db.add(instance)
    db.commit()
    db.refresh(instance)

    if is_feishu_approval_enabled():
        sync_log = _create_sync_log(
            db,
            instance.id,
            direction="OUTBOUND",
            event_type="FEISHU_INSTANCE_CREATE",
            request_payload={"instanceId": instance.id, "runtimeFinished": runtime["finished"]},
            response_payload=None,
            status="PENDING",
        )
        try:
            pending_tasks = _get_instance_pending_tasks(db, instance.id)
            feishu_result = sync_feishu_approval_instance(
                db,
                instance=instance,
                applicant=applicant,
                tasks=pending_tasks,
            )
            sync_log.response_payload = feishu_result
            sync_log.status = "SUCCESS"
            db.add(sync_log)
            db.commit()
            db.refresh(instance)
        except Exception as exc:
            sync_log.response_payload = {"message": str(exc)}
            sync_log.status = "FAILED"
            instance.status = "SYNC_FAILED"
            instance.updated_by = operator.id
            db.add(sync_log)
            db.add(instance)
            db.commit()
            raise
    return instance


def submit_c_contract_for_approval(
    db: Session,
    *,
    contract_id: int,
    operator: UnifiedUser,
    submit_source: str,
    comment: str | None = None,
    trigger_type: str | None = None,
) -> ApprovalInstance:
    """Create a C-end electronic contract approval instance and first task."""
    contract = (
        db.query(CContract)
        .filter(CContract.id == contract_id, CContract.is_deleted.is_(False))
        .first()
    )
    if contract is None:
        raise AppError("APPROVAL-C-CONTRACT-404", "C端合同不存在", 404)
    latest_instance = _get_latest_biz_approval_instance(db, biz_type="crm_c_contract", biz_id=contract.id)
    if latest_instance is not None and latest_instance.status == "RUNNING":
        raise AppError("APPROVAL-C-CONTRACT-001", "该C端合同已有审批进行中", 409)
    if latest_instance is not None and latest_instance.status == "APPROVED":
        raise AppError("APPROVAL-C-CONTRACT-003", "该C端合同审批已通过，不允许再次发起审批", 409)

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
        raise AppError("APPROVAL-C-CONTRACT-002", "未找到启用中的C端合同审批定义", 400)
    version = _get_version_or_404(db, definition.current_version_id)
    validate_approval_dsl(version.dsl_json)
    applicant = operator
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type="crm_c_contract",
        biz_id=contract.id,
        biz_code=contract.contract_no,
        title=_build_c_contract_title(contract),
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source=submit_source,
        snapshot_json=_build_c_contract_snapshot(db, contract, applicant),
        variables_json=_build_c_contract_variables(db, contract, applicant),
        latest_action="AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        latest_action_at=_now_iso(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now_iso(),
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(instance)
    db.flush()

    start_node = _get_start_node(version.dsl_json)
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=start_node["key"],
        applicant=applicant,
        operator=operator,
    )
    _create_action_log(
        db,
        instance.id,
        "AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        operator.id,
        operator.real_name,
        None,
        "RUNNING",
        comment,
        extra_json={"triggerType": trigger_type, "submitSource": submit_source},
    )
    if runtime["finished"]:
        _finish_contract_instance(db, instance, "APPROVED", operator)
    else:
        _sync_c_contract_approval_state(db, contract, approval_status="PENDING_REVIEW", operator_id=operator.id)
        _notify_pending_approval_tasks(
            db,
            instance=instance,
            applicant=applicant,
            operator_id=operator.id,
        )
    db.add(instance)
    db.commit()
    db.refresh(instance)

    if is_feishu_approval_enabled():
        sync_log = _create_sync_log(
            db,
            instance.id,
            direction="OUTBOUND",
            event_type="FEISHU_INSTANCE_CREATE",
            request_payload={"instanceId": instance.id, "runtimeFinished": runtime["finished"]},
            response_payload=None,
            status="PENDING",
        )
        try:
            pending_tasks = _get_instance_pending_tasks(db, instance.id)
            feishu_result = sync_feishu_approval_instance(
                db,
                instance=instance,
                applicant=applicant,
                tasks=pending_tasks,
            )
            sync_log.response_payload = feishu_result
            sync_log.status = "SUCCESS"
            db.add(sync_log)
            db.commit()
            db.refresh(instance)
        except Exception as exc:
            sync_log.response_payload = {"message": str(exc)}
            sync_log.status = "FAILED"
            instance.status = "SYNC_FAILED"
            instance.updated_by = operator.id
            db.add(sync_log)
            db.add(instance)
            db.commit()
            raise
    return instance


def submit_c_free_service_for_approval(
    db: Session,
    *,
    order_id: int,
    operator: UnifiedUser,
    submit_source: str,
    comment: str | None = None,
    trigger_type: str | None = None,
) -> ApprovalInstance:
    """Create a C-end free service approval instance and first task."""
    order = (
        db.query(COrder)
        .filter(COrder.id == order_id, COrder.is_deleted.is_(False))
        .first()
    )
    if order is None:
        raise AppError("APPROVAL-C-FREE-SERVICE-404", "免费服务订单不存在", 404)
    latest_instance = _get_latest_biz_approval_instance(db, biz_type="crm_c_free_service", biz_id=order.id)
    if latest_instance is not None and latest_instance.status == "RUNNING":
        raise AppError("APPROVAL-C-FREE-SERVICE-001", "该免费服务订单已有审批进行中", 409)
    if latest_instance is not None and latest_instance.status == "APPROVED":
        raise AppError("APPROVAL-C-FREE-SERVICE-003", "该免费服务订单审批已通过，不允许再次发起审批", 409)

    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == "crm_c_free_service",
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("APPROVAL-C-FREE-SERVICE-002", "未找到启用中的免费服务审批定义", 400)
    version = _get_version_or_404(db, definition.current_version_id)
    validate_approval_dsl(version.dsl_json)
    applicant = operator
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type="crm_c_free_service",
        biz_id=order.id,
        biz_code=order.order_no,
        title=_build_c_free_service_title(order),
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source=submit_source,
        snapshot_json=_build_c_free_service_snapshot(db, order, applicant),
        variables_json=_build_c_free_service_variables(db, order, applicant),
        latest_action="AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        latest_action_at=_now_iso(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now_iso(),
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(instance)
    db.flush()

    start_node = _get_start_node(version.dsl_json)
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=start_node["key"],
        applicant=applicant,
        operator=operator,
    )
    _create_action_log(
        db,
        instance.id,
        "AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        operator.id,
        operator.real_name,
        None,
        "RUNNING",
        comment,
        extra_json={"triggerType": trigger_type, "submitSource": submit_source},
    )
    if runtime["finished"]:
        _finish_contract_instance(db, instance, "APPROVED", operator)
    else:
        _sync_c_free_service_approval_state(db, order, approval_status="PENDING_REVIEW", operator_id=operator.id)
        _notify_pending_approval_tasks(
            db,
            instance=instance,
            applicant=applicant,
            operator_id=operator.id,
        )
    db.add(instance)
    db.commit()
    db.refresh(instance)

    if is_feishu_approval_enabled():
        sync_log = _create_sync_log(
            db,
            instance.id,
            direction="OUTBOUND",
            event_type="FEISHU_INSTANCE_CREATE",
            request_payload={"instanceId": instance.id, "runtimeFinished": runtime["finished"]},
            response_payload=None,
            status="PENDING",
        )
        try:
            pending_tasks = _get_instance_pending_tasks(db, instance.id)
            feishu_result = sync_feishu_approval_instance(
                db,
                instance=instance,
                applicant=applicant,
                tasks=pending_tasks,
            )
            sync_log.response_payload = feishu_result
            sync_log.status = "SUCCESS"
            db.add(sync_log)
            db.commit()
            db.refresh(instance)
        except Exception as exc:
            sync_log.response_payload = {"message": str(exc)}
            sync_log.status = "FAILED"
            instance.status = "SYNC_FAILED"
            instance.updated_by = operator.id
            db.add(sync_log)
            db.add(instance)
            db.commit()
            raise
    return instance


def submit_c_order_low_price_for_approval(
    db: Session,
    *,
    order_id: int,
    operator: UnifiedUser,
    submit_source: str,
    comment: str | None = None,
    trigger_type: str | None = None,
    approval_base_price: float | None = None,
    product_base_price: float | None = None,
    product_sale_price: float | None = None,
    channel_base_price: float | None = None,
    channel_type: str | None = None,
) -> ApprovalInstance:
    """Create a C-end low-price deal approval instance and first task."""
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("APPROVAL-C-ORDER-LOW-PRICE-404", "低价成交订单不存在", 404)
    latest_instance = _get_latest_biz_approval_instance(db, biz_type="crm_c_order_low_price", biz_id=order.id)
    if latest_instance is not None and latest_instance.status == "RUNNING":
        raise AppError("APPROVAL-C-ORDER-LOW-PRICE-001", "该订单已有低价审批进行中", 409)
    if latest_instance is not None and latest_instance.status == "APPROVED":
        raise AppError("APPROVAL-C-ORDER-LOW-PRICE-003", "该订单低价审批已通过，不允许再次发起审批", 409)
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == "crm_c_order_low_price",
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("APPROVAL-C-ORDER-LOW-PRICE-002", "未找到启用中的成交低价审批定义", 400)
    version = _get_version_or_404(db, definition.current_version_id)
    validate_approval_dsl(version.dsl_json)
    applicant = operator
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type="crm_c_order_low_price",
        biz_id=order.id,
        biz_code=order.order_no,
        title=_build_c_order_low_price_title(order),
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source=submit_source,
        snapshot_json=_build_c_order_low_price_snapshot(
            db,
            order,
            applicant,
            approval_base_price=approval_base_price,
            product_base_price=product_base_price,
            product_sale_price=product_sale_price,
            channel_base_price=channel_base_price,
            channel_type=channel_type,
        ),
        variables_json=_build_c_order_low_price_variables(
            db,
            order,
            applicant,
            approval_base_price=approval_base_price,
            product_base_price=product_base_price,
            product_sale_price=product_sale_price,
            channel_base_price=channel_base_price,
        ),
        latest_action="AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        latest_action_at=_now_iso(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now_iso(),
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(instance)
    db.flush()
    start_node = _get_start_node(version.dsl_json)
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=start_node["key"],
        applicant=applicant,
        operator=operator,
    )
    _create_action_log(
        db,
        instance.id,
        "AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        operator.id,
        operator.real_name,
        None,
        "RUNNING",
        comment,
        extra_json={"triggerType": trigger_type, "submitSource": submit_source},
    )
    if runtime["finished"]:
        _finish_contract_instance(db, instance, "APPROVED", operator)
    else:
        _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=operator.id)
    db.add(instance)
    db.commit()
    db.refresh(instance)
    if is_feishu_approval_enabled():
        sync_log = _create_sync_log(
            db,
            instance.id,
            direction="OUTBOUND",
            event_type="FEISHU_INSTANCE_CREATE",
            request_payload={"instanceId": instance.id, "runtimeFinished": runtime["finished"]},
            response_payload=None,
            status="PENDING",
        )
        try:
            pending_tasks = _get_instance_pending_tasks(db, instance.id)
            feishu_result = sync_feishu_approval_instance(db, instance=instance, applicant=applicant, tasks=pending_tasks)
            sync_log.response_payload = feishu_result
            sync_log.status = "SUCCESS"
            db.add(sync_log)
            db.commit()
            db.refresh(instance)
        except Exception as exc:
            sync_log.response_payload = {"message": str(exc)}
            sync_log.status = "FAILED"
            instance.status = "SYNC_FAILED"
            instance.updated_by = operator.id
            db.add(sync_log)
            db.add(instance)
            db.commit()
            raise
    return instance


def submit_c_service_first_for_approval(
    db: Session,
    *,
    order_id: int,
    operator: UnifiedUser,
    submit_source: str,
    comment: str | None = None,
    trigger_type: str | None = None,
) -> ApprovalInstance:
    """Create a C-end service-first approval instance and first task."""
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("APPROVAL-C-SERVICE-FIRST-404", "先服务后收费订单不存在", 404)
    latest_instance = _get_latest_biz_approval_instance(db, biz_type="crm_c_service_first", biz_id=order.id)
    if latest_instance is not None and latest_instance.status == "RUNNING":
        raise AppError("APPROVAL-C-SERVICE-FIRST-001", "该订单已有先服务后收费审批进行中", 409)
    if latest_instance is not None and latest_instance.status == "APPROVED":
        raise AppError("APPROVAL-C-SERVICE-FIRST-003", "该订单先服务后收费审批已通过，不允许再次发起审批", 409)
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == "crm_c_service_first",
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("APPROVAL-C-SERVICE-FIRST-002", "未找到启用中的先服务后收费审批定义", 400)
    version = _get_version_or_404(db, definition.current_version_id)
    validate_approval_dsl(version.dsl_json)
    applicant = operator
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type="crm_c_service_first",
        biz_id=order.id,
        biz_code=order.order_no,
        title=_build_c_service_first_title(order),
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source=submit_source,
        snapshot_json=_build_c_service_first_snapshot(db, order, applicant),
        variables_json=_build_c_service_first_variables(db, order, applicant),
        latest_action="AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        latest_action_at=_now_iso(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now_iso(),
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(instance)
    db.flush()
    start_node = _get_start_node(version.dsl_json)
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=start_node["key"],
        applicant=applicant,
        operator=operator,
    )
    _create_action_log(
        db,
        instance.id,
        "AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        operator.id,
        operator.real_name,
        None,
        "RUNNING",
        comment,
        extra_json={"triggerType": trigger_type, "submitSource": submit_source},
    )
    if runtime["finished"]:
        _finish_contract_instance(db, instance, "APPROVED", operator)
    else:
        _sync_c_service_first_approval_state(db, order, approval_status="PENDING_REVIEW", operator_id=operator.id)
        _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=operator.id)
    db.add(instance)
    db.commit()
    db.refresh(instance)
    if runtime["finished"]:
        _notify_service_first_deal_success_after_commit(db, order.id, operator)
    if is_feishu_approval_enabled():
        sync_log = _create_sync_log(
            db,
            instance.id,
            direction="OUTBOUND",
            event_type="FEISHU_INSTANCE_CREATE",
            request_payload={"instanceId": instance.id, "runtimeFinished": runtime["finished"]},
            response_payload=None,
            status="PENDING",
        )
        try:
            pending_tasks = _get_instance_pending_tasks(db, instance.id)
            feishu_result = sync_feishu_approval_instance(db, instance=instance, applicant=applicant, tasks=pending_tasks)
            sync_log.response_payload = feishu_result
            sync_log.status = "SUCCESS"
            db.add(sync_log)
            db.commit()
            db.refresh(instance)
        except Exception as exc:
            sync_log.response_payload = {"message": str(exc)}
            sync_log.status = "FAILED"
            instance.status = "SYNC_FAILED"
            instance.updated_by = operator.id
            db.add(sync_log)
            db.add(instance)
            db.commit()
            raise
    return instance


def submit_c_order_fund_ledger_for_approval(
    db: Session,
    *,
    order_id: int,
    operator: UnifiedUser,
    submit_source: str,
    comment: str | None = None,
    trigger_type: str | None = None,
) -> ApprovalInstance:
    """Create a C-end order fund-ledger confirmation approval instance and first task."""
    order = db.query(COrder).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("APPROVAL-C-ORDER-FUND-LEDGER-404", "订单不存在", 404)
    latest_instance = _get_latest_biz_approval_instance(db, biz_type="crm_c_order_fund_ledger", biz_id=order.id)
    if latest_instance is not None and latest_instance.status == "RUNNING":
        raise AppError("APPROVAL-C-ORDER-FUND-LEDGER-001", "该订单已有流水确认审批进行中", 409)
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == "crm_c_order_fund_ledger",
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("APPROVAL-C-ORDER-FUND-LEDGER-002", "未找到启用中的订单流水确认审批定义", 400)
    version = _get_version_or_404(db, definition.current_version_id)
    validate_approval_dsl(version.dsl_json)
    applicant = operator
    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type="crm_c_order_fund_ledger",
        biz_id=order.id,
        biz_code=order.order_no,
        title=_build_c_order_fund_ledger_title(order),
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source=submit_source,
        snapshot_json=_build_c_order_fund_ledger_snapshot(db, order, applicant),
        variables_json=_build_c_order_fund_ledger_variables(db, order, applicant),
        latest_action="AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        latest_action_at=_now_iso(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now_iso(),
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(instance)
    db.flush()
    start_node = _get_start_node(version.dsl_json)
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=start_node["key"],
        applicant=applicant,
        operator=operator,
    )
    _create_action_log(
        db,
        instance.id,
        "AUTO_SUBMIT" if submit_source == "AUTO" else "SUBMIT",
        operator.id,
        operator.real_name,
        None,
        "RUNNING",
        comment,
        extra_json={"triggerType": trigger_type, "submitSource": submit_source},
    )
    if runtime["finished"]:
        _finish_contract_instance(db, instance, "APPROVED", operator)
    else:
        _sync_c_order_fund_ledger_approval_state(db, order, approval_status="PENDING_REVIEW", operator_id=operator.id)
        _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=operator.id)
    db.add(instance)
    db.commit()
    db.refresh(instance)
    if is_feishu_approval_enabled():
        sync_log = _create_sync_log(
            db,
            instance.id,
            direction="OUTBOUND",
            event_type="FEISHU_INSTANCE_CREATE",
            request_payload={"instanceId": instance.id, "runtimeFinished": runtime["finished"]},
            response_payload=None,
            status="PENDING",
        )
        try:
            pending_tasks = _get_instance_pending_tasks(db, instance.id)
            feishu_result = sync_feishu_approval_instance(db, instance=instance, applicant=applicant, tasks=pending_tasks)
            sync_log.response_payload = feishu_result
            sync_log.status = "SUCCESS"
            db.add(sync_log)
            db.commit()
            db.refresh(instance)
        except Exception as exc:
            sync_log.response_payload = {"message": str(exc)}
            sync_log.status = "FAILED"
            instance.status = "SYNC_FAILED"
            instance.updated_by = operator.id
            db.add(sync_log)
            db.add(instance)
            db.commit()
            raise
    return instance


def _add_contract_validity_years(start: date, years: int) -> date:
    """Return the inclusive contract end date after adding validity years."""
    try:
        return start.replace(year=start.year + years) - timedelta(days=1)
    except ValueError:
        return start.replace(month=2, day=28, year=start.year + years) - timedelta(days=1)


def _activate_approved_contract_period(contract: Contract) -> None:
    """Set contract effective dates when approval is completed."""
    effective_date = datetime.now(UTC).date()
    contract.start_date = effective_date.isoformat()
    if contract.validity_years:
        contract.end_date = _add_contract_validity_years(effective_date, int(contract.validity_years)).isoformat()


def _finish_contract_instance(db: Session, instance: ApprovalInstance, target_status: str, operator: UnifiedUser) -> None:
    """Apply final business state after contract approval finishes."""
    if instance.biz_type == "finance_refund":
        from app.services.c_order_refunds import handle_refund_approval_finished

        handle_refund_approval_finished(db, instance, target_status, operator)
        return
    if instance.biz_type == "finance_rebate":
        from app.services.finance import handle_rebate_approval_finished

        handle_rebate_approval_finished(db, instance, target_status, operator)
        return
    if instance.biz_type == "finance_supplier_expense":
        from app.services.finance import handle_supplier_expense_approval_finished

        handle_supplier_expense_approval_finished(db, instance, target_status, operator)
        return
    if instance.biz_type == "finance_appraisal_fee":
        from app.services.finance import handle_appraisal_fee_approval_finished

        handle_appraisal_fee_approval_finished(db, instance, target_status, operator)
        return
    if instance.biz_type == "finance_invoice":
        from app.services.finance import handle_invoice_approval_finished

        handle_invoice_approval_finished(db, instance, target_status, operator)
        return
    if instance.biz_type == "system_order_channel":
        from app.services.system_order_channel_approval import handle_channel_approval_finished

        handle_channel_approval_finished(db, instance, target_status, operator)
        return
    if instance.biz_type == "crm_c_order_low_price":
        orders = (
            db.query(COrder)
            .filter(COrder.id.in_(_order_ids_from_snapshot(instance)), COrder.is_deleted.is_(False))
            .all()
        )
        for order in orders:
            _sync_c_order_low_price_approval_state(
                db,
                order,
                approval_status=target_status,
                operator_id=operator.id,
                approval_instance_id=instance.id,
            )
        return
    if instance.biz_type == "crm_c_free_service":
        orders = (
            db.query(COrder)
            .filter(COrder.id.in_(_order_ids_from_snapshot(instance)), COrder.is_deleted.is_(False))
            .all()
        )
        for order in orders:
            _sync_c_free_service_approval_state(
                db,
                order,
                approval_status=target_status,
                operator_id=operator.id,
            )
        return
    if instance.biz_type == "crm_c_service_first":
        orders = (
            db.query(COrder)
            .filter(COrder.id.in_(_order_ids_from_snapshot(instance)), COrder.is_deleted.is_(False))
            .all()
        )
        for order in orders:
            _sync_c_service_first_approval_state(
                db,
                order,
                approval_status=target_status,
                operator_id=operator.id,
            )
        return
    if instance.biz_type == "crm_c_order_fund_ledger":
        order = db.query(COrder).filter(COrder.id == instance.biz_id, COrder.is_deleted.is_(False)).first()
        if order is not None:
            _sync_c_order_fund_ledger_approval_state(
                db,
                order,
                approval_status=target_status,
                operator_id=operator.id,
            )
        return
    if instance.biz_type == "crm_c_order_product_change":
        from app.services.c_order_product_changes import handle_product_change_approval_finished

        handle_product_change_approval_finished(db, instance, target_status, operator)
        return
    if instance.biz_type == "crm_c_order_student_replacement":
        from app.services.c_order_student_replacements import handle_student_replacement_approval_finished

        handle_student_replacement_approval_finished(db, instance, target_status, operator)
        return
    if instance.biz_type in {"education_student_basic_change", "education_student_replacement"}:
        from app.services.student_change_applications import handle_student_change_approval_finished

        handle_student_change_approval_finished(db, instance, target_status, operator)
        return
    elif instance.biz_type == "crm_c_contract":
        contract = (
            db.query(CContract)
            .filter(CContract.id == instance.biz_id, CContract.is_deleted.is_(False))
            .first()
        )
        if contract is not None:
            _sync_c_contract_approval_state(
                db,
                contract,
                approval_status=target_status,
                operator_id=operator.id,
            )
        return
    contract = (
        db.query(Contract)
        .filter(Contract.id == instance.biz_id, Contract.is_deleted.is_(False))
        .first()
    )
    if contract is None:
        return
    _sync_contract_approval_state(
        db,
        contract,
        approval_status=target_status,
        operator_id=operator.id,
    )
    if target_status == "APPROVED":
        contract.status = "APPROVED"
        _activate_approved_contract_period(contract)
        if contract.entity_id:
            from app.services.crm import sync_b_contract_channel

            sync_b_contract_channel(db, contract, operator.id)
    db.add(contract)


def list_approval_instances(
    db: Session,
    *,
    biz_type: str | None,
    status: str | None,
    applicant_id: int | None,
    keyword: str | None,
    page: int,
    page_size: int,
    current_user: UnifiedUser | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """List approval instances."""
    query = db.query(ApprovalInstance).filter(ApprovalInstance.is_deleted.is_(False))
    query = _apply_approval_instance_data_scope(query, db, current_user)
    if biz_type:
        query = query.filter(ApprovalInstance.biz_type == biz_type)
    if status:
        query = query.filter(ApprovalInstance.status == status)
    if applicant_id:
        query = query.filter(ApprovalInstance.applicant_id == applicant_id)
    if keyword:
        keyword_like = f"%{keyword}%"
        query = query.filter(
            (ApprovalInstance.instance_no.ilike(keyword_like))
            | (ApprovalInstance.title.ilike(keyword_like))
            | (ApprovalInstance.biz_code.ilike(keyword_like))
        )
    total = query.count()
    rows = (
        query.order_by(ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    applicant_rows = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.id.in_([item.applicant_id for item in rows] or [-1]))
        .all()
    )
    applicant_map = {row.id: row.real_name for row in applicant_rows}
    department_ids = [item.applicant_department_id for item in rows if item.applicant_department_id]
    department_map = {
        row.id: row.name
        for row in db.query(UnifiedDepartment)
        .filter(UnifiedDepartment.id.in_(department_ids or [-1]), UnifiedDepartment.is_deleted.is_(False))
        .all()
    }
    todo_counts: dict[int, int] = {}
    pending_rows = (
        db.query(ApprovalTask.instance_id, ApprovalTask.id)
        .filter(
            ApprovalTask.instance_id.in_([item.id for item in rows] or [-1]),
            ApprovalTask.status == "PENDING",
            ApprovalTask.is_deleted.is_(False),
        )
        .all()
    )
    for task_instance_id, _task_id in pending_rows:
        todo_counts[task_instance_id] = todo_counts.get(task_instance_id, 0) + 1
    items = [
        serialize_approval_instance(
            item,
            applicant_name=applicant_map.get(item.applicant_id),
            applicant_department_name=department_map.get(item.applicant_department_id),
            todo_count=todo_counts.get(item.id, 0),
        )
        for item in rows
    ]
    return items, total


def get_approval_instance_stats(db: Session, current_user: UnifiedUser | None = None) -> dict[str, int]:
    """Return summary counts for approval instance statuses."""
    query = db.query(ApprovalInstance).filter(ApprovalInstance.is_deleted.is_(False))
    query = _apply_approval_instance_data_scope(query, db, current_user)
    return {
        "total": query.count(),
        "runningCount": query.filter(ApprovalInstance.status == "RUNNING").count(),
        "approvedCount": query.filter(ApprovalInstance.status == "APPROVED").count(),
        "rejectedCount": query.filter(ApprovalInstance.status == "REJECTED").count(),
        "canceledCount": query.filter(ApprovalInstance.status == "CANCELED").count(),
    }


def get_approval_instance_detail(
    db: Session,
    instance_id: int,
    current_user: UnifiedUser | None = None,
) -> dict[str, Any]:
    """Return approval instance detail with tasks, logs and cc."""
    instance = _get_instance_or_404(db, instance_id)
    _assert_approval_instance_visible(db, instance_id, current_user)
    applicant = db.query(UnifiedUser).filter(UnifiedUser.id == instance.applicant_id).first()
    applicant_department = (
        db.query(UnifiedDepartment)
        .filter(UnifiedDepartment.id == instance.applicant_department_id, UnifiedDepartment.is_deleted.is_(False))
        .first()
        if instance.applicant_department_id
        else None
    )
    tasks = (
        db.query(ApprovalTask)
        .filter(ApprovalTask.instance_id == instance_id, ApprovalTask.is_deleted.is_(False))
        .order_by(ApprovalTask.sequence_no.asc(), ApprovalTask.id.asc())
        .all()
    )
    task_assignee_rows = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.id.in_([task.assignee_id for task in tasks if task.assignee_id] or [-1]))
        .all()
    )
    task_assignee_map = {row.id: row.real_name for row in task_assignee_rows}
    task_assignee_avatar_map = {row.id: row.avatar for row in task_assignee_rows}
    version = (
        db.query(ApprovalDefinitionVersion)
        .filter(
            ApprovalDefinitionVersion.id == instance.version_id,
            ApprovalDefinitionVersion.is_deleted.is_(False),
        )
        .first()
    )
    process_tasks = _build_approval_process_tasks(
        db=db,
        instance=instance,
        applicant=applicant,
        version=version,
        tasks=tasks,
        task_assignee_map=task_assignee_map,
        task_assignee_avatar_map=task_assignee_avatar_map,
    )
    logs = (
        db.query(ApprovalActionLog)
        .filter(ApprovalActionLog.instance_id == instance_id, ApprovalActionLog.is_deleted.is_(False))
        .order_by(ApprovalActionLog.created_at.asc(), ApprovalActionLog.id.asc())
        .all()
    )
    ccs = (
        db.query(ApprovalCcRecord)
        .filter(ApprovalCcRecord.instance_id == instance_id, ApprovalCcRecord.is_deleted.is_(False))
        .order_by(ApprovalCcRecord.id.asc())
        .all()
    )
    cc_user_map = {
        row.id: row.real_name
        for row in db.query(UnifiedUser)
        .filter(UnifiedUser.id.in_([cc.user_id for cc in ccs] or [-1]))
        .all()
    }
    return {
        "instance": serialize_approval_instance(
            instance,
            applicant_name=applicant.real_name if applicant else None,
            applicant_avatar=applicant.avatar if applicant else None,
            applicant_department_name=applicant_department.name if applicant_department else None,
            db=db,
        ),
        "tasks": process_tasks,
        "logs": [
            {
                "id": log.id,
                "taskId": log.task_id,
                "action": log.action,
                "actionLabel": _approval_action_label(log.action),
                "operatorId": log.operator_id,
                "operatorName": log.operator_name,
                "fromStatus": log.from_status,
                "toStatus": log.to_status,
                "comment": log.comment,
                "extraJson": _serialize_approval_log_extra_json(log.extra_json),
                "createdAt": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs
        ],
        "ccRecords": [
            {
                "id": cc.id,
                "userId": cc.user_id,
                "userName": cc_user_map.get(cc.user_id),
                "status": cc.status,
                "readAt": cc.read_at,
            }
            for cc in ccs
        ],
    }


def list_my_approval_tasks(
    db: Session,
    *,
    current_user: UnifiedUser,
    status: str,
    biz_type: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int, list[dict[str, Any]]]:
    """List todo or done approval tasks for the current user."""

    def _base_query():
        query = (
            db.query(ApprovalTask, ApprovalInstance)
            .join(ApprovalInstance, ApprovalInstance.id == ApprovalTask.instance_id)
            .filter(
                ApprovalTask.is_deleted.is_(False),
                ApprovalInstance.is_deleted.is_(False),
                ApprovalTask.assignee_id == current_user.id,
            )
        )
        if status == "TODO":
            query = query.filter(ApprovalTask.status == "PENDING")
        else:
            query = query.filter(ApprovalTask.status != "PENDING")
        return query

    query = _base_query()
    if biz_type:
        query = query.filter(ApprovalInstance.biz_type == biz_type)
    total = query.count()
    rows = (
        query.order_by(ApprovalTask.created_at.desc(), ApprovalTask.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    stats_rows = (
        _base_query()
        .with_entities(ApprovalInstance.biz_type, func.count(ApprovalTask.id))
        .group_by(ApprovalInstance.biz_type)
        .all()
    )
    return (
        [
            {
                **serialize_approval_task(task, current_user.real_name),
                "instance": serialize_approval_instance(instance),
            }
            for task, instance in rows
        ],
        total,
        [
            {
                "bizType": biz_type_value,
                "bizTypeLabel": _get_approval_biz_type_label(biz_type_value),
                "count": count,
            }
            for biz_type_value, count in stats_rows
        ],
    )


def count_my_pending_approval_tasks(db: Session, *, current_user: UnifiedUser) -> int:
    """Return the pending approval task count for the current user."""
    return (
        db.query(ApprovalTask.id)
        .join(ApprovalInstance, ApprovalInstance.id == ApprovalTask.instance_id)
        .filter(
            ApprovalTask.is_deleted.is_(False),
            ApprovalInstance.is_deleted.is_(False),
            ApprovalTask.assignee_id == current_user.id,
            ApprovalTask.status == "PENDING",
        )
        .count()
    )


def mark_cc_record_read(
    db: Session,
    *,
    cc_record_id: int,
    current_user: UnifiedUser,
) -> ApprovalCcRecord:
    """Mark one cc record as read for the current user."""
    item = (
        db.query(ApprovalCcRecord)
        .filter(
            ApprovalCcRecord.id == cc_record_id,
            ApprovalCcRecord.user_id == current_user.id,
            ApprovalCcRecord.is_deleted.is_(False),
        )
        .first()
    )
    if item is None:
        raise AppError("APPROVAL-CC-404", "抄送记录不存在", 404)
    if item.status != "READ":
        item.status = "READ"
        item.read_at = _now_iso()
        item.updated_by = current_user.id
        db.add(item)
        db.commit()
        db.refresh(item)
    return item


def mark_all_cc_records_read(db: Session, *, current_user: UnifiedUser) -> int:
    """Mark all unread cc records as read for the current user."""
    rows = (
        db.query(ApprovalCcRecord)
        .filter(
            ApprovalCcRecord.user_id == current_user.id,
            ApprovalCcRecord.status != "READ",
            ApprovalCcRecord.is_deleted.is_(False),
        )
        .all()
    )
    if not rows:
        return 0
    now = _now_iso()
    for item in rows:
        item.status = "READ"
        item.read_at = now
        item.updated_by = current_user.id
        db.add(item)
    db.commit()
    return len(rows)


def list_cc_records(db: Session, *, current_user: UnifiedUser) -> list[dict[str, Any]]:
    """List approval cc records for the current user."""
    rows = (
        db.query(ApprovalCcRecord, ApprovalInstance)
        .join(ApprovalInstance, ApprovalInstance.id == ApprovalCcRecord.instance_id)
        .filter(
            ApprovalCcRecord.is_deleted.is_(False),
            ApprovalInstance.is_deleted.is_(False),
            ApprovalCcRecord.user_id == current_user.id,
        )
        .order_by(ApprovalCcRecord.created_at.desc(), ApprovalCcRecord.id.desc())
        .all()
    )
    return [
        {
            "id": cc.id,
            "status": cc.status,
            "readAt": cc.read_at,
            "instance": serialize_approval_instance(instance),
        }
        for cc, instance in rows
    ]


def get_biz_approval_summary(
    db: Session,
    *,
    biz_type: str,
    biz_id: int,
    current_user: UnifiedUser | None = None,
) -> dict[str, Any]:
    """Return the latest approval summary for one business record."""
    instance = _get_latest_biz_approval_instance(db, biz_type=biz_type, biz_id=biz_id)
    if instance is None:
        return {
            "hasApproval": False,
            "instance": None,
            "latestTask": None,
        }
    _assert_approval_instance_visible(db, instance.id, current_user)
    latest_task = (
        db.query(ApprovalTask)
        .filter(
            ApprovalTask.instance_id == instance.id,
            ApprovalTask.is_deleted.is_(False),
        )
        .order_by(ApprovalTask.updated_at.desc(), ApprovalTask.id.desc())
        .first()
    )
    assignee_name = None
    if latest_task and latest_task.assignee_id:
        assignee = db.query(UnifiedUser).filter(UnifiedUser.id == latest_task.assignee_id).first()
        assignee_name = assignee.real_name if assignee else None
    applicant = db.query(UnifiedUser).filter(UnifiedUser.id == instance.applicant_id).first()
    return {
        "hasApproval": True,
        "instance": serialize_approval_instance(instance, applicant_name=applicant.real_name if applicant else None),
        "latestTask": serialize_approval_task(latest_task, assignee_name) if latest_task else None,
    }


def list_biz_approval_history(
    db: Session,
    *,
    biz_type: str,
    biz_id: int,
    current_user: UnifiedUser | None = None,
) -> list[dict[str, Any]]:
    """List approval instances for one business record ordered from latest to earliest."""
    rows = (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.biz_type == biz_type,
            ApprovalInstance.biz_id == biz_id,
            ApprovalInstance.is_deleted.is_(False),
        )
        .order_by(ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .all()
    )
    if current_user is not None:
        visible_rows = []
        for row in rows:
            try:
                _assert_approval_instance_visible(db, row.id, current_user)
            except AppError:
                continue
            visible_rows.append(row)
        rows = visible_rows
    applicant_rows = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.id.in_([item.applicant_id for item in rows] or [-1]))
        .all()
    )
    applicant_map = {row.id: row.real_name for row in applicant_rows}
    department_ids = [item.applicant_department_id for item in rows if item.applicant_department_id]
    department_map = {
        row.id: row.name
        for row in db.query(UnifiedDepartment)
        .filter(UnifiedDepartment.id.in_(department_ids or [-1]), UnifiedDepartment.is_deleted.is_(False))
        .all()
    }
    return [
        serialize_approval_instance(
            item,
            applicant_name=applicant_map.get(item.applicant_id),
            applicant_department_name=department_map.get(item.applicant_department_id),
        )
        for item in rows
    ]


def get_biz_approval_timeline(
    db: Session,
    *,
    biz_type: str,
    biz_id: int,
    instance_id: int | None = None,
    current_user: UnifiedUser | None = None,
) -> list[dict[str, Any]]:
    """Return approval timeline logs for one business record's latest or specified instance."""
    target_instance = None
    if instance_id is not None:
        target_instance = (
            db.query(ApprovalInstance)
            .filter(
                ApprovalInstance.id == instance_id,
                ApprovalInstance.biz_type == biz_type,
                ApprovalInstance.biz_id == biz_id,
                ApprovalInstance.is_deleted.is_(False),
            )
            .first()
        )
    else:
        target_instance = _get_latest_biz_approval_instance(db, biz_type=biz_type, biz_id=biz_id)
    if target_instance is None:
        return []
    _assert_approval_instance_visible(db, target_instance.id, current_user)

    rows = (
        db.query(ApprovalActionLog, ApprovalInstance)
        .join(ApprovalInstance, ApprovalInstance.id == ApprovalActionLog.instance_id)
        .filter(
            ApprovalInstance.id == target_instance.id,
            ApprovalInstance.is_deleted.is_(False),
            ApprovalActionLog.is_deleted.is_(False),
        )
        .order_by(ApprovalActionLog.created_at.asc(), ApprovalActionLog.id.asc())
        .all()
    )
    return [
        {
            "id": log.id,
            "instanceId": instance.id,
            "instanceNo": instance.instance_no,
            "action": log.action,
            "actionLabel": _approval_action_label(log.action),
            "operatorId": log.operator_id,
            "operatorName": log.operator_name,
            "fromStatus": log.from_status,
            "toStatus": log.to_status,
            "comment": log.comment,
            "extraJson": _serialize_approval_log_extra_json(log.extra_json),
            "createdAt": log.created_at.isoformat() if log.created_at else None,
        }
        for log, instance in rows
    ]


def approve_task(
    db: Session,
    *,
    task_id: int,
    comment: str | None,
    operator: UnifiedUser,
) -> ApprovalTask:
    """Approve one pending approval task."""
    replacement_application_to_sync: int | None = None
    product_change_application_to_sync: int | None = None
    service_first_instance_to_notify: ApprovalInstance | None = None
    task = _get_task_or_404(db, task_id)
    if task.assignee_id != operator.id:
        raise AppError("APPROVAL-TASK-001", "当前任务不属于你", 403)
    if task.status != "PENDING":
        raise AppError("APPROVAL-TASK-002", "当前任务不可审批", 400)
    instance = _get_instance_or_404(db, task.instance_id)
    if instance.status != "RUNNING":
        raise AppError("APPROVAL-TASK-003", "审批实例已结束", 400)
    version = _get_version_or_404(db, instance.version_id)
    applicant = db.query(UnifiedUser).filter(UnifiedUser.id == instance.applicant_id).first()
    if applicant is None:
        raise AppError("APPROVAL-TASK-004", "审批发起人不存在", 400)

    task.status = "APPROVED"
    task.action_comment = _normalize_text(comment)
    task.acted_at = _now_iso()
    task.updated_by = operator.id
    db.add(task)

    _create_action_log(
        db,
        instance.id,
        "APPROVE",
        operator.id,
        operator.real_name,
        "RUNNING",
        "RUNNING",
        comment,
        task_id=task.id,
    )

    dsl_json = _normalize_approval_dsl(version.dsl_json)
    task_node = _node_map(dsl_json).get(task.node_key, {})
    approval_mode = _get_node_approval_mode(task_node)
    if not _is_approval_node_complete(db, instance.id, task.node_key, approval_mode):
        db.commit()
        db.refresh(task)
        return task
    if approval_mode == "ANY_ONE":
        _skip_other_pending_node_tasks(
            db,
            instance_id=instance.id,
            node_key=task.node_key,
            exclude_task_ids={task.id},
            operator_id=operator.id,
        )

    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=task.node_key,
        applicant=applicant,
        operator=operator,
    )
    if runtime["finished"]:
        _finish_contract_instance(db, instance, "APPROVED", operator)
        if instance.biz_type == "crm_c_service_first":
            service_first_instance_to_notify = instance
        if instance.biz_type == "crm_c_order_student_replacement":
            replacement_application_to_sync = instance.biz_id
        if instance.biz_type == "crm_c_order_product_change":
            product_change_application_to_sync = instance.biz_id
    else:
        _notify_pending_approval_tasks(
            db,
            instance=instance,
            applicant=applicant,
            operator_id=operator.id,
        )
    db.add(instance)
    db.commit()
    db.refresh(task)
    if service_first_instance_to_notify is not None:
        _notify_service_first_approval_deal_success_after_commit(db, service_first_instance_to_notify, operator)
    if replacement_application_to_sync is not None:
        from app.services.c_order_student_replacements import sync_student_replacement_application_to_hanlian_academy

        sync_student_replacement_application_to_hanlian_academy(db, replacement_application_to_sync, operator)
    if product_change_application_to_sync is not None:
        from app.services.c_order_product_changes import sync_applied_product_change_to_hanlian_academy

        sync_applied_product_change_to_hanlian_academy(db, product_change_application_to_sync, operator)
    if is_feishu_approval_enabled():
        try:
            sync_feishu_approval_task_action(
                db,
                instance=instance,
                task=task,
                action_type="APPROVE",
                operator_user_id=operator.id,
                comment=comment,
            )
            if instance.status == "APPROVED":
                update_feishu_approval_instance_status(
                    db,
                    instance=instance,
                    status="APPROVED",
                    comment=comment,
                )
        except Exception:
            pass
    return task


def batch_approve_tasks(
    db: Session,
    *,
    task_ids: list[int],
    comment: str | None,
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Approve multiple pending tasks for the current user."""
    unique_ids = list(dict.fromkeys(task_ids))
    success_items: list[dict[str, Any]] = []
    failed_items: list[dict[str, Any]] = []
    for task_id in unique_ids:
        try:
            task = approve_task(db, task_id=task_id, comment=comment, operator=operator)
            success_items.append(
                {
                    "id": task.id,
                    "instanceId": task.instance_id,
                    "nodeName": task.node_name,
                    "status": task.status,
                }
            )
        except AppError as exc:
            failed_items.append({"taskId": task_id, "code": exc.code, "message": exc.message})
    return {
        "successCount": len(success_items),
        "failedCount": len(failed_items),
        "items": success_items,
        "failures": failed_items,
    }


def batch_reject_tasks(
    db: Session,
    *,
    task_ids: list[int],
    comment: str | None,
    operator: UnifiedUser,
) -> dict[str, Any]:
    """Reject multiple pending tasks for the current user."""
    unique_ids = list(dict.fromkeys(task_ids))
    success_items: list[dict[str, Any]] = []
    failed_items: list[dict[str, Any]] = []
    for task_id in unique_ids:
        try:
            task = reject_task(db, task_id=task_id, comment=comment, operator=operator)
            success_items.append(
                {
                    "id": task.id,
                    "instanceId": task.instance_id,
                    "nodeName": task.node_name,
                    "status": task.status,
                }
            )
        except AppError as exc:
            failed_items.append({"taskId": task_id, "code": exc.code, "message": exc.message})
    return {
        "successCount": len(success_items),
        "failedCount": len(failed_items),
        "items": success_items,
        "failures": failed_items,
    }


def reject_task(
    db: Session,
    *,
    task_id: int,
    comment: str | None,
    operator: UnifiedUser,
) -> ApprovalTask:
    """Reject one pending approval task."""
    task = _get_task_or_404(db, task_id)
    if task.assignee_id != operator.id:
        raise AppError("APPROVAL-TASK-005", "当前任务不属于你", 403)
    if task.status != "PENDING":
        raise AppError("APPROVAL-TASK-006", "当前任务不可驳回", 400)
    instance = _get_instance_or_404(db, task.instance_id)
    if instance.status != "RUNNING":
        raise AppError("APPROVAL-TASK-007", "审批实例已结束", 400)
    applicant = db.query(UnifiedUser).filter(UnifiedUser.id == instance.applicant_id).first()
    if applicant is None:
        raise AppError("APPROVAL-TASK-011", "审批发起人不存在", 400)
    task.status = "REJECTED"
    task.action_comment = _normalize_text(comment)
    task.acted_at = _now_iso()
    task.updated_by = operator.id
    instance.status = "REJECTED"
    instance.latest_action = "REJECT"
    instance.latest_action_at = _now_iso()
    instance.finished_at = instance.latest_action_at
    db.add(task)
    db.add(instance)
    (
        db.query(ApprovalTask)
        .filter(
            ApprovalTask.instance_id == instance.id,
            ApprovalTask.id != task.id,
            ApprovalTask.status == "PENDING",
        )
        .update({"status": "CANCELED", "updated_by": operator.id}, synchronize_session=False)
    )
    _create_action_log(
        db,
        instance.id,
        "REJECT",
        operator.id,
        operator.real_name,
        "RUNNING",
        "REJECTED",
        comment,
        task_id=task.id,
    )
    _finish_contract_instance(db, instance, "REJECTED", operator)
    _create_rejected_result_notification(
        db,
        instance=instance,
        applicant=applicant,
        operator=operator,
        reason=comment,
    )
    db.commit()
    db.refresh(task)
    if is_feishu_approval_enabled():
        try:
            sync_feishu_approval_task_action(
                db,
                instance=instance,
                task=task,
                action_type="REJECT",
                operator_user_id=operator.id,
                comment=comment,
            )
            update_feishu_approval_instance_status(
                db,
                instance=instance,
                status="REJECTED",
                comment=comment,
            )
        except Exception:
            pass
    return task


def transfer_task(
    db: Session,
    *,
    task_id: int,
    target_user_id: int,
    comment: str | None,
    operator: UnifiedUser,
) -> ApprovalTask:
    """Transfer one pending task to another user."""
    task = _get_task_or_404(db, task_id)
    if task.assignee_id != operator.id:
        raise AppError("APPROVAL-TASK-008", "当前任务不属于你", 403)
    if task.status != "PENDING":
        raise AppError("APPROVAL-TASK-009", "当前任务不可转交", 400)
    target_user = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.id == target_user_id, UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
        .first()
    )
    if target_user is None:
        raise AppError("APPROVAL-TASK-010", "目标审批人不存在", 404)
    task.status = "TRANSFERRED"
    task.action_comment = _normalize_text(comment)
    task.acted_at = _now_iso()
    task.updated_by = operator.id
    db.add(task)
    new_task = ApprovalTask(
        instance_id=task.instance_id,
        node_key=task.node_key,
        node_name=task.node_name,
        assignee_type="USER",
        assignee_id=target_user_id,
        status="PENDING",
        sequence_no=task.sequence_no,
        transfer_from_user_id=operator.id,
        created_by=operator.id,
        updated_by=operator.id,
    )
    db.add(new_task)
    db.flush()
    instance = _get_instance_or_404(db, task.instance_id)
    applicant = db.query(UnifiedUser).filter(UnifiedUser.id == instance.applicant_id).first() or operator
    _create_task_site_notification(
        db,
        instance=instance,
        task=new_task,
        applicant=applicant,
        operator_id=operator.id,
    )
    _create_action_log(
        db,
        task.instance_id,
        "TRANSFER",
        operator.id,
        operator.real_name,
        "RUNNING",
        "RUNNING",
        comment,
        task_id=task.id,
        extra_json={"targetUserId": target_user_id, "targetUserName": target_user.real_name},
    )
    db.commit()
    db.refresh(new_task)
    if is_feishu_approval_enabled():
        try:
            sync_feishu_approval_task_action(
                db,
                instance=instance,
                task=task,
                action_type="TRANSFER",
                operator_user_id=operator.id,
                comment=comment,
            )
        except Exception:
            pass
    return new_task


def cancel_approval_instance(
    db: Session,
    *,
    instance_id: int,
    comment: str | None,
    operator: UnifiedUser,
    force: bool = False,
) -> ApprovalInstance:
    """Cancel one running approval instance."""
    instance = _get_instance_or_404(db, instance_id)
    cancel_comment = _normalize_text(comment)
    if not cancel_comment:
        raise AppError("APPROVAL-INSTANCE-CANCEL-001", "请填写撤销原因", 400)
    if instance.status != "RUNNING":
        raise AppError("APPROVAL-INSTANCE-001", "当前审批实例不可撤回", 400)
    pending_task_count = (
        db.query(ApprovalTask.id)
        .filter(
            ApprovalTask.instance_id == instance.id,
            ApprovalTask.status == "PENDING",
            ApprovalTask.is_deleted.is_(False),
        )
        .count()
    )
    if not force and instance.applicant_id != operator.id:
        raise AppError("APPROVAL-INSTANCE-002", "仅发起人可撤回当前审批", 403)
    if not force and pending_task_count == 0:
        raise AppError("APPROVAL-INSTANCE-003", "当前审批已被处理，不能普通撤回", 400)

    instance.status = "CANCELED"
    instance.latest_action = "CANCEL"
    instance.latest_action_at = _now_iso()
    instance.finished_at = instance.latest_action_at
    instance.updated_by = operator.id
    db.add(instance)
    (
        db.query(ApprovalTask)
        .filter(
            ApprovalTask.instance_id == instance.id,
            ApprovalTask.status == "PENDING",
        )
        .update(
            {
                "status": "CANCELED",
                "action_comment": cancel_comment,
                "acted_at": instance.latest_action_at,
                "updated_by": operator.id,
            },
            synchronize_session=False,
        )
    )
    _create_action_log(
        db,
        instance.id,
        "CANCEL",
        operator.id,
        operator.real_name,
        "RUNNING",
        "CANCELED",
        comment,
    )
    set_audit_target("approval_instance", instance.id, instance.instance_no)
    set_audit_content(f"撤回审批【{instance.title}】")
    set_audit_diff(
        {
            "instanceNo": instance.instance_no,
            "bizType": instance.biz_type,
            "bizId": instance.biz_id,
            "beforeStatus": "RUNNING",
            "afterStatus": "CANCELED",
            "cancelReason": cancel_comment,
        }
    )
    _finish_contract_instance(db, instance, "CANCELED", operator)
    db.commit()
    db.refresh(instance)
    if is_feishu_approval_enabled():
        try:
            update_feishu_approval_instance_status(
                db,
                instance=instance,
                status="CANCELED",
                comment=comment,
            )
        except Exception:
            pass
    return instance


def handle_feishu_approval_callback(
    db: Session,
    *,
    event_id: str | None,
    event_type: str | None,
    instance_code: str | None,
    action: str | None,
    operator_user_id: str | None,
    comment: str | None,
    payload: dict[str, Any] | None,
) -> dict[str, Any]:
    """Accept a normalized Feishu callback and map it into system actions."""
    if payload and isinstance(payload, dict):
        challenge = payload.get("challenge")
        if challenge:
            return {"challenge": challenge}
        event = payload.get("event") if isinstance(payload.get("event"), dict) else {}
        action_detail = event.get("action") if isinstance(event.get("action"), dict) else {}
        header = payload.get("header") if isinstance(payload.get("header"), dict) else {}
        task_key = str(
            payload.get("task_id")
            or payload.get("taskId")
            or payload.get("action_context")
            or event.get("task_id")
            or event.get("taskId")
            or action_detail.get("task_id")
            or action_detail.get("taskId")
            or action_detail.get("action_context")
            or ""
        ).strip() or None
        if not event_id:
            event_id = str(
                payload.get("uuid")
                or payload.get("event_id")
                or header.get("event_id")
                or event.get("uuid")
                or event.get("event_id")
                or ""
            ).strip()
        if not event_type:
            event_type = str(
                payload.get("event_type")
                or payload.get("type")
                or payload.get("action_type")
                or header.get("event_type")
                or event.get("type")
                or event.get("event_type")
                or ""
            ).strip()
        if not instance_code:
            instance_code = str(
                event.get("instance_code")
                or event.get("instance_id")
                or action_detail.get("instance_code")
                or action_detail.get("instance_id")
                or payload.get("instance_code")
                or payload.get("instance_id")
                or ""
            ).strip()
        if not action:
            action = str(
                action_detail.get("action_type")
                or payload.get("action")
                or payload.get("action_type")
                or event.get("action_type")
                or ""
            ).strip()
        if not operator_user_id:
            operator_info = action_detail.get("operator") if isinstance(action_detail.get("operator"), dict) else {}
            operator_user_id = str(
                operator_info.get("user_id")
                or operator_info.get("open_id")
                or payload.get("operator_user_id")
                or payload.get("operatorUserId")
                or payload.get("user_id")
                or payload.get("userId")
                or payload.get("open_id")
                or payload.get("openId")
                or ""
            ).strip()
        if not comment:
            comment = str(
                action_detail.get("comment")
                or payload.get("comment")
                or payload.get("reason")
                or payload.get("action_reason")
                or ""
            ).strip() or None
        if not event_id:
            event_id = ":".join(
                [
                    value
                    for value in [
                        instance_code or "",
                        task_key or "",
                        action or "",
                        operator_user_id or "",
                    ]
                    if value
                ]
            )

    existing = (
        db.query(ApprovalSyncLog)
        .filter(
            ApprovalSyncLog.external_request_id == (event_id or ""),
            ApprovalSyncLog.direction == "INBOUND",
            ApprovalSyncLog.is_deleted.is_(False),
        )
        .first()
    )
    if existing is not None:
        return {"duplicated": True}

    instance = None
    if instance_code:
        instance = (
            db.query(ApprovalInstance)
            .filter(
                ApprovalInstance.feishu_instance_code == instance_code,
                ApprovalInstance.is_deleted.is_(False),
            )
            .first()
    )
    operator = None
    if operator_user_id:
        operator = find_local_user_by_feishu_identity(db, operator_user_id)

    _create_sync_log(
        db,
        instance.id if instance else None,
        direction="INBOUND",
        event_type=event_type or "UNKNOWN",
        request_payload=payload,
        response_payload={"action": action, "operatorUserId": operator_user_id},
        status="SUCCESS",
        external_request_id=event_id,
    )
    if instance and operator and action:
        pending_task = None
        if task_key and task_key.isdigit():
            pending_task = (
                db.query(ApprovalTask)
                .filter(
                    ApprovalTask.id == int(task_key),
                    ApprovalTask.instance_id == instance.id,
                    ApprovalTask.status == "PENDING",
                    ApprovalTask.is_deleted.is_(False),
                )
                .first()
            )
        if pending_task is None:
            pending_task = (
                db.query(ApprovalTask)
                .filter(
                    ApprovalTask.instance_id == instance.id,
                    ApprovalTask.assignee_id == operator.id,
                    ApprovalTask.status == "PENDING",
                    ApprovalTask.is_deleted.is_(False),
                )
                .order_by(ApprovalTask.sequence_no.asc(), ApprovalTask.id.asc())
                .first()
            )
        normalized_action = action.upper()
        if pending_task and normalized_action in {"APPROVE", "PASS", "AGREE"}:
            approve_task(
                db,
                task_id=pending_task.id,
                comment=comment or "飞书审批通过",
                operator=operator,
            )
        elif pending_task and normalized_action in {"REJECT", "REFUSE"}:
            reject_task(
                db,
                task_id=pending_task.id,
                comment=comment or "飞书审批驳回",
                operator=operator,
            )
    db.commit()
    return {
        "received": True,
        "instanceId": instance.id if instance else None,
        "operatorId": operator.id if operator else None,
    }


def trigger_contract_auto_submit(
    db: Session,
    *,
    contract_id: int,
    operator: UnifiedUser,
) -> ApprovalInstance | None:
    """Evaluate contract triggers and auto-submit when matched."""
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == "crm_contract",
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None:
        return None
    triggers = (
        db.query(ApprovalTrigger)
        .filter(
            ApprovalTrigger.definition_id == definition.id,
            ApprovalTrigger.is_deleted.is_(False),
            ApprovalTrigger.enabled.is_(True),
            ApprovalTrigger.trigger_type == "ON_CREATE",
        )
        .order_by(ApprovalTrigger.sort.asc(), ApprovalTrigger.id.asc())
        .all()
    )
    if not triggers:
        return None
    contract = (
        db.query(Contract)
        .filter(Contract.id == contract_id, Contract.is_deleted.is_(False))
        .first()
    )
    if contract is None:
        return None
    variables = _build_contract_variables(contract, operator)
    for trigger in triggers:
        if trigger.condition_group and not _evaluate_condition_group(trigger.condition_group, variables):
            continue
        return submit_contract_for_approval(
            db,
            contract_id=contract_id,
            operator=operator,
            submit_source="AUTO",
            comment="系统自动提交审批",
            trigger_type=trigger.trigger_type,
        )
    return None
