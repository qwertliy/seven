"""student identity profile ocr

Revision ID: 20260608_0087
Revises: 20260605_0086
Create Date: 2026-06-08
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260608_0087"
down_revision = "20260605_0086"
branch_labels = None
depends_on = None


STUDENT_IDENTITY_COLUMNS = [
    ("nation", sa.String(length=32), "民族"),
    ("household_region", sa.JSON(), "户口所在地"),
    ("id_card_address", sa.String(length=255), "身份证地址"),
    ("id_card_front_file", sa.JSON(), "身份证正面附件"),
    ("id_card_back_file", sa.JSON(), "身份证反面附件"),
    ("id_card_ocr_status", sa.String(length=32), "身份证OCR状态"),
    ("id_card_ocr_raw", sa.JSON(), "身份证OCR原始结果"),
    ("id_card_ocr_at", sa.DateTime(timezone=True), "身份证OCR识别时间"),
    ("school_name", sa.String(length=128), "所在学校"),
    ("graduation_date", sa.String(length=32), "毕业时间"),
    ("education_certificate_file", sa.JSON(), "学历证明附件"),
    ("education_certificate_ocr_status", sa.String(length=32), "学历证明OCR状态"),
    ("education_certificate_ocr_raw", sa.JSON(), "学历证明OCR原始结果"),
    ("education_certificate_ocr_at", sa.DateTime(timezone=True), "学历证明OCR识别时间"),
]

PERMISSIONS = [
    ("education:student:id-card-view", "查看学员身份证附件", 9),
    ("education:student:id-card-ocr", "触发学员身份证OCR", 10),
    ("education:student:education-certificate-view", "查看学员学历证明附件", 11),
    ("education:student:education-certificate-ocr", "触发学员学历证明OCR", 12),
]


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _permission_id_by_code(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(connection, code: str, name: str, sort: int) -> None:
    """Insert or update one student button permission."""
    parent_id = _permission_id_by_code(connection, "education:student:menu")
    if parent_id is None:
        return
    existing_id = _permission_id_by_code(connection, code)
    payload = {"id": existing_id, "parent_id": parent_id, "code": code, "name": name, "sort": sort}
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (:parent_id, 'BUTTON', :code, :name, :sort, 'ACTIVE', FALSE, 1, 1)
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        permission_id = existing_id
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = 'BUTTON',
                    name = :name,
                    sort = :sort,
                    status = 'ACTIVE',
                    is_deleted = FALSE,
                    updated_by = 1
                WHERE id = :id
                """
            ),
            payload,
        )
    role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if role_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                VALUES (:role_id, :permission_id, 1)
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"role_id": role_id, "permission_id": permission_id},
        )


def _apply_comments(connection) -> None:
    """Apply comments for newly added student columns."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    for column_name, _type, comment in STUDENT_IDENTITY_COLUMNS:
        connection.exec_driver_sql(
            f"COMMENT ON COLUMN {preparer.quote('students')}.{preparer.quote(column_name)} IS '{comment}'"
        )


def upgrade() -> None:
    """Add student identity profile fields and permissions."""
    connection = op.get_bind()
    for column_name, column_type, _comment in STUDENT_IDENTITY_COLUMNS:
        if not _column_exists(connection, "students", column_name):
            op.add_column("students", sa.Column(column_name, column_type, nullable=True))
    _apply_comments(connection)
    for code, name, sort in PERMISSIONS:
        _seed_permission(connection, code, name, sort)


def downgrade() -> None:
    """Drop student identity profile fields and permissions."""
    connection = op.get_bind()
    for code, _name, _sort in PERMISSIONS:
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE code = :code"), {"code": code})
    for column_name, _column_type, _comment in reversed(STUDENT_IDENTITY_COLUMNS):
        if _column_exists(connection, "students", column_name):
            op.drop_column("students", column_name)
