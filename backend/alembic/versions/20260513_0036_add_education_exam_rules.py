"""add education exam rules

Revision ID: 20260513_0036
Revises: 20260512_0035
Create Date: 2026-05-13
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260513_0036"
down_revision = "20260512_0035"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:exam-rule:menu", "考试规则配置", "BUTTON", None, None, "settings:crm-lead-rule", 30),
    ("education:exam-rule:detail", "查看考试规则", "BUTTON", None, None, "education:exam-rule:menu", 1),
    ("education:exam-rule:create", "新增考试规则", "BUTTON", None, None, "education:exam-rule:menu", 2),
    ("education:exam-rule:update", "编辑考试规则", "BUTTON", None, None, "education:exam-rule:menu", 3),
    ("education:student:material:update", "填写学员资料", "BUTTON", None, None, "education:student:menu", 5),
    ("education:student-material:menu", "学员资料配置", "BUTTON", None, None, "settings:crm-lead-rule", 20),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    columns = sa.inspect(connection).get_columns(table_name, schema="public")
    return any(column["name"] == column_name for column in columns)


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"), {"code": code}).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed exam rule permissions and grant them to super admin."""
    super_admin_role_id = connection.execute(sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")).scalar_one_or_none()
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {"code": code, "name": name, "type": permission_type, "path": path, "route_name": route_name, "parent_id": parent_id, "sort": sort}
        if existing_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (parent_id, type, code, name, path, route_name, sort, status, is_deleted, created_by, updated_by)
                    VALUES (:parent_id, :type, :code, :name, :path, :route_name, :sort, 'ACTIVE', FALSE, 1, 1)
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
        else:
            payload["id"] = existing_id
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET parent_id = :parent_id, type = :type, name = :name, path = :path, route_name = :route_name, sort = :sort, status = 'ACTIVE', is_deleted = FALSE, updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )
            permission_id = existing_id
        if super_admin_role_id is not None:
            connection.execute(
                sa.text("INSERT INTO unified_role_permissions (role_id, permission_id, created_by) VALUES (:role_id, :permission_id, 1) ON CONFLICT (role_id, permission_id) DO NOTHING"),
                {"role_id": super_admin_role_id, "permission_id": permission_id},
            )


def _create_exam_rule_tables(connection) -> None:
    """Create exam rule configuration tables."""
    if not _table_exists(connection, "education_exam_rules"):
        op.create_table(
            "education_exam_rules",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("work_type_id", sa.Integer(), sa.ForeignKey("work_types.id"), nullable=False),
            sa.Column("rule_name", sa.String(100), nullable=False),
            sa.Column("subject_mode", sa.String(20), nullable=False, server_default="SINGLE"),
            sa.Column("free_makeup_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("free_makeup_valid_days", sa.Integer()),
            sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("work_type_id", name="uq_education_exam_rules_work_type"),
        )
        op.create_index("ix_education_exam_rules_work_type_id", "education_exam_rules", ["work_type_id"])

    if not _table_exists(connection, "education_exam_rule_time_nodes"):
        op.create_table(
            "education_exam_rule_time_nodes",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("rule_id", sa.Integer(), sa.ForeignKey("education_exam_rules.id"), nullable=False),
            sa.Column("node_code", sa.String(64), nullable=False),
            sa.Column("node_name", sa.String(100), nullable=False),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("offset_days", sa.Integer()),
            sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("rule_id", "node_code", name="uq_education_exam_rule_time_nodes_code"),
        )
        op.create_index("ix_education_exam_rule_time_nodes_rule_id", "education_exam_rule_time_nodes", ["rule_id"])

    if not _table_exists(connection, "education_exam_rule_subjects"):
        op.create_table(
            "education_exam_rule_subjects",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("rule_id", sa.Integer(), sa.ForeignKey("education_exam_rules.id"), nullable=False),
            sa.Column("subject_code", sa.String(64), nullable=False),
            sa.Column("subject_name", sa.String(100), nullable=False),
            sa.Column("pass_score", sa.Integer()),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("rule_id", "subject_code", name="uq_education_exam_rule_subjects_code"),
        )
        op.create_index("ix_education_exam_rule_subjects_rule_id", "education_exam_rule_subjects", ["rule_id"])

    if not _table_exists(connection, "education_exam_rule_materials"):
        op.create_table(
            "education_exam_rule_materials",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("rule_id", sa.Integer(), sa.ForeignKey("education_exam_rules.id"), nullable=False),
            sa.Column("material_name", sa.String(100), nullable=False),
            sa.Column("material_description", sa.String(500)),
            sa.Column("material_type", sa.String(20), nullable=False),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("rule_id", "material_name", name="uq_education_exam_rule_materials_name"),
        )
        op.create_index("ix_education_exam_rule_materials_rule_id", "education_exam_rule_materials", ["rule_id"])


def _extend_exam_tables(connection) -> None:
    """Add rule-subject links to exam arrangement and score tables."""
    if _table_exists(connection, "education_exam_arrangements") and not _column_exists(connection, "education_exam_arrangements", "rule_subject_id"):
        op.add_column("education_exam_arrangements", sa.Column("rule_subject_id", sa.Integer(), sa.ForeignKey("education_exam_rule_subjects.id"), nullable=True))
        op.create_index("ix_education_exam_arrangements_rule_subject_id", "education_exam_arrangements", ["rule_subject_id"])
    if _table_exists(connection, "education_exam_scores") and not _column_exists(connection, "education_exam_scores", "rule_subject_id"):
        op.add_column("education_exam_scores", sa.Column("rule_subject_id", sa.Integer(), sa.ForeignKey("education_exam_rule_subjects.id"), nullable=True))
        op.create_index("ix_education_exam_scores_rule_subject_id", "education_exam_scores", ["rule_subject_id"])


def _apply_comments(connection) -> None:
    """Apply comments for exam rule tables and new columns."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    table_names = [
        "education_exam_rules",
        "education_exam_rule_time_nodes",
        "education_exam_rule_subjects",
        "education_exam_rule_materials",
        "education_exam_arrangements",
        "education_exam_scores",
    ]
    for table_name in table_names:
        table = Base.metadata.tables.get(table_name)
        if table is None:
            continue
        connection.exec_driver_sql(f"COMMENT ON TABLE {preparer.quote(table_name)} IS '{table.comment}'")
        for column in table.columns:
            comment = (column.comment or "").replace("'", "''")
            connection.exec_driver_sql(f"COMMENT ON COLUMN {preparer.quote(table_name)}.{preparer.quote(column.name)} IS '{comment}'")


def upgrade() -> None:
    """Create exam rule tables, permissions and subject links."""
    connection = op.get_bind()
    _create_exam_rule_tables(connection)
    _extend_exam_tables(connection)
    _seed_permissions(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Drop exam rule tables and soft-delete permissions."""
    connection = op.get_bind()
    codes = [item[0] for item in PERMISSIONS]
    connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = TRUE WHERE code = ANY(:codes)"), {"codes": codes})
    if _table_exists(connection, "education_exam_scores") and _column_exists(connection, "education_exam_scores", "rule_subject_id"):
        op.drop_index("ix_education_exam_scores_rule_subject_id", table_name="education_exam_scores")
        op.drop_column("education_exam_scores", "rule_subject_id")
    if _table_exists(connection, "education_exam_arrangements") and _column_exists(connection, "education_exam_arrangements", "rule_subject_id"):
        op.drop_index("ix_education_exam_arrangements_rule_subject_id", table_name="education_exam_arrangements")
        op.drop_column("education_exam_arrangements", "rule_subject_id")
    for table_name in [
        "education_exam_rule_materials",
        "education_exam_rule_subjects",
        "education_exam_rule_time_nodes",
        "education_exam_rules",
    ]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
