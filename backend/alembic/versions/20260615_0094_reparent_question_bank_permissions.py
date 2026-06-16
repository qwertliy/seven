"""reparent question bank permissions under product menu

Revision ID: 20260615_0094
Revises: 20260615_0093
Create Date: 2026-06-15 19:10:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260615_0094"
down_revision = "20260615_0093"
branch_labels = None
depends_on = None


QUESTION_BANK_CODES = [
    "education:question-bank:menu",
    "education:question-bank:create",
    "education:question-bank:update",
    "education:question-bank:delete",
    "education:question-bank:subject:create",
    "education:question-bank:subject:update",
    "education:question-bank:subject:delete",
    "education:question-bank:chapter:create",
    "education:question-bank:chapter:update",
    "education:question-bank:chapter:delete",
    "education:question-bank:question:create",
    "education:question-bank:question:update",
    "education:question-bank:question:delete",
    "education:question-bank:question:import",
    "education:question-bank:question:export",
    "education:question-bank:exam-rule:menu",
    "education:question-bank:exam-rule:create",
    "education:question-bank:exam-rule:update",
    "education:question-bank:exam-rule:delete",
]

PARENT_CODE_BY_PERMISSION_CODE = {
    "education:question-bank:menu": "product:menu",
    "education:question-bank:create": "education:question-bank:menu",
    "education:question-bank:update": "education:question-bank:menu",
    "education:question-bank:delete": "education:question-bank:menu",
    "education:question-bank:subject:create": "education:question-bank:menu",
    "education:question-bank:subject:update": "education:question-bank:menu",
    "education:question-bank:subject:delete": "education:question-bank:menu",
    "education:question-bank:chapter:create": "education:question-bank:menu",
    "education:question-bank:chapter:update": "education:question-bank:menu",
    "education:question-bank:chapter:delete": "education:question-bank:menu",
    "education:question-bank:question:create": "education:question-bank:menu",
    "education:question-bank:question:update": "education:question-bank:menu",
    "education:question-bank:question:delete": "education:question-bank:menu",
    "education:question-bank:question:import": "education:question-bank:menu",
    "education:question-bank:question:export": "education:question-bank:menu",
    "education:question-bank:exam-rule:menu": "education:question-bank:menu",
    "education:question-bank:exam-rule:create": "education:question-bank:exam-rule:menu",
    "education:question-bank:exam-rule:update": "education:question-bank:exam-rule:menu",
    "education:question-bank:exam-rule:delete": "education:question-bank:exam-rule:menu",
}


def _permission_ids_by_code(connection, codes: list[str]) -> dict[str, int]:
    rows = connection.execute(
        sa.text(
            """
            SELECT code, id
            FROM unified_permissions
            WHERE is_deleted = false AND code IN :codes
            """
        ).bindparams(sa.bindparam("codes", expanding=True)),
        {"codes": codes},
    ).mappings().all()
    return {row["code"]: row["id"] for row in rows}


def upgrade() -> None:
    """Move question bank permissions to the course management tree."""
    connection = op.get_bind()
    ids_by_code = _permission_ids_by_code(connection, QUESTION_BANK_CODES + ["product:menu"])
    product_menu_id = ids_by_code.get("product:menu")
    if product_menu_id is None:
        return

    for code in QUESTION_BANK_CODES:
        if code not in ids_by_code:
            continue
        parent_code = PARENT_CODE_BY_PERMISSION_CODE.get(code)
        parent_id = ids_by_code.get(parent_code) if parent_code else None
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    updated_by = 1
                WHERE code = :code AND is_deleted = false
                """
            ),
            {"parent_id": parent_id, "code": code},
        )


def downgrade() -> None:
    """Restore question bank permissions under education management."""
    connection = op.get_bind()
    ids_by_code = _permission_ids_by_code(
        connection,
        QUESTION_BANK_CODES + ["education:menu"],
    )
    education_menu_id = ids_by_code.get("education:menu")
    if education_menu_id is None:
        return

    for code in QUESTION_BANK_CODES:
        if code not in ids_by_code:
            continue
        parent_code = PARENT_CODE_BY_PERMISSION_CODE.get(code)
        if parent_code == "product:menu":
            parent_id = education_menu_id
        elif parent_code is not None:
            parent_id = ids_by_code.get(parent_code)
        else:
            parent_id = None
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    updated_by = 1
                WHERE code = :code AND is_deleted = false
                """
            ),
            {"parent_id": parent_id, "code": code},
        )
