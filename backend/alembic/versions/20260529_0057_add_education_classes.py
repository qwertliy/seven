"""add education classes and class rules

Revision ID: 20260529_0057
Revises: 20260529_0056
Create Date: 2026-05-29 00:57:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260529_0057"
down_revision = "20260529_0056"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:class:group", "班级管理", "MENU", None, None, "education:menu", 17),
    ("education:class:menu", "班级列表", "MENU", "/education/classes", "EducationClassList", "education:class:group", 1),
    ("education:class:create", "新增班级", "BUTTON", None, None, "education:class:menu", 1),
    ("education:class:update", "编辑班级", "BUTTON", None, None, "education:class:menu", 2),
    ("education:class:student:add", "拉取班级学员", "BUTTON", None, None, "education:class:menu", 3),
    ("education:class:student:remove", "移除班级学员", "BUTTON", None, None, "education:class:menu", 4),
    ("education:class-rule:menu", "分班规则", "MENU", "/education/class-rules", "EducationClassRuleList", "education:class:group", 2),
    ("education:class-rule:create", "新增分班规则", "BUTTON", None, None, "education:class-rule:menu", 1),
    ("education:class-rule:update", "编辑分班规则", "BUTTON", None, None, "education:class-rule:menu", 2),
    ("education:class-rule:delete", "删除分班规则", "BUTTON", None, None, "education:class-rule:menu", 3),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    return any(index["name"] == index_name for index in sa.inspect(connection).get_indexes(table_name, schema="public"))


def _seed_permissions(connection) -> None:
    """Seed class management permissions and grant them to super admin."""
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
    """Create education class tables and class management permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_classes"):
        op.create_table(
            "education_classes",
            sa.Column("class_name", sa.String(length=128), nullable=False, comment="班级名称"),
            sa.Column("class_no", sa.String(length=64), nullable=False, comment="班级号"),
            sa.Column("generation_method", sa.String(length=32), nullable=False, server_default="MANUAL", comment="生成方式"),
            sa.Column("head_teacher_id", sa.Integer(), nullable=False, comment="班主任ID"),
            sa.Column("head_teacher_name", sa.String(length=64), nullable=False, comment="班主任姓名"),
            sa.Column("student_count", sa.Integer(), nullable=False, server_default="0", comment="学员总数"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.ForeignKeyConstraint(["head_teacher_id"], ["unified_users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("class_no", name="uq_education_classes_class_no"),
            comment="教务班级表",
        )
    for index_name, columns in [
        ("ix_education_classes_class_name", ["class_name"]),
        ("ix_education_classes_generation_method", ["generation_method"]),
        ("ix_education_classes_head_teacher_id", ["head_teacher_id"]),
        ("ix_education_classes_status", ["status"]),
    ]:
        if not _index_exists(connection, "education_classes", index_name):
            op.create_index(index_name, "education_classes", columns)

    if not _table_exists(connection, "education_class_students"):
        op.create_table(
            "education_class_students",
            sa.Column("class_id", sa.Integer(), nullable=False, comment="班级ID"),
            sa.Column("student_id", sa.Integer(), nullable=False, comment="学员ID"),
            sa.Column("order_id", sa.Integer(), nullable=True, comment="订单ID"),
            sa.Column("product_id", sa.Integer(), nullable=True, comment="产品ID"),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=True, comment="产品名称快照"),
            sa.Column("certificate_id", sa.Integer(), nullable=True, comment="证书ID"),
            sa.Column("certificate_name_snapshot", sa.String(length=200), nullable=True, comment="证书名称快照"),
            sa.Column("student_name_snapshot", sa.String(length=64), nullable=False, comment="学员姓名快照"),
            sa.Column("phone_snapshot", sa.String(length=32), nullable=True, comment="手机号快照"),
            sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False, comment="加入时间"),
            sa.Column("join_method", sa.String(length=32), nullable=False, server_default="MANUAL", comment="加入方式"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.ForeignKeyConstraint(["class_id"], ["education_classes.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
            sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("class_id", "student_id", name="uq_education_class_students_class_student"),
            comment="教务班级学员表",
        )
    for index_name, columns in [
        ("ix_education_class_students_class_id", ["class_id"]),
        ("ix_education_class_students_student_id", ["student_id"]),
        ("ix_education_class_students_order_id", ["order_id"]),
        ("ix_education_class_students_product_id", ["product_id"]),
        ("ix_education_class_students_certificate_id", ["certificate_id"]),
        ("ix_education_class_students_join_method", ["join_method"]),
        ("ix_education_class_students_status", ["status"]),
    ]:
        if not _index_exists(connection, "education_class_students", index_name):
            op.create_index(index_name, "education_class_students", columns)

    if not _table_exists(connection, "education_class_rules"):
        op.create_table(
            "education_class_rules",
            sa.Column("rule_name", sa.String(length=128), nullable=False, comment="规则名称"),
            sa.Column("certificate_id", sa.Integer(), nullable=False, comment="证书ID"),
            sa.Column("certificate_name_snapshot", sa.String(length=200), nullable=False, comment="证书名称快照"),
            sa.Column("default_capacity", sa.Integer(), nullable=False, server_default="50", comment="默认班级容量"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"]),
            sa.PrimaryKeyConstraint("id"),
            comment="教务分班规则表",
        )
    for index_name, columns in [
        ("ix_education_class_rules_rule_name", ["rule_name"]),
        ("ix_education_class_rules_certificate_id", ["certificate_id"]),
        ("ix_education_class_rules_status", ["status"]),
    ]:
        if not _index_exists(connection, "education_class_rules", index_name):
            op.create_index(index_name, "education_class_rules", columns)

    if not _table_exists(connection, "education_class_rule_products"):
        op.create_table(
            "education_class_rule_products",
            sa.Column("rule_id", sa.Integer(), nullable=False, comment="分班规则ID"),
            sa.Column("product_id", sa.Integer(), nullable=False, comment="产品ID"),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=False, comment="产品名称快照"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.ForeignKeyConstraint(["rule_id"], ["education_class_rules.id"]),
            sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("rule_id", "product_id", name="uq_education_class_rule_products_rule_product"),
            comment="教务分班规则产品关联表",
        )
    for index_name, columns in [
        ("ix_education_class_rule_products_rule_id", ["rule_id"]),
        ("ix_education_class_rule_products_product_id", ["product_id"]),
    ]:
        if not _index_exists(connection, "education_class_rule_products", index_name):
            op.create_index(index_name, "education_class_rule_products", columns)

    if not _table_exists(connection, "education_class_rule_teachers"):
        op.create_table(
            "education_class_rule_teachers",
            sa.Column("rule_id", sa.Integer(), nullable=False, comment="分班规则ID"),
            sa.Column("teacher_id", sa.Integer(), nullable=False, comment="班主任ID"),
            sa.Column("teacher_name_snapshot", sa.String(length=64), nullable=False, comment="班主任姓名快照"),
            sa.Column("weight", sa.Integer(), nullable=False, server_default="1", comment="权重"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.ForeignKeyConstraint(["rule_id"], ["education_class_rules.id"]),
            sa.ForeignKeyConstraint(["teacher_id"], ["unified_users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("rule_id", "teacher_id", name="uq_education_class_rule_teachers_rule_teacher"),
            comment="教务分班规则班主任关联表",
        )
    for index_name, columns in [
        ("ix_education_class_rule_teachers_rule_id", ["rule_id"]),
        ("ix_education_class_rule_teachers_teacher_id", ["teacher_id"]),
    ]:
        if not _index_exists(connection, "education_class_rule_teachers", index_name):
            op.create_index(index_name, "education_class_rule_teachers", columns)

    _seed_permissions(connection)


def downgrade() -> None:
    """Drop education class tables and soft-delete class permissions."""
    connection = op.get_bind()
    codes = [row[0] for row in PERMISSIONS]
    connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = true WHERE code = ANY(:codes)"), {"codes": codes})
    for table_name in [
        "education_class_rule_teachers",
        "education_class_rule_products",
        "education_class_rules",
        "education_class_students",
        "education_classes",
    ]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
