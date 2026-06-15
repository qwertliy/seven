from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session, aliased

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedDepartment, UnifiedUser
from app.models.business import CrmRecruitmentTarget
from app.schemas.crm import RecruitmentTargetSaveRequest

MARKET_DEPARTMENT_KEYWORD = "市场"


def validate_target_month(year: int, month: int) -> str:
    """Validate target year and month, returning YYYY-MM text."""
    if year < 2000 or year > 2100 or month < 1 or month > 12:
        raise AppError("CRM-RECRUITMENT-TARGET-001", "目标年月不正确", 400)
    return f"{year:04d}-{month:02d}"


def money(value: object | None) -> Decimal:
    """Convert one nullable value into a non-negative two-decimal money value."""
    amount = Decimal(str(value or 0)).quantize(Decimal("0.01"))
    if amount < 0:
        raise AppError("CRM-RECRUITMENT-TARGET-002", "目标金额不能小于0", 400)
    return amount


def serialize_target(row: CrmRecruitmentTarget) -> dict[str, Any]:
    """Serialize one recruitment target row for frontend display."""
    return {
        "id": row.id,
        "scopeType": row.scope_type,
        "departmentId": row.department_id,
        "departmentName": row.department_name,
        "groupId": row.group_id,
        "groupName": row.group_name,
        "userId": row.user_id,
        "userName": row.user_name,
        "targetAmount": float(row.target_amount or 0),
        "remark": row.remark,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _is_market_department(department_name: str | None, group_name: str | None) -> bool:
    """Return whether one department snapshot belongs to market department."""
    text = f"{department_name or ''}{group_name or ''}"
    return MARKET_DEPARTMENT_KEYWORD in text


def list_recruitment_target_users(db: Session) -> list[dict[str, Any]]:
    """Return active market department users with department snapshots for target configuration."""
    parent_department = aliased(UnifiedDepartment)
    rows = (
        db.query(UnifiedUser, UnifiedDepartment, parent_department)
        .outerjoin(UnifiedDepartment, UnifiedDepartment.id == UnifiedUser.department_id)
        .outerjoin(parent_department, parent_department.id == UnifiedDepartment.parent_id)
        .filter(UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
        .order_by(parent_department.sort.asc(), UnifiedDepartment.sort.asc(), UnifiedUser.id.asc())
        .all()
    )
    users: list[dict[str, Any]] = []
    for user, group, department in rows:
        group_id = group.id if group else None
        group_name = group.name if group else None
        department_id = department.id if department else group_id
        department_name = department.name if department else group_name
        if not _is_market_department(department_name, group_name):
            continue
        users.append(
            {
                "userId": user.id,
                "userName": user.real_name,
                "departmentId": department_id,
                "departmentName": department_name,
                "groupId": group_id,
                "groupName": group_name,
            }
        )
    return users


def _build_department_summaries(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build department target summaries from user target rows."""
    grouped: dict[str, dict[str, Any]] = {}
    for item in items:
        department_id = item.get("departmentId")
        department_name = item.get("departmentName") or "未分组"
        key = str(department_id or department_name)
        summary = grouped.setdefault(
            key,
            {
                "departmentId": department_id,
                "departmentName": department_name,
                "targetAmount": 0.0,
                "userCount": 0,
                "configuredUserCount": 0,
            },
        )
        target_amount = float(item.get("targetAmount") or 0)
        summary["targetAmount"] += target_amount
        summary["userCount"] += 1
        if target_amount > 0:
            summary["configuredUserCount"] += 1
    return sorted(grouped.values(), key=lambda row: row["targetAmount"], reverse=True)


def get_recruitment_targets(db: Session, year: int, month: int) -> dict[str, Any]:
    """Return monthly market department recruitment targets."""
    statistic_month = validate_target_month(year, month)
    rows = (
        db.query(CrmRecruitmentTarget)
        .filter(
            CrmRecruitmentTarget.stat_year == year,
            CrmRecruitmentTarget.stat_month == month,
            CrmRecruitmentTarget.is_deleted.is_(False),
        )
        .all()
    )
    user_rows = {row.user_id: row for row in rows if row.scope_type == "USER" and row.user_id is not None}
    users = list_recruitment_target_users(db)
    items = []
    for user in users:
        row = user_rows.get(user["userId"])
        items.append(
            {
                **user,
                "id": row.id if row else None,
                "targetAmount": float(row.target_amount or 0) if row else 0,
                "remark": row.remark if row else None,
                "updatedAt": row.updated_at.isoformat() if row and row.updated_at else None,
            }
        )
    total_user_target = sum(float(item["targetAmount"] or 0) for item in items)
    department_summaries = _build_department_summaries(items)
    return {
        "month": statistic_month,
        "marketTargetAmount": total_user_target,
        "userTargetAmount": total_user_target,
        "differenceAmount": 0,
        "departmentSummaries": department_summaries,
        "items": items,
        "updatedAt": max((row.updated_at for row in rows if row.updated_at), default=None).isoformat() if rows else None,
    }


def get_user_target_amount_map(db: Session, year: int, month: int) -> dict[int, Decimal]:
    """Return user target amount map for one month."""
    validate_target_month(year, month)
    rows = (
        db.query(CrmRecruitmentTarget.user_id, CrmRecruitmentTarget.target_amount)
        .filter(
            CrmRecruitmentTarget.stat_year == year,
            CrmRecruitmentTarget.stat_month == month,
            CrmRecruitmentTarget.scope_type == "USER",
            CrmRecruitmentTarget.user_id.is_not(None),
            CrmRecruitmentTarget.is_deleted.is_(False),
        )
        .all()
    )
    return {int(row.user_id): money(row.target_amount) for row in rows if row.user_id is not None}


def save_recruitment_targets(
    db: Session,
    payload: RecruitmentTargetSaveRequest,
    current_user: UnifiedUser,
) -> dict[str, Any]:
    """Save monthly market department recruitment targets."""
    statistic_month = validate_target_month(payload.year, payload.month)
    target_rows = {
        row.target_key: row
        for row in db.query(CrmRecruitmentTarget).filter(
            CrmRecruitmentTarget.stat_year == payload.year,
            CrmRecruitmentTarget.stat_month == payload.month,
        )
    }
    before = {
        "userTargetCount": len([row for row in target_rows.values() if row.scope_type == "USER" and not row.is_deleted]),
    }

    user_snapshots = {item["userId"]: item for item in list_recruitment_target_users(db)}
    payload_user_ids = {item.user_id for item in payload.items}
    for item in payload.items:
        snapshot = user_snapshots.get(item.user_id)
        if snapshot is None:
            raise AppError("CRM-RECRUITMENT-TARGET-003", f"人员不存在或已停用：{item.user_id}", 404)
        target_key = f"USER:{item.user_id}"
        row = target_rows.get(target_key) or CrmRecruitmentTarget(
            stat_year=payload.year,
            stat_month=payload.month,
            statistic_month=statistic_month,
            scope_type="USER",
            target_key=target_key,
            user_id=item.user_id,
        )
        row.department_id = snapshot["departmentId"]
        row.department_name = snapshot["departmentName"]
        row.group_id = snapshot["groupId"]
        row.group_name = snapshot["groupName"]
        row.user_id = item.user_id
        row.user_name = snapshot["userName"]
        row.target_amount = money(item.target_amount)
        row.remark = item.remark
        row.is_deleted = False
        row.updated_by = current_user.id
        if row.id is None:
            row.created_by = current_user.id
        db.add(row)

    for row in target_rows.values():
        if row.scope_type == "USER" and row.user_id not in payload_user_ids:
            row.is_deleted = True
            row.updated_by = current_user.id
            db.add(row)

    db.commit()
    result = get_recruitment_targets(db, payload.year, payload.month)
    set_audit_target("crm_recruitment_targets", None, statistic_month)
    set_audit_content(f"保存招生指标【{statistic_month}】，市场部目标由人员目标自动汇总，人员目标{len(payload.items)}人")
    set_audit_diff(
        {
            "before": before,
            "after": {
                "userTargetAmount": result["userTargetAmount"],
                "userTargetCount": len(payload.items),
            },
        }
    )
    return result
