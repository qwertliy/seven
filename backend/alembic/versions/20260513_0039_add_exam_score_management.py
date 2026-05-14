"""add exam score management fields

Revision ID: 20260513_0039
Revises: 20260513_0038
Create Date: 2026-05-13
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260513_0039"
down_revision = "20260513_0038"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:exam:menu", "考试管理", "MENU", None, None, "education:menu", 30),
    ("education:exam-score:menu", "成绩管理", "MENU", "/education/exam-scores", "EducationExamScore", "education:exam:menu", 1),
    ("education:exam-score:detail", "查看成绩详情", "BUTTON", None, None, "education:exam-score:menu", 1),
    ("education:exam-score:sync", "同步老系统成绩", "BUTTON", None, None, "education:exam-score:menu", 2),
]


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column already exists."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index already exists."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _constraint_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one unique constraint already exists."""
    constraints = sa.inspect(connection).get_unique_constraints(table_name, schema="public")
    return constraint_name in {constraint["name"] for constraint in constraints}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"), {"code": code}).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed exam score permissions and grant them to super admin."""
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


def _extend_score_table(connection) -> None:
    """Add score management columns to education exam scores."""
    if not _column_exists(connection, "education_exam_scores", "payment_no"):
        op.add_column("education_exam_scores", sa.Column("payment_no", sa.Integer(), nullable=False, server_default="1"))
    if not _column_exists(connection, "education_exam_scores", "attempt_no"):
        op.add_column("education_exam_scores", sa.Column("attempt_no", sa.Integer(), nullable=False, server_default="1"))
    if not _column_exists(connection, "education_exam_scores", "exam_time_period"):
        op.add_column("education_exam_scores", sa.Column("exam_time_period", sa.String(20), nullable=True))
    if not _column_exists(connection, "education_exam_scores", "makeup_type"):
        op.add_column("education_exam_scores", sa.Column("makeup_type", sa.String(32), nullable=False, server_default="NORMAL"))
    if not _column_exists(connection, "education_exam_scores", "legacy_exam_id"):
        op.add_column("education_exam_scores", sa.Column("legacy_exam_id", sa.Integer(), nullable=True))
    if not _column_exists(connection, "education_exam_scores", "legacy_student_id"):
        op.add_column("education_exam_scores", sa.Column("legacy_student_id", sa.Integer(), nullable=True))

    for index_name, columns in [
        ("ix_education_exam_scores_payment_no", ["payment_no"]),
        ("ix_education_exam_scores_attempt_no", ["attempt_no"]),
        ("ix_education_exam_scores_makeup_type", ["makeup_type"]),
        ("ix_education_exam_scores_legacy_exam_id", ["legacy_exam_id"]),
        ("ix_education_exam_scores_legacy_student_id", ["legacy_student_id"]),
    ]:
        if not _index_exists(connection, "education_exam_scores", index_name):
            op.create_index(index_name, "education_exam_scores", columns)

    if not _constraint_exists(connection, "education_exam_scores", "uq_education_exam_scores_legacy_attempt_subject"):
        op.create_unique_constraint(
            "uq_education_exam_scores_legacy_attempt_subject",
            "education_exam_scores",
            ["legacy_exam_id", "attempt_no", "subject_type"],
        )


def upgrade() -> None:
    """Add score management fields and permissions."""
    connection = op.get_bind()
    _extend_score_table(connection)
    _seed_permissions(connection)
    apply_model_comments(Base.metadata)


def downgrade() -> None:
    """Remove score management fields and soft-delete permissions."""
    connection = op.get_bind()
    connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = TRUE WHERE code = ANY(:codes)"), {"codes": [item[0] for item in PERMISSIONS]})
    if _constraint_exists(connection, "education_exam_scores", "uq_education_exam_scores_legacy_attempt_subject"):
        op.drop_constraint("uq_education_exam_scores_legacy_attempt_subject", "education_exam_scores", type_="unique")
    for index_name in [
        "ix_education_exam_scores_legacy_student_id",
        "ix_education_exam_scores_legacy_exam_id",
        "ix_education_exam_scores_makeup_type",
        "ix_education_exam_scores_attempt_no",
        "ix_education_exam_scores_payment_no",
    ]:
        if _index_exists(connection, "education_exam_scores", index_name):
            op.drop_index(index_name, table_name="education_exam_scores")
    for column_name in ["legacy_student_id", "legacy_exam_id", "makeup_type", "exam_time_period", "attempt_no", "payment_no"]:
        if _column_exists(connection, "education_exam_scores", column_name):
            op.drop_column("education_exam_scores", column_name)
