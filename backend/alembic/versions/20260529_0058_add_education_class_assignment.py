"""add education class automatic assignment

Revision ID: 20260529_0058
Revises: 20260529_0057
Create Date: 2026-05-29 01:58:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260529_0058"
down_revision = "20260529_0057"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:class-assignment:menu", "自动分班记录", "MENU", "/education/class-assignments", "EducationClassAssignmentList", "education:class:group", 3),
    ("education:class-assignment:retry", "重试自动分班", "BUTTON", None, None, "education:class-assignment:menu", 1),
    ("education:class-assignment:batch-assign", "班主任分配", "BUTTON", None, None, "education:class-assignment:menu", 2),
]


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    return any(column["name"] == column_name for column in sa.inspect(connection).get_columns(table_name, schema="public"))


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    return any(index["name"] == index_name for index in sa.inspect(connection).get_indexes(table_name, schema="public"))


def _fk_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one foreign key exists."""
    return any(fk["name"] == fk_name for fk in sa.inspect(connection).get_foreign_keys(table_name, schema="public"))


def _seed_permissions(connection) -> None:
    """Seed automatic class assignment permissions and grant them to super admin."""
    rows = connection.execute(sa.text("SELECT id, code FROM unified_permissions WHERE is_deleted = false")).mappings().all()
    code_to_id = {row["code"]: row["id"] for row in rows}
    super_role_id = connection.execute(sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' LIMIT 1")).scalar_one_or_none()
    for code, name, type_, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = code_to_id.get(parent_code) if parent_code else None
        permission_id = code_to_id.get(code)
        if permission_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                    VALUES (:code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', false, 1, 1)
                    RETURNING id
                    """
                ),
                {"code": code, "name": name, "type": type_, "path": path, "route_name": route_name, "parent_id": parent_id, "sort": sort},
            ).scalar_one()
            code_to_id[code] = permission_id
        else:
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET name = :name, type = :type, path = :path, route_name = :route_name, parent_id = :parent_id,
                        sort = :sort, status = 'ACTIVE', is_deleted = false, updated_by = 1
                    WHERE id = :id
                    """
                ),
                {"id": permission_id, "name": name, "type": type_, "path": path, "route_name": route_name, "parent_id": parent_id, "sort": sort},
            )
        if super_role_id is not None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    SELECT :role_id, :permission_id, 1
                    WHERE NOT EXISTS (
                        SELECT 1 FROM unified_role_permissions WHERE role_id = :role_id AND permission_id = :permission_id
                    )
                    """
                ),
                {"role_id": super_role_id, "permission_id": permission_id},
            )


def upgrade() -> None:
    """Add automatic class assignment structure."""
    connection = op.get_bind()
    class_columns = [
        ("rule_id", sa.Column("rule_id", sa.Integer(), nullable=True, comment="分班规则ID")),
        ("certificate_id", sa.Column("certificate_id", sa.Integer(), nullable=True, comment="证书ID")),
        ("product_id", sa.Column("product_id", sa.Integer(), nullable=True, comment="产品ID")),
        ("capacity", sa.Column("capacity", sa.Integer(), nullable=True, comment="班级容量")),
        ("auto_assign_enabled", sa.Column("auto_assign_enabled", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否启用自动分班")),
        ("source_order_id", sa.Column("source_order_id", sa.Integer(), nullable=True, comment="来源订单ID")),
        ("source_batch_no", sa.Column("source_batch_no", sa.String(length=64), nullable=True, comment="来源批次号")),
    ]
    for column_name, column in class_columns:
        if not _column_exists(connection, "education_classes", column_name):
            op.add_column("education_classes", column)
    for constraint_name, local, remote in [
        ("fk_education_classes_rule_id", ["rule_id"], ["education_class_rules.id"]),
        ("fk_education_classes_certificate_id", ["certificate_id"], ["certificates.id"]),
        ("fk_education_classes_product_id", ["product_id"], ["course_products.id"]),
        ("fk_education_classes_source_order_id", ["source_order_id"], ["c_orders.id"]),
    ]:
        if not _fk_exists(connection, "education_classes", constraint_name):
            op.create_foreign_key(constraint_name, "education_classes", remote[0].split(".")[0], local, [remote[0].split(".")[1]])
    for index_name, columns in [
        ("ix_education_classes_rule_id", ["rule_id"]),
        ("ix_education_classes_certificate_id", ["certificate_id"]),
        ("ix_education_classes_product_id", ["product_id"]),
        ("ix_education_classes_auto_assign_enabled", ["auto_assign_enabled"]),
        ("ix_education_classes_source_order_id", ["source_order_id"]),
        ("ix_education_classes_source_batch_no", ["source_batch_no"]),
    ]:
        if not _index_exists(connection, "education_classes", index_name):
            op.create_index(index_name, "education_classes", columns)

    if not _column_exists(connection, "education_class_rules", "assignment_cursor"):
        op.add_column("education_class_rules", sa.Column("assignment_cursor", sa.Integer(), nullable=False, server_default="0", comment="分班轮询游标"))

    if not _table_exists(connection, "education_class_assignment_records"):
        op.create_table(
            "education_class_assignment_records",
            sa.Column("order_id", sa.Integer(), nullable=False, comment="订单ID"),
            sa.Column("order_no", sa.String(length=64), nullable=True, comment="订单号快照"),
            sa.Column("student_id", sa.Integer(), nullable=True, comment="学员ID"),
            sa.Column("student_name_snapshot", sa.String(length=64), nullable=True, comment="学员姓名快照"),
            sa.Column("phone_snapshot", sa.String(length=32), nullable=True, comment="手机号快照"),
            sa.Column("product_id", sa.Integer(), nullable=True, comment="产品ID"),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=True, comment="产品名称快照"),
            sa.Column("certificate_id", sa.Integer(), nullable=True, comment="证书ID"),
            sa.Column("certificate_name_snapshot", sa.String(length=200), nullable=True, comment="证书名称快照"),
            sa.Column("rule_id", sa.Integer(), nullable=True, comment="命中分班规则ID"),
            sa.Column("rule_name_snapshot", sa.String(length=128), nullable=True, comment="分班规则名称快照"),
            sa.Column("class_id", sa.Integer(), nullable=True, comment="目标班级ID"),
            sa.Column("class_name_snapshot", sa.String(length=128), nullable=True, comment="目标班级名称快照"),
            sa.Column("head_teacher_id", sa.Integer(), nullable=True, comment="班主任ID"),
            sa.Column("head_teacher_name_snapshot", sa.String(length=64), nullable=True, comment="班主任姓名快照"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="FAILED", comment="状态"),
            sa.Column("failure_reason", sa.Text(), nullable=True, comment="失败原因"),
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0", comment="重试次数"),
            sa.Column("handled_by", sa.Integer(), nullable=True, comment="处理人ID"),
            sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True, comment="处理时间"),
            sa.Column("source", sa.String(length=32), nullable=False, server_default="ORDER_EFFECTIVE", comment="触发来源"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
            sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"]),
            sa.ForeignKeyConstraint(["rule_id"], ["education_class_rules.id"]),
            sa.ForeignKeyConstraint(["class_id"], ["education_classes.id"]),
            sa.ForeignKeyConstraint(["head_teacher_id"], ["unified_users.id"]),
            sa.PrimaryKeyConstraint("id"),
            comment="教务自动分班记录表",
        )
    for index_name, columns in [
        ("ix_education_class_assignment_records_order_id", ["order_id"]),
        ("ix_education_class_assignment_records_order_no", ["order_no"]),
        ("ix_education_class_assignment_records_student_id", ["student_id"]),
        ("ix_education_class_assignment_records_product_id", ["product_id"]),
        ("ix_education_class_assignment_records_certificate_id", ["certificate_id"]),
        ("ix_education_class_assignment_records_rule_id", ["rule_id"]),
        ("ix_education_class_assignment_records_class_id", ["class_id"]),
        ("ix_education_class_assignment_records_head_teacher_id", ["head_teacher_id"]),
        ("ix_education_class_assignment_records_status", ["status"]),
        ("ix_education_class_assignment_records_source", ["source"]),
    ]:
        if not _index_exists(connection, "education_class_assignment_records", index_name):
            op.create_index(index_name, "education_class_assignment_records", columns)
    _seed_permissions(connection)


def downgrade() -> None:
    """Drop automatic class assignment structure."""
    connection = op.get_bind()
    codes = [row[0] for row in PERMISSIONS]
    connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = true WHERE code = ANY(:codes)"), {"codes": codes})
    if _table_exists(connection, "education_class_assignment_records"):
        op.drop_table("education_class_assignment_records")
    if _column_exists(connection, "education_class_rules", "assignment_cursor"):
        op.drop_column("education_class_rules", "assignment_cursor")
    for column_name in ["source_batch_no", "source_order_id", "auto_assign_enabled", "capacity", "product_id", "certificate_id", "rule_id"]:
        if _column_exists(connection, "education_classes", column_name):
            op.drop_column("education_classes", column_name)
