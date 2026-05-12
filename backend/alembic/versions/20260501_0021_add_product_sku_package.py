"""add product sku and package modules

Revision ID: 20260501_0021
Revises: 20260429_0020
Create Date: 2026-05-01
"""

from alembic import op
import sqlalchemy as sa


revision = "20260501_0021"
down_revision = "20260429_0020"
branch_labels = None
depends_on = None


PRODUCT_PERMISSIONS = [
    ("product:sku:menu", "SKU服务项", "MENU", "/education/product-skus", "ProductSku", "product:menu", 43),
    ("product:package:menu", "产品套餐", "MENU", "/education/course-products", "CourseProduct", "product:menu", 44),
    ("product:sku:create", "新增SKU", "BUTTON", None, None, "product:sku:menu", 1),
    ("product:sku:update", "编辑SKU", "BUTTON", None, None, "product:sku:menu", 2),
    ("product:sku:disable", "启用/停用SKU", "BUTTON", None, None, "product:sku:menu", 3),
    ("product:package:create", "新增产品", "BUTTON", None, None, "product:package:menu", 1),
    ("product:package:update", "配置产品", "BUTTON", None, None, "product:package:menu", 2),
    ("product:package:on-shelf", "上架产品", "BUTTON", None, None, "product:package:menu", 3),
    ("product:package:off-shelf", "下架产品", "BUTTON", None, None, "product:package:menu", 4),
    ("product:package:copy", "复制产品", "BUTTON", None, None, "product:package:menu", 5),
    ("product:package:export", "导出产品", "BUTTON", None, None, "product:package:menu", 6),
    ("product:package:preview", "交付预览", "BUTTON", None, None, "product:package:menu", 7),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one database table exists."""
    inspector = sa.inspect(connection)
    return table_name in inspector.get_table_names(schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one database index exists."""
    inspector = sa.inspect(connection)
    return index_name in {
        index["name"] for index in inspector.get_indexes(table_name, schema="public")
    }


def _create_index_if_missing(connection, index_name: str, table_name: str, columns: list[str]) -> None:
    """Create one index when it is not already present."""
    if not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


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
    """Seed product SKU/package permissions and grant them to super admin."""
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
    for code, name, permission_type, path, route_name, parent_code, sort in PRODUCT_PERMISSIONS:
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


def upgrade() -> None:
    """Create SKU/product tables and seed functional permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "course_skus"):
        op.create_table(
            "course_skus",
            sa.Column("sku_code", sa.String(length=64), nullable=False),
            sa.Column("sku_name", sa.String(length=100), nullable=False),
            sa.Column("category", sa.String(length=32), nullable=False),
            sa.Column("delivery_template", sa.String(length=32), nullable=False),
            sa.Column("activation_rule_type", sa.String(length=32), nullable=True),
            sa.Column("activation_rule_config", sa.JSON(), nullable=True),
            sa.Column("resource_refs", sa.JSON(), nullable=True),
            sa.Column("sale_mode", sa.String(length=32), nullable=False),
            sa.Column("base_price", sa.Numeric(12, 2), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="DRAFT"),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("sku_code", name="uq_course_skus_code"),
        )
    if not _table_exists(connection, "course_sku_certificates"):
        op.create_table(
            "course_sku_certificates",
            sa.Column("sku_id", sa.Integer(), sa.ForeignKey("course_skus.id"), nullable=False),
            sa.Column("certificate_id", sa.Integer(), sa.ForeignKey("certificates.id"), nullable=False),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("sku_id", "certificate_id", name="uq_course_sku_certificates_sku_certificate"),
        )
    if not _table_exists(connection, "course_products"):
        op.create_table(
            "course_products",
            sa.Column("product_code", sa.String(length=64), nullable=False),
            sa.Column("product_name", sa.String(length=100), nullable=False),
            sa.Column("certificate_id", sa.Integer(), sa.ForeignKey("certificates.id"), nullable=False),
            sa.Column("product_type", sa.String(length=32), nullable=False),
            sa.Column("class_tag", sa.String(length=32), nullable=True),
            sa.Column("sales_channel", sa.String(length=32), nullable=False),
            sa.Column("sale_price", sa.Numeric(12, 2), nullable=True),
            sa.Column("original_price", sa.Numeric(12, 2), nullable=True),
            sa.Column("is_agreement_price", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("validity_type", sa.String(length=32), nullable=True),
            sa.Column("validity_days", sa.Integer(), nullable=True),
            sa.Column("sale_scope", sa.JSON(), nullable=True),
            sa.Column("delivery_summary", sa.String(length=255), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="DRAFT"),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("product_code", name="uq_course_products_code"),
        )
    if not _table_exists(connection, "course_product_skus"):
        op.create_table(
            "course_product_skus",
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("course_products.id"), nullable=False),
            sa.Column("sku_id", sa.Integer(), sa.ForeignKey("course_skus.id"), nullable=False),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("limit_count", sa.Integer(), nullable=True),
            sa.Column("sku_item_type", sa.String(length=32), nullable=False, server_default="STANDARD"),
            sa.Column("rule_override", sa.JSON(), nullable=True),
            sa.Column("display_name", sa.String(length=100), nullable=True),
            sa.Column("display_description", sa.String(length=255), nullable=True),
            sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("product_id", "sku_id", name="uq_course_product_skus_product_sku"),
        )

    for index_name, table_name, columns in [
        ("ix_course_skus_category", "course_skus", ["category"]),
        ("ix_course_skus_status", "course_skus", ["status"]),
        ("ix_course_skus_created_at", "course_skus", ["created_at"]),
        ("ix_course_sku_certificates_certificate_status", "course_sku_certificates", ["certificate_id", "status"]),
        ("ix_course_products_certificate", "course_products", ["certificate_id"]),
        ("ix_course_products_status", "course_products", ["status"]),
        ("ix_course_products_created_at", "course_products", ["created_at"]),
        ("ix_course_product_skus_product_sort", "course_product_skus", ["product_id", "sort"]),
    ]:
        _create_index_if_missing(connection, index_name, table_name, columns)

    _seed_permissions(connection)


def downgrade() -> None:
    """Drop product tables and remove product permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(PRODUCT_PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
    for table_name in ["course_product_skus", "course_products", "course_sku_certificates", "course_skus"]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
