"""add students and student order fields

Revision ID: 20260507_0025
Revises: 20260507_0024
Create Date: 2026-05-07
"""

from alembic import op
import sqlalchemy as sa


revision = "20260507_0025"
down_revision = "20260507_0024"
branch_labels = None
depends_on = None


EDUCATION_PERMISSIONS = [
    ("education:menu", "教务管理", "MENU", None, None, None, 45),
    ("education:student:group", "学员管理", "MENU", None, None, "education:menu", 10),
    ("education:student:menu", "学员列表", "MENU", "/education/students", "StudentList", "education:student:group", 1),
    ("education:student-order:menu", "订单管理", "MENU", "/education/student-orders", "StudentOrderList", "education:student:group", 2),
    ("education:student:create", "新增学员", "BUTTON", None, None, "education:student:menu", 1),
    ("education:student:update", "编辑学员", "BUTTON", None, None, "education:student:menu", 2),
    ("education:student:detail", "学员详情", "BUTTON", None, None, "education:student:menu", 3),
    ("education:student:export", "导出学员", "BUTTON", None, None, "education:student:menu", 4),
    ("education:student-order:detail", "订单详情", "BUTTON", None, None, "education:student-order:menu", 1),
    ("education:student-order:export", "导出订单", "BUTTON", None, None, "education:student-order:menu", 2),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists in the public schema."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists in the public schema."""
    inspector = sa.inspect(connection)
    return column_name in {column["name"] for column in inspector.get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one table index exists in the public schema."""
    inspector = sa.inspect(connection)
    return index_name in {index["name"] for index in inspector.get_indexes(table_name, schema="public")}


def _foreign_key_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one foreign key exists in the public schema."""
    inspector = sa.inspect(connection)
    return fk_name in {fk["name"] for fk in inspector.get_foreign_keys(table_name, schema="public")}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_permissions
            WHERE code = :code AND is_deleted = FALSE
            """
        ),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed education student permissions and grant them to super admin."""
    super_admin_role_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_roles
            WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE
            LIMIT 1
            """
        )
    ).scalar_one_or_none()

    for code, name, permission_type, path, route_name, parent_code, sort in EDUCATION_PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {
            "code": code,
            "name": name,
            "type": permission_type,
            "path": path,
            "route_name": route_name,
            "parent_id": parent_id,
            "sort": sort,
        }
        if existing_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (
                        parent_id, type, code, name, path, route_name, sort,
                        status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :parent_id, :type, :code, :name, :path, :route_name, :sort,
                        'ACTIVE', FALSE, 1, 1
                    )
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
                    SET parent_id = :parent_id,
                        type = :type,
                        name = :name,
                        path = :path,
                        route_name = :route_name,
                        sort = :sort,
                        status = 'ACTIVE',
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )
            permission_id = existing_id

        if super_admin_role_id is not None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    VALUES (:role_id, :permission_id, 1)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": super_admin_role_id, "permission_id": permission_id},
            )


def _create_students_table(connection) -> None:
    """Create the normalized student master table."""
    if _table_exists(connection, "students"):
        return
    op.create_table(
        "students",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("student_no", sa.String(length=64), nullable=False),
        sa.Column("student_name", sa.String(length=64), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False),
        sa.Column("id_card_no", sa.String(length=32), nullable=True),
        sa.Column("gender", sa.String(length=16), nullable=False, server_default="UNKNOWN"),
        sa.Column("age", sa.Integer(), nullable=True),
        sa.Column("wechat", sa.String(length=128), nullable=True),
        sa.Column("education_level", sa.String(length=64), nullable=True),
        sa.Column("region", sa.String(length=255), nullable=True),
        sa.Column("company_name", sa.String(length=128), nullable=True),
        sa.Column("company_post", sa.String(length=128), nullable=True),
        sa.Column("contact_address", sa.String(length=255), nullable=True),
        sa.Column("student_status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("latest_order_id", sa.Integer(), nullable=True),
        sa.Column("first_enrolled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_enrolled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("order_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("owner_id", sa.Integer(), nullable=True),
        sa.Column("recruiter_id", sa.Integer(), nullable=True),
        sa.Column("source_owner_id", sa.Integer(), nullable=True),
        sa.Column("source_type", sa.String(length=64), nullable=True),
        sa.Column("source_detail", sa.String(length=255), nullable=True),
        sa.Column("legacy_primary_student_id", sa.Integer(), nullable=True),
        sa.Column("legacy_student_ids", sa.JSON(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("student_no", name="uq_students_student_no"),
        sa.UniqueConstraint("phone", name="uq_students_phone"),
    )


def _add_c_order_columns(connection) -> None:
    """Add student-order extension fields to the unified order table."""
    columns = [
        ("student_id", sa.Column("student_id", sa.Integer(), nullable=True)),
        ("legacy_student_id", sa.Column("legacy_student_id", sa.Integer(), nullable=True)),
        ("legacy_student_num", sa.Column("legacy_student_num", sa.String(length=64), nullable=True)),
        ("legacy_class_id", sa.Column("legacy_class_id", sa.Integer(), nullable=True)),
        ("certificate_id", sa.Column("certificate_id", sa.Integer(), nullable=True)),
        ("certificate_name", sa.Column("certificate_name", sa.String(length=200), nullable=True)),
        ("enrollment_status", sa.Column("enrollment_status", sa.String(length=32), nullable=True)),
        ("student_order_type", sa.Column("student_order_type", sa.String(length=32), nullable=True)),
        ("exam_status", sa.Column("exam_status", sa.String(length=32), nullable=True)),
        ("certificate_status", sa.Column("certificate_status", sa.String(length=32), nullable=True)),
        ("receivable_amount", sa.Column("receivable_amount", sa.Numeric(18, 2), nullable=True)),
        ("unpaid_amount", sa.Column("unpaid_amount", sa.Numeric(18, 2), nullable=True)),
        ("paid_at", sa.Column("paid_at", sa.String(length=64), nullable=True)),
        ("invoice_status", sa.Column("invoice_status", sa.String(length=32), nullable=True)),
        ("refund_status", sa.Column("refund_status", sa.String(length=32), nullable=True)),
        ("source_owner_id", sa.Column("source_owner_id", sa.Integer(), nullable=True)),
        ("teacher_id", sa.Column("teacher_id", sa.Integer(), nullable=True)),
        ("recruiter_id", sa.Column("recruiter_id", sa.Integer(), nullable=True)),
        ("teaching_class_id", sa.Column("teaching_class_id", sa.Integer(), nullable=True)),
        ("apply_time", sa.Column("apply_time", sa.String(length=64), nullable=True)),
        ("certificate_number", sa.Column("certificate_number", sa.String(length=100), nullable=True)),
        ("student_material_snapshot", sa.Column("student_material_snapshot", sa.JSON(), nullable=True)),
        ("legacy_payload", sa.Column("legacy_payload", sa.JSON(), nullable=True)),
    ]
    for column_name, column in columns:
        if not _column_exists(connection, "c_orders", column_name):
            op.add_column("c_orders", column)

    index_specs = [
        ("ix_c_orders_student_id", ["student_id"], False),
        ("uq_c_orders_legacy_student_id", ["legacy_student_id"], True),
        ("ix_c_orders_legacy_class_id", ["legacy_class_id"], False),
        ("ix_c_orders_certificate_id", ["certificate_id"], False),
        ("ix_c_orders_enrollment_status", ["enrollment_status"], False),
        ("ix_c_orders_exam_status", ["exam_status"], False),
        ("ix_c_orders_source_owner_id", ["source_owner_id"], False),
    ]
    for index_name, columns_, unique in index_specs:
        if not _index_exists(connection, "c_orders", index_name):
            op.create_index(index_name, "c_orders", columns_, unique=unique)

    if not _foreign_key_exists(connection, "c_orders", "fk_c_orders_student_id_students"):
        op.create_foreign_key("fk_c_orders_student_id_students", "c_orders", "students", ["student_id"], ["id"])
    if not _foreign_key_exists(connection, "c_orders", "fk_c_orders_certificate_id_certificates"):
        op.create_foreign_key(
            "fk_c_orders_certificate_id_certificates",
            "c_orders",
            "certificates",
            ["certificate_id"],
            ["id"],
        )


def _create_students_indexes(connection) -> None:
    """Create performance indexes for the student list and migration lookups."""
    index_specs = [
        ("ix_students_student_status", ["student_status"], False),
        ("ix_students_latest_order_id", ["latest_order_id"], False),
        ("ix_students_owner_id", ["owner_id"], False),
        ("ix_students_source_owner_id", ["source_owner_id"], False),
        ("ix_students_created_at", ["created_at"], False),
        ("ix_students_legacy_primary_student_id", ["legacy_primary_student_id"], False),
    ]
    for index_name, columns, unique in index_specs:
        if not _index_exists(connection, "students", index_name):
            op.create_index(index_name, "students", columns, unique=unique)


def upgrade() -> None:
    """Create student master data, extend unified orders and seed permissions."""
    connection = op.get_bind()
    _create_students_table(connection)
    _create_students_indexes(connection)
    _add_c_order_columns(connection)
    _seed_permissions(connection)


def downgrade() -> None:
    """Remove student order fields, student table and seeded permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(EDUCATION_PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(
            sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})

    for fk_name in ["fk_c_orders_certificate_id_certificates", "fk_c_orders_student_id_students"]:
        if _foreign_key_exists(connection, "c_orders", fk_name):
            op.drop_constraint(fk_name, "c_orders", type_="foreignkey")

    for index_name in [
        "ix_c_orders_source_owner_id",
        "ix_c_orders_exam_status",
        "ix_c_orders_enrollment_status",
        "ix_c_orders_certificate_id",
        "ix_c_orders_legacy_class_id",
        "uq_c_orders_legacy_student_id",
        "ix_c_orders_student_id",
    ]:
        if _index_exists(connection, "c_orders", index_name):
            op.drop_index(index_name, table_name="c_orders")

    for column_name in [
        "legacy_payload",
        "student_material_snapshot",
        "certificate_number",
        "apply_time",
        "teaching_class_id",
        "recruiter_id",
        "teacher_id",
        "source_owner_id",
        "refund_status",
        "invoice_status",
        "paid_at",
        "unpaid_amount",
        "receivable_amount",
        "certificate_status",
        "exam_status",
        "student_order_type",
        "enrollment_status",
        "certificate_name",
        "certificate_id",
        "legacy_class_id",
        "legacy_student_num",
        "legacy_student_id",
        "student_id",
    ]:
        if _column_exists(connection, "c_orders", column_name):
            op.drop_column("c_orders", column_name)

    if _table_exists(connection, "students"):
        op.drop_table("students")
