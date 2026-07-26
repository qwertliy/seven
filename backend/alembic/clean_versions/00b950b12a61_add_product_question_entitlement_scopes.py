"""add product question entitlement scopes

Revision ID: 00b950b12a61
Revises: ec777e38b2a5
Create Date: 2026-07-26 14:46:48.761468
"""
from alembic import op
import sqlalchemy as sa



revision = '00b950b12a61'
down_revision = 'ec777e38b2a5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    existing_columns = {item["name"] for item in inspector.get_columns("course_skus")} if inspector.has_table("course_skus") else set()
    if "question_scope_type" not in existing_columns:
        op.add_column("course_skus", sa.Column("question_scope_type", sa.String(length=32), nullable=True, comment="题目范围类型"))

    existing_bank_columns = {item["name"] for item in inspector.get_columns("new_question_banks")} if inspector.has_table("new_question_banks") else set()
    if "certificate_id" not in existing_bank_columns:
        op.add_column("new_question_banks", sa.Column("certificate_id", sa.Integer(), nullable=True, comment="适用证书ID"))
    if inspector.has_table("new_question_banks") and "ix_new_question_banks_certificate_id" not in {
        item["name"] for item in sa.inspect(connection).get_indexes("new_question_banks")
    }:
        op.create_index("ix_new_question_banks_certificate_id", "new_question_banks", ["certificate_id"], unique=False)
    if "is_default" not in existing_bank_columns:
        op.add_column("new_question_banks", sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否默认题库"))
        op.alter_column("new_question_banks", "is_default", server_default=None)

    if not inspector.has_table("course_product_sku_scopes"):
        op.create_table(
            "course_product_sku_scopes",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("product_sku_id", sa.Integer(), nullable=False, comment="产品SKU关系ID"),
            sa.Column("question_bank_id", sa.Integer(), nullable=False, comment="题库ID"),
            sa.Column("subject_scope_type", sa.String(length=16), nullable=False, server_default="ALL", comment="科目范围类型"),
            sa.Column("subject_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'"), comment="指定科目ID列表"),
            sa.Column("chapter_scope_type", sa.String(length=16), nullable=False, server_default="ALL", comment="章节范围类型"),
            sa.Column("chapter_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'"), comment="指定章节ID列表"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="更新时间"),
            sa.ForeignKeyConstraint(["product_sku_id"], ["course_product_skus.id"]),
            sa.ForeignKeyConstraint(["question_bank_id"], ["new_question_banks.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("product_sku_id", name="uq_course_product_sku_scopes_product_sku"),
            comment="产品SKU题库权益范围表",
        )
        op.create_index("ix_course_product_sku_scopes_product_sku_id", "course_product_sku_scopes", ["product_sku_id"], unique=False)
        op.create_index("ix_course_product_sku_scopes_question_bank_id", "course_product_sku_scopes", ["question_bank_id"], unique=False)

    permission_parent = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'product:package:menu' AND is_deleted = false LIMIT 1")
    ).scalar_one_or_none()
    if permission_parent is not None:
        permission_id = connection.execute(
            sa.text("SELECT id FROM unified_permissions WHERE code = 'product:package:question-bank-scope:update' LIMIT 1")
        ).scalar_one_or_none()
        if permission_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (parent_id, type, code, name, path, route_name, sort, status, is_deleted, created_by, updated_by)
                    VALUES (:parent_id, 'BUTTON', 'product:package:question-bank-scope:update', '配置题库权益', NULL, NULL, 9, 'ACTIVE', false, 1, 1)
                    RETURNING id
                    """
                ),
                {"parent_id": permission_parent},
            ).scalar_one()
        else:
            connection.execute(
                sa.text("UPDATE unified_permissions SET parent_id = :parent_id, type = 'BUTTON', name = '配置题库权益', sort = 9, status = 'ACTIVE', is_deleted = false, updated_by = 1 WHERE id = :permission_id"),
                {"parent_id": permission_parent, "permission_id": permission_id},
            )
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT role_id, :permission_id, 1
                FROM unified_role_permissions
                WHERE permission_id = :parent_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"parent_id": permission_parent, "permission_id": permission_id},
        )


def downgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if inspector.has_table("course_product_sku_scopes"):
        indexes = {item["name"] for item in inspector.get_indexes("course_product_sku_scopes")}
        for index_name in ("ix_course_product_sku_scopes_product_sku_id", "ix_course_product_sku_scopes_question_bank_id"):
            if index_name in indexes:
                op.drop_index(index_name, table_name="course_product_sku_scopes")
        op.drop_table("course_product_sku_scopes")
    if inspector.has_table("new_question_banks"):
        columns = {item["name"] for item in inspector.get_columns("new_question_banks")}
        indexes = {item["name"] for item in inspector.get_indexes("new_question_banks")}
        if "ix_new_question_banks_certificate_id" in indexes:
            op.drop_index("ix_new_question_banks_certificate_id", table_name="new_question_banks")
        if "is_default" in columns:
            op.drop_column("new_question_banks", "is_default")
        if "certificate_id" in columns:
            op.drop_column("new_question_banks", "certificate_id")
    if inspector.has_table("course_skus") and "question_scope_type" in {item["name"] for item in inspector.get_columns("course_skus")}:
        op.drop_column("course_skus", "question_scope_type")
    permission_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'product:package:question-bank-scope:update' LIMIT 1")
    ).scalar_one_or_none()
    if permission_id is not None:
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("UPDATE unified_permissions SET parent_id = NULL, status = 'DISABLED', is_deleted = true, updated_by = 1 WHERE id = :permission_id"), {"permission_id": permission_id})
