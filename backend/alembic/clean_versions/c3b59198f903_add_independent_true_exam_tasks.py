"""add independent true exam tasks

Revision ID: c3b59198f903
Revises: 9eca40567bfa
Create Date: 2026-07-21 12:33:06.603841
"""
from alembic import op
import sqlalchemy as sa



revision = 'c3b59198f903'
down_revision = '9eca40567bfa'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the true-exam task table and seed its independent permissions idempotently."""
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if "true_exam_tasks" not in inspector.get_table_names():
        op.create_table(
            "true_exam_tasks",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
            sa.Column("task_no", sa.String(length=32), nullable=False, comment="真题考试任务编号"),
            sa.Column("task_name", sa.String(length=200), nullable=False, comment="真题考试名称"),
            sa.Column("paper_id", sa.Integer(), sa.ForeignKey("exam_papers.id"), nullable=False, comment="固定真题试卷ID"),
            sa.Column("scope_name", sa.String(length=200), nullable=False, comment="考试开放范围"),
            sa.Column("start_at", sa.DateTime(timezone=True), nullable=True, comment="考试开放时间"),
            sa.Column("end_at", sa.DateTime(timezone=True), nullable=True, comment="考试截止时间"),
            sa.Column("assigned_count", sa.Integer(), server_default="0", nullable=False, comment="开放人数"),
            sa.Column("submitted_count", sa.Integer(), server_default="0", nullable=False, comment="已交卷人数"),
            sa.Column("average_score", sa.Numeric(10, 2), nullable=True, comment="平均分"),
            sa.Column("pass_rate", sa.Numeric(10, 2), nullable=True, comment="通过率"),
            sa.Column("status", sa.String(length=32), server_default="DRAFT", nullable=False, comment="任务状态"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False, comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.UniqueConstraint("task_no", name="uq_true_exam_tasks_task_no"),
            comment="真题考试任务表",
        )
    for index_name, table_name, columns in (
        ("ix_true_exam_tasks_task_no", "true_exam_tasks", ["task_no"]),
        ("ix_true_exam_tasks_paper_id", "true_exam_tasks", ["paper_id"]),
        ("ix_true_exam_tasks_status", "true_exam_tasks", ["status"]),
    ):
        existing_indexes = {item["name"] for item in sa.inspect(connection).get_indexes(table_name)}
        if index_name not in existing_indexes:
            op.create_index(index_name, table_name, columns)

    permission_rows = [
        ("education:true-exam:group", "真题库与考试", "MENU", None, None, "product:menu", 30),
        ("education:true-exam-task:menu", "真题考试", "MENU", "/education/true-exams", "TrueExamTaskList", "education:true-exam:group", 2),
        ("education:true-exam-task:view", "查看真题考试", "VIEW", None, None, "education:true-exam-task:menu", 1),
        ("education:true-exam-task:create", "新建真题考试", "BUTTON", None, None, "education:true-exam-task:menu", 2),
        ("education:true-exam-task:update", "编辑真题考试", "BUTTON", None, None, "education:true-exam-task:menu", 3),
        ("education:true-exam-task:delete", "删除真题考试", "BUTTON", None, None, "education:true-exam-task:menu", 4),
        ("education:true-exam-task:export", "导出真题考试", "BUTTON", None, None, "education:true-exam-task:menu", 5),
        ("education:true-exam-task:detail", "查看作答详情", "BUTTON", None, None, "education:true-exam-task:menu", 6),
    ]
    permission_ids: dict[str, int] = {}
    for code, name, permission_type, path, route_name, parent_code, sort in permission_rows:
        parent_id = permission_ids.get(parent_code) if parent_code else None
        if parent_id is None and parent_code:
            parent_id = connection.execute(sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"), {"code": parent_code}).scalar_one_or_none()
        existing = connection.execute(sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"), {"code": code}).scalar_one_or_none()
        if existing is None:
            existing = connection.execute(sa.text("""
                INSERT INTO unified_permissions (parent_id, type, code, name, path, route_name, sort, status, is_deleted, created_by, updated_by)
                VALUES (:parent_id, :type, :code, :name, :path, :route_name, :sort, 'ACTIVE', false, 1, 1)
                RETURNING id
            """), {"parent_id": parent_id, "type": permission_type, "code": code, "name": name, "path": path, "route_name": route_name, "sort": sort}).scalar_one()
        else:
            connection.execute(sa.text("""
                UPDATE unified_permissions SET parent_id = :parent_id, type = :type, name = :name, path = :path,
                    route_name = :route_name, sort = :sort, status = 'ACTIVE', is_deleted = false, updated_by = 1
                WHERE id = :id
            """), {"id": existing, "parent_id": parent_id, "type": permission_type, "name": name, "path": path, "route_name": route_name, "sort": sort})
        permission_ids[code] = int(existing)

    connection.execute(sa.text("""
        UPDATE unified_permissions
        SET parent_id = :parent_id, sort = 1, status = 'ACTIVE', is_deleted = false, updated_by = 1
        WHERE code = 'education:exam-paper:menu'
    """), {"parent_id": permission_ids["education:true-exam:group"]})

    menu_id = permission_ids["education:true-exam-task:menu"]
    for source_code, target_code in (
        ("education:true-exam:group", "education:true-exam-task:menu"),
        ("education:true-exam-task:menu", "education:true-exam-task:view"),
    ):
        connection.execute(sa.text("""
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :permission_id, 1 FROM unified_role_permissions WHERE permission_id = :source_id
            ON CONFLICT (role_id, permission_id) DO NOTHING
        """), {"permission_id": permission_ids[target_code], "source_id": permission_ids[source_code]})
    for code, permission_id in permission_ids.items():
        if code in {"education:true-exam:group", "education:true-exam-task:menu"}:
            continue
        connection.execute(sa.text("""
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :permission_id, 1 FROM unified_role_permissions WHERE permission_id = :source_id
            ON CONFLICT (role_id, permission_id) DO NOTHING
        """), {"permission_id": permission_id, "source_id": menu_id})


def downgrade() -> None:
    """Remove only the independent true-exam objects created by this migration."""
    connection = op.get_bind()
    permission_codes = [
        "education:true-exam-task:delete",
        "education:true-exam-task:update",
        "education:true-exam-task:create",
        "education:true-exam-task:view",
        "education:true-exam-task:menu",
        "education:true-exam:group",
    ]
    connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id IN (SELECT id FROM unified_permissions WHERE code = ANY(:codes))"), {"codes": permission_codes})
    connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = true, status = 'DISABLED' WHERE code = ANY(:codes)"), {"codes": permission_codes})
    if "true_exam_tasks" in sa.inspect(connection).get_table_names():
        op.drop_table("true_exam_tasks")
