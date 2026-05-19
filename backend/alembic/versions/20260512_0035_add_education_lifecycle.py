"""add education lifecycle

Revision ID: 20260512_0035
Revises: 20260511_0034
Create Date: 2026-05-12
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260512_0035"
down_revision = "20260511_0034"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:lifecycle:menu", "工种生命周期", "MENU", None, None, "education:menu", 20),
    ("education:lifecycle:fire-operator:menu", "消防设施操作员", "MENU", "/education/lifecycle/fire-operator", "FireOperatorLifecycle", "education:lifecycle:menu", 1),
    ("education:lifecycle:fire-operator:detail", "查看详情", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 1),
    ("education:lifecycle:fire-operator:advance", "推进节点", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 2),
    ("education:lifecycle:fire-operator:material:update", "编辑资料", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 3),
    ("education:lifecycle:fire-operator:material:submit", "提交报名", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 4),
    ("education:lifecycle:fire-operator:pre-registration", "登记预报名编号", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 5),
    ("education:lifecycle:fire-operator:audit-sync", "同步审核信息", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 6),
    ("education:lifecycle:fire-operator:exam-time:update", "编辑考试时间", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 7),
    ("education:lifecycle:fire-operator:exam-time:import", "导入鉴定站名单", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 8),
    ("education:lifecycle:fire-operator:exam-time:export", "导出鉴定站名单", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 9),
    ("education:lifecycle:fire-operator:payment:apply", "提交鉴定费申请", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 10),
    ("education:lifecycle:fire-operator:score-sync", "同步成绩", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 11),
    ("education:lifecycle:fire-operator:archive", "归档", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 12),
    ("education:lifecycle:fire-operator:notify", "发送通知", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 13),
    ("education:student-material:menu", "学员资料管理", "MENU", "/education/student-materials", "StudentMaterials", "education:menu", 21),
    ("education:student-material-field:manage", "资料字段管理", "BUTTON", None, None, "education:student-material:menu", 1),
    ("education:work-material-template:manage", "工种资料模板管理", "BUTTON", None, None, "education:student-material:menu", 2),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one permission id by code."""
    if code is None:
        return None
    return connection.execute(sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"), {"code": code}).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed lifecycle permissions and grant them to super admin."""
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


def _create_tables(connection) -> None:
    """Create lifecycle tables."""
    if not _table_exists(connection, "student_material_fields"):
        op.create_table(
            "student_material_fields",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("field_code", sa.String(64), nullable=False),
            sa.Column("field_name", sa.String(100), nullable=False),
            sa.Column("field_type", sa.String(32), nullable=False),
            sa.Column("value_source", sa.String(32), nullable=False, server_default="MATERIAL"),
            sa.Column("option_source", sa.String(32)),
            sa.Column("options_json", sa.JSON()),
            sa.Column("validation_rules", sa.JSON()),
            sa.Column("placeholder", sa.String(255)),
            sa.Column("help_text", sa.String(500)),
            sa.Column("example_file_url", sa.String(2000)),
            sa.Column("is_sensitive", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("is_file", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("field_code", name="uq_student_material_fields_code"),
        )
        op.create_index("ix_student_material_fields_status", "student_material_fields", ["status"])

    if not _table_exists(connection, "work_material_templates"):
        op.create_table(
            "work_material_templates",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("work_type_id", sa.Integer(), sa.ForeignKey("work_types.id"), nullable=False),
            sa.Column("template_name", sa.String(100), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
            sa.Column("description", sa.Text()),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("work_type_id", name="uq_work_material_templates_work_type"),
        )
        op.create_index("ix_work_material_templates_work_type_id", "work_material_templates", ["work_type_id"])

    if not _table_exists(connection, "work_material_template_fields"):
        op.create_table(
            "work_material_template_fields",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("template_id", sa.Integer(), sa.ForeignKey("work_material_templates.id"), nullable=False),
            sa.Column("field_id", sa.Integer(), sa.ForeignKey("student_material_fields.id"), nullable=False),
            sa.Column("group_name", sa.String(100)),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("allow_student_fill", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
            sa.Column("allow_admin_fill", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
            sa.Column("need_review", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("include_in_official_submit", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
            sa.Column("custom_label", sa.String(100)),
            sa.Column("custom_placeholder", sa.String(255)),
            sa.Column("custom_help_text", sa.String(500)),
            sa.Column("validation_override", sa.JSON()),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("template_id", "field_id", name="uq_work_material_template_fields_field"),
        )
        op.create_index("ix_work_material_template_fields_template_id", "work_material_template_fields", ["template_id"])
        op.create_index("ix_work_material_template_fields_field_id", "work_material_template_fields", ["field_id"])

    if not _table_exists(connection, "student_material_submissions"):
        op.create_table(
            "student_material_submissions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("field_id", sa.Integer(), sa.ForeignKey("student_material_fields.id"), nullable=False),
            sa.Column("field_code", sa.String(64), nullable=False),
            sa.Column("field_name", sa.String(100), nullable=False),
            sa.Column("value_text", sa.Text()),
            sa.Column("value_json", sa.JSON()),
            sa.Column("file_items", sa.JSON()),
            sa.Column("review_status", sa.String(32), nullable=False, server_default="PENDING"),
            sa.Column("issue_reason", sa.String(500)),
            sa.Column("submitted_by", sa.Integer()),
            sa.Column("submitted_at", sa.DateTime(timezone=True)),
            sa.Column("reviewed_by", sa.Integer()),
            sa.Column("reviewed_at", sa.DateTime(timezone=True)),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("order_id", "field_id", name="uq_student_material_submissions_order_field"),
        )
        for column in ["order_id", "student_id", "field_id", "review_status"]:
            op.create_index(f"ix_student_material_submissions_{column}", "student_material_submissions", [column])

    if not _table_exists(connection, "education_exam_arrangements"):
        op.create_table(
            "education_exam_arrangements",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("subject_type", sa.String(32), nullable=False),
            sa.Column("subject_name", sa.String(64), nullable=False),
            sa.Column("preselected_exam_time", sa.DateTime(timezone=True)),
            sa.Column("admission_exam_time", sa.DateTime(timezone=True)),
            sa.Column("exam_site", sa.String(255)),
            sa.Column("exam_address", sa.String(500)),
            sa.Column("payment_method", sa.String(32)),
            sa.Column("time_mismatch", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("admission_ticket_no", sa.String(100)),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        for column in ["order_id", "student_id", "subject_type", "payment_method", "time_mismatch"]:
            op.create_index(f"ix_education_exam_arrangements_{column}", "education_exam_arrangements", [column])

    if not _table_exists(connection, "education_exam_scores"):
        op.create_table(
            "education_exam_scores",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("round_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("payment_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("attempt_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("subject_type", sa.String(32), nullable=False),
            sa.Column("subject_name", sa.String(64), nullable=False),
            sa.Column("score", sa.Numeric(6, 2)),
            sa.Column("pass_status", sa.String(32), nullable=False, server_default="UNKNOWN"),
            sa.Column("exam_time", sa.DateTime(timezone=True)),
            sa.Column("exam_time_period", sa.String(20)),
            sa.Column("makeup_type", sa.String(32), nullable=False, server_default="NORMAL"),
            sa.Column("legacy_exam_id", sa.Integer()),
            sa.Column("legacy_student_id", sa.Integer()),
            sa.Column("synced_at", sa.DateTime(timezone=True)),
            sa.Column("raw_snapshot", sa.JSON()),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("legacy_exam_id", "order_id", "round_no", "attempt_no", "subject_type", name="uq_education_exam_scores_legacy_attempt_subject"),
        )
        for column in ["order_id", "student_id", "subject_type", "pass_status", "payment_no", "attempt_no", "makeup_type", "legacy_exam_id", "legacy_student_id"]:
            op.create_index(f"ix_education_exam_scores_{column}", "education_exam_scores", [column])

    if not _table_exists(connection, "education_sync_tasks"):
        op.create_table(
            "education_sync_tasks",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id")),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id")),
            sa.Column("task_type", sa.String(40), nullable=False),
            sa.Column("task_status", sa.String(32), nullable=False, server_default="PENDING"),
            sa.Column("error_type", sa.String(64)),
            sa.Column("error_message", sa.String(1000)),
            sa.Column("request_payload", sa.JSON()),
            sa.Column("response_summary", sa.JSON()),
            sa.Column("started_at", sa.DateTime(timezone=True)),
            sa.Column("finished_at", sa.DateTime(timezone=True)),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        for column in ["order_id", "student_id", "task_type", "task_status", "error_type"]:
            op.create_index(f"ix_education_sync_tasks_{column}", "education_sync_tasks", [column])


def _apply_comments(connection) -> None:
    """Apply comments for the newly created tables."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    table_names = [
        "student_material_fields",
        "work_material_templates",
        "work_material_template_fields",
        "student_material_submissions",
        "education_exam_arrangements",
        "education_exam_scores",
        "education_sync_tasks",
    ]
    for table_name in table_names:
        table = Base.metadata.tables[table_name]
        existing_columns = {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}
        connection.exec_driver_sql(f"COMMENT ON TABLE {preparer.quote(table_name)} IS '{table.comment}'")
        for column in table.columns:
            if column.name not in existing_columns:
                continue
            comment = (column.comment or "").replace("'", "''")
            connection.exec_driver_sql(f"COMMENT ON COLUMN {preparer.quote(table_name)}.{preparer.quote(column.name)} IS '{comment}'")


def upgrade() -> None:
    """Create education lifecycle tables and permissions."""
    connection = op.get_bind()
    _create_tables(connection)
    _seed_permissions(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Drop education lifecycle tables and soft-delete permissions."""
    connection = op.get_bind()
    codes = [item[0] for item in PERMISSIONS]
    connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = TRUE WHERE code = ANY(:codes)"), {"codes": codes})
    for table_name in [
        "education_sync_tasks",
        "education_exam_scores",
        "education_exam_arrangements",
        "student_material_submissions",
        "work_material_template_fields",
        "work_material_templates",
        "student_material_fields",
    ]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
