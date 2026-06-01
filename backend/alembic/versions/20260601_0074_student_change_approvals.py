"""student profile change approvals

Revision ID: 20260601_0074
Revises: 20260529_0073
Create Date: 2026-06-01
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260601_0074"
down_revision = "20260529_0073"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection, table_names: list[str]) -> None:
    """Apply centralized comments for new tables."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    inspector = sa.inspect(connection)
    for table_name in table_names:
        if not _table_exists(connection, table_name) or table_name not in Base.metadata.tables:
            continue
        table = Base.metadata.tables[table_name]
        existing_columns = {column["name"] for column in inspector.get_columns(table_name, schema="public")}
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if column.name in existing_columns and column.comment:
                connection.exec_driver_sql(
                    f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
                )


def _seed_permission(connection, code: str, name: str, sort: int) -> None:
    """Seed one student permission."""
    parent_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'education:student:menu' AND is_deleted = FALSE LIMIT 1")
    ).scalar()
    if parent_id is None:
        return
    existing_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar()
    if existing_id is None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions
                    (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                VALUES
                    (:code, :name, 'BUTTON', NULL, NULL, :parent_id, :sort, 'ACTIVE', FALSE, 1, 1)
                """
            ),
            {"code": code, "name": name, "parent_id": parent_id, "sort": sort},
        )
        return
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = :name, type = 'BUTTON', parent_id = :parent_id, sort = :sort, status = 'ACTIVE', is_deleted = FALSE, updated_by = 1
            WHERE id = :id
            """
        ),
        {"id": existing_id, "name": name, "parent_id": parent_id, "sort": sort},
    )


def _default_student_change_dsl(code: str, biz_type: str) -> dict:
    """Return a default approval DSL for student change approvals."""
    return {
        "meta": {"definitionCode": code, "version": 1, "bizType": biz_type},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "approve_admin",
                "type": "approval",
                "name": "管理员审批",
                "x": 300,
                "y": 120,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "ROLE", "roleCodes": ["SUPER_ADMIN"]},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {"key": "end_1", "type": "end", "name": "结束", "x": 520, "y": 120},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_admin"},
            {"source": "approve_admin", "target": "end_1"},
        ],
        "variables": [
            {"field": "applicationType", "label": "申请类型", "type": "string", "required": True},
            {"field": "changedFieldCount", "label": "变更字段数", "type": "number", "required": True},
            {"field": "identityChanged", "label": "是否换人", "type": "boolean", "required": False},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }


def _seed_approval_definition(connection, code: str, name: str, biz_type: str, remark: str) -> None:
    """Seed one student change approval definition and version."""
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions (code, name, biz_type, category, status, description, is_deleted, created_by, updated_by)
                VALUES (:code, :name, :biz_type, 'education', 'ACTIVE', :remark, FALSE, 1, 1)
                RETURNING id
                """
            ),
            {"code": code, "name": name, "biz_type": biz_type, "remark": remark},
        ).scalar()
    dsl_json = _default_student_change_dsl(code, biz_type)
    version_id = connection.execute(
        sa.text(
            """
            SELECT id FROM approval_definition_versions
            WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE
            LIMIT 1
            """
        ),
        {"definition_id": definition_id},
    ).scalar()
    if version_id is None:
        version_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definition_versions
                    (definition_id, version_no, status, dsl_json, variables_schema, published_at, published_by, is_deleted, created_by, updated_by)
                VALUES
                    (:definition_id, 1, 'PUBLISHED', CAST(:dsl_json AS JSON), CAST(:variables_schema AS JSON), '2026-06-01T00:00:00+00:00', 1, FALSE, 1, 1)
                RETURNING id
                """
            ),
            {
                "definition_id": definition_id,
                "dsl_json": json.dumps(dsl_json, ensure_ascii=False),
                "variables_schema": json.dumps(dsl_json["variables"], ensure_ascii=False),
            },
        ).scalar()
    connection.execute(
        sa.text("UPDATE approval_definitions SET current_version_id = :version_id, status = 'ACTIVE', updated_by = 1 WHERE id = :definition_id"),
        {"version_id": version_id, "definition_id": definition_id},
    )


def upgrade() -> None:
    """Create student profile change approval table and seeds."""
    connection = op.get_bind()
    if not _table_exists(connection, "student_change_applications"):
        op.create_table(
            "student_change_applications",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("application_no", sa.String(length=64), nullable=False),
            sa.Column("student_id", sa.Integer(), nullable=False),
            sa.Column("student_no_snapshot", sa.String(length=64), nullable=True),
            sa.Column("student_name_snapshot", sa.String(length=64), nullable=True),
            sa.Column("phone_snapshot", sa.String(length=32), nullable=True),
            sa.Column("id_card_no_snapshot", sa.String(length=32), nullable=True),
            sa.Column("application_type", sa.String(length=32), nullable=False),
            sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("approval_instance_id", sa.Integer(), nullable=True),
            sa.Column("before_snapshot", sa.JSON(), nullable=False),
            sa.Column("after_snapshot", sa.JSON(), nullable=False),
            sa.Column("diff_items", sa.JSON(), nullable=False, server_default="[]"),
            sa.Column("change_reason", sa.Text(), nullable=False),
            sa.Column("conflict_reason", sa.Text(), nullable=True),
            sa.Column("applied_at", sa.String(length=64), nullable=True),
            sa.Column("approved_at", sa.String(length=64), nullable=True),
            sa.Column("rejected_at", sa.String(length=64), nullable=True),
            sa.Column("canceled_at", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["approval_instance_id"], ["approval_instances.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("application_no", name="uq_student_change_applications_no"),
        )
        for column in ("student_id", "application_type", "approval_status", "approval_instance_id"):
            index_name = f"ix_student_change_applications_{column}"
            if not _index_exists(connection, "student_change_applications", index_name):
                op.create_index(index_name, "student_change_applications", [column])

    _seed_permission(connection, "education:student:change-apply", "提交学员信息变更审批", 6)
    _seed_permission(connection, "education:student:replacement-apply", "提交学员换人审批", 7)
    _seed_permission(connection, "education:student:change-history", "查看学员变更记录", 8)
    _seed_approval_definition(
        connection,
        "EDUCATION_STUDENT_BASIC_CHANGE_APPROVAL",
        "学员基础信息变更审批",
        "education_student_basic_change",
        "编辑学员基础信息后提交审批",
    )
    _seed_approval_definition(
        connection,
        "EDUCATION_STUDENT_REPLACEMENT_APPROVAL",
        "学员换人审批",
        "education_student_replacement",
        "联系电话和身份证号同时变更时提交换人审批",
    )
    _apply_comments(connection, ["student_change_applications", "approval_definitions", "approval_definition_versions", "unified_permissions"])


def downgrade() -> None:
    """Drop student profile change approval table."""
    connection = op.get_bind()
    if _table_exists(connection, "student_change_applications"):
        op.drop_table("student_change_applications")
