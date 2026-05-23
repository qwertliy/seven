"""autogenerate readable education business codes

Revision ID: 20260523_0049
Revises: 20260522_0048
Create Date: 2026-05-23
"""

import re
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "20260523_0049"
down_revision = "20260522_0048"
branch_labels = None
depends_on = None


MAX_CODE_LENGTH = 64
ID_DIGITS = 6


def _sequence(item_id: int, digits: int = ID_DIGITS) -> str:
    """Build the fixed-length numeric suffix for one business id."""
    return str(item_id % (10**digits)).zfill(digits)


def _compact_code(*parts: object, max_length: int = MAX_CODE_LENGTH) -> str:
    """Join non-empty parts without separators and keep the value within length."""
    normalized = [
        re.sub(r"[^A-Z0-9]+", "", str(part or "").upper())
        for part in parts
        if str(part or "").strip()
    ]
    code = "".join(normalized)
    if len(code) <= max_length:
        return code
    suffix = normalized[-1]
    prefix_budget = max_length - len(suffix)
    return f"{''.join(normalized[:-1])[:prefix_budget]}{suffix}"


def _work_type_code(name: str | None, item_id: int) -> str:
    """Generate fixed-length work type code."""
    return _compact_code("GZ", _sequence(item_id))


def _work_level_code(work_type_name: str | None, level_name: str | None, item_id: int) -> str:
    """Generate fixed-length work level code."""
    return _compact_code("DJ", _sequence(item_id))


def _work_direction_code(work_type_name: str | None, level_name: str | None, direction_name: str | None, item_id: int) -> str:
    """Generate fixed-length work direction code."""
    return _compact_code("FX", _sequence(item_id))


def _certificate_code(work_type_name: str | None, level_name: str | None, direction_name: str | None, item_id: int) -> str:
    """Generate fixed-length certificate code."""
    return _compact_code("ZS", _sequence(item_id))


def _course_product_code(work_type_name: str | None, product_type: str | None, sales_channel: str | None, item_id: int) -> str:
    """Generate fixed-length course product code."""
    return _compact_code("TC", _sequence(item_id))


def _legacy_student_order_code(legacy_student_id: int) -> str:
    """Generate fixed-length legacy student order code."""
    return _compact_code("DD", _sequence(legacy_student_id))


def _ensure_unique(code: str, used: set[str]) -> str:
    """Avoid collisions within the current migration run."""
    candidate = code
    suffix = 1
    while candidate in used:
        suffix += 1
        candidate = _compact_code(code, suffix)
    used.add(candidate)
    return candidate


def _ensure_unique_legacy_order_no(source_id: int, used: set[str]) -> str:
    """Return an available 8-character legacy order number."""
    sequence = int(source_id) % 1000000
    while True:
        candidate = _legacy_student_order_code(sequence)
        if candidate not in used:
            used.add(candidate)
            return candidate
        sequence = (sequence + 1) % 1000000


def _set_temporary_codes(connection) -> None:
    """Clear old unique values before rebuilding related codes."""
    targets = [
        ("work_types", "code"),
        ("work_levels", "code"),
        ("work_directions", "code"),
        ("certificates", "certificate_code"),
        ("course_products", "product_code"),
    ]
    for table_name, column_name in targets:
        connection.execute(
            sa.text(f"UPDATE {table_name} SET {column_name} = :prefix || id::text || :nonce"),
            {"prefix": "MIGTMP", "nonce": uuid4().hex[:8].upper()},
        )


def upgrade() -> None:
    """Regenerate work dimension, certificate, and course product codes."""
    connection = op.get_bind()
    _set_temporary_codes(connection)

    work_type_names: dict[int, str | None] = {}
    used = set()
    rows = connection.execute(sa.text("SELECT id, name FROM work_types ORDER BY id")).mappings().all()
    for row in rows:
        code = _ensure_unique(_work_type_code(row["name"], row["id"]), used)
        work_type_names[row["id"]] = row["name"]
        connection.execute(
            sa.text("UPDATE work_types SET code = :code WHERE id = :id"),
            {"code": code, "id": row["id"]},
        )

    work_level_names: dict[int, str | None] = {}
    used = set()
    rows = connection.execute(
        sa.text(
            """
            SELECT wl.id, wl.name, wl.work_type_id
            FROM work_levels wl
            ORDER BY wl.id
            """
        )
    ).mappings().all()
    for row in rows:
        code = _ensure_unique(
            _work_level_code(work_type_names.get(row["work_type_id"]), row["name"], row["id"]),
            used,
        )
        work_level_names[row["id"]] = row["name"]
        connection.execute(
            sa.text("UPDATE work_levels SET code = :code WHERE id = :id"),
            {"code": code, "id": row["id"]},
        )

    work_direction_names: dict[int, str | None] = {}
    used = set()
    rows = connection.execute(
        sa.text(
            """
            SELECT wd.id, wd.name, wd.work_type_id, wd.work_level_id
            FROM work_directions wd
            ORDER BY wd.id
            """
        )
    ).mappings().all()
    for row in rows:
        code = _ensure_unique(
            _work_direction_code(
                work_type_names.get(row["work_type_id"]),
                work_level_names.get(row["work_level_id"]),
                row["name"],
                row["id"],
            ),
            used,
        )
        work_direction_names[row["id"]] = row["name"]
        connection.execute(
            sa.text("UPDATE work_directions SET code = :code WHERE id = :id"),
            {"code": code, "id": row["id"]},
        )

    certificate_work_type_names: dict[int, str | None] = {}
    used = set()
    rows = connection.execute(
        sa.text(
            """
            SELECT id, certificate_name, work_type_id, work_level_id, work_direction_id
            FROM certificates
            ORDER BY id
            """
        )
    ).mappings().all()
    for row in rows:
        work_type_name = work_type_names.get(row["work_type_id"])
        code = _ensure_unique(
            _certificate_code(
                work_type_name,
                work_level_names.get(row["work_level_id"]),
                work_direction_names.get(row["work_direction_id"]),
                row["id"],
            ),
            used,
        )
        certificate_work_type_names[row["id"]] = work_type_name
        connection.execute(
            sa.text("UPDATE certificates SET certificate_code = :code WHERE id = :id"),
            {"code": code, "id": row["id"]},
        )

    used = set()
    rows = connection.execute(
        sa.text(
            """
            SELECT id, product_name, certificate_id, product_type, sales_channel
            FROM course_products
            ORDER BY id
            """
        )
    ).mappings().all()
    for row in rows:
        code = _ensure_unique(
            _course_product_code(
                certificate_work_type_names.get(row["certificate_id"]),
                row["product_type"],
                row["sales_channel"],
                row["id"],
            ),
            used,
        )
        connection.execute(
            sa.text("UPDATE course_products SET product_code = :code WHERE id = :id"),
            {"code": code, "id": row["id"]},
        )

    used_order_nos = {
        row[0]
        for row in connection.execute(
            sa.text(
                """
                SELECT order_no
                FROM c_orders
                WHERE NOT (
                    source_type = 'legacy_student'
                    OR order_no LIKE 'LEGACY_STUDENT%'
                )
                """
            )
        ).all()
    }
    rows = connection.execute(
        sa.text(
            """
            SELECT id, order_no, legacy_student_id, source_id
            FROM c_orders
            WHERE source_type = 'legacy_student'
               OR order_no LIKE 'LEGACY_STUDENT%'
            ORDER BY id
            """
        )
    ).mappings().all()
    for row in rows:
        source_id = row["legacy_student_id"] or row["source_id"] or row["id"]
        order_no = _ensure_unique_legacy_order_no(int(source_id), used_order_nos)
        connection.execute(
            sa.text("UPDATE c_orders SET order_no = :order_no WHERE id = :id"),
            {"order_no": order_no, "id": row["id"]},
        )
    connection.execute(
        sa.text(
            """
            UPDATE c_order_refund_applications refund
            SET order_no = orders.order_no
            FROM c_orders orders
            WHERE refund.order_id = orders.id
              AND refund.order_no <> orders.order_no
            """
        )
    )


def downgrade() -> None:
    """Keep regenerated codes; old manually entered values are not recoverable."""
