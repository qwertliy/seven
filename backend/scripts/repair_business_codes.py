"""Repair education business codes with the current readable generation rule."""

from sqlalchemy import text

from app.db.session import engine
from app.services.code_generation import (
    certificate_code,
    course_product_code,
    legacy_student_order_code,
    work_direction_code,
    work_level_code,
    work_type_code,
)


def _ensure_unique(code: str, used: set[str]) -> str:
    """Avoid collisions during a single repair run."""
    candidate = code
    suffix = 1
    while candidate in used:
        suffix += 1
        candidate = f"{code}{suffix}"
    used.add(candidate)
    return candidate[:64]


def _ensure_unique_legacy_order_no(source_id: int, used: set[str]) -> str:
    """Return an available 8-character legacy order number."""
    sequence = int(source_id) % 1000000
    while True:
        candidate = legacy_student_order_code(sequence)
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
            text(f"UPDATE {table_name} SET {column_name} = :prefix || id::text"),
            {"prefix": f"MIGTMP{table_name.upper().replace('_', '')}"},
        )


def repair_business_codes() -> dict[str, int]:
    """Regenerate work dimension, certificate, and course product codes."""
    counts = {
        "workTypes": 0,
        "workLevels": 0,
        "workDirections": 0,
        "certificates": 0,
        "courseProducts": 0,
        "legacyStudentOrders": 0,
    }
    with engine.begin() as connection:
        _set_temporary_codes(connection)

        work_type_names: dict[int, str | None] = {}
        used = set()
        rows = connection.execute(text("SELECT id, name FROM work_types ORDER BY id")).mappings().all()
        for row in rows:
            code = _ensure_unique(work_type_code(row["name"], row["id"]), used)
            work_type_names[row["id"]] = row["name"]
            connection.execute(text("UPDATE work_types SET code = :code WHERE id = :id"), {"code": code, "id": row["id"]})
            counts["workTypes"] += 1

        work_level_names: dict[int, str | None] = {}
        used = set()
        rows = connection.execute(text("SELECT id, name, work_type_id FROM work_levels ORDER BY id")).mappings().all()
        for row in rows:
            code = _ensure_unique(work_level_code(work_type_names.get(row["work_type_id"]), row["name"], row["id"]), used)
            work_level_names[row["id"]] = row["name"]
            connection.execute(text("UPDATE work_levels SET code = :code WHERE id = :id"), {"code": code, "id": row["id"]})
            counts["workLevels"] += 1

        work_direction_names: dict[int, str | None] = {}
        used = set()
        rows = connection.execute(text("SELECT id, name, work_type_id, work_level_id FROM work_directions ORDER BY id")).mappings().all()
        for row in rows:
            code = _ensure_unique(
                work_direction_code(
                    work_type_names.get(row["work_type_id"]),
                    work_level_names.get(row["work_level_id"]),
                    row["name"],
                    row["id"],
                ),
                used,
            )
            work_direction_names[row["id"]] = row["name"]
            connection.execute(text("UPDATE work_directions SET code = :code WHERE id = :id"), {"code": code, "id": row["id"]})
            counts["workDirections"] += 1

        certificate_work_type_names: dict[int, str | None] = {}
        used = set()
        rows = connection.execute(
            text(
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
                certificate_code(
                    work_type_name,
                    work_level_names.get(row["work_level_id"]),
                    work_direction_names.get(row["work_direction_id"]),
                    row["id"],
                ),
                used,
            )
            certificate_work_type_names[row["id"]] = work_type_name
            connection.execute(text("UPDATE certificates SET certificate_code = :code WHERE id = :id"), {"code": code, "id": row["id"]})
            counts["certificates"] += 1

        used = set()
        rows = connection.execute(
            text(
                """
                SELECT id, product_name, certificate_id, product_type, sales_channel
                FROM course_products
                ORDER BY id
                """
            )
        ).mappings().all()
        for row in rows:
            code = _ensure_unique(
                course_product_code(
                    certificate_work_type_names.get(row["certificate_id"]),
                    row["product_type"],
                    row["sales_channel"],
                    row["id"],
                ),
                used,
            )
            connection.execute(text("UPDATE course_products SET product_code = :code WHERE id = :id"), {"code": code, "id": row["id"]})
            counts["courseProducts"] += 1

        used_order_nos = {
            row[0]
            for row in connection.execute(
                text(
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
            text(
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
            connection.execute(text("UPDATE c_orders SET order_no = :order_no WHERE id = :id"), {"order_no": order_no, "id": row["id"]})
            counts["legacyStudentOrders"] += 1
        connection.execute(
            text(
                """
                UPDATE c_order_refund_applications refund
                SET order_no = orders.order_no
                FROM c_orders orders
                WHERE refund.order_id = orders.id
                  AND refund.order_no <> orders.order_no
                """
            )
        )
    return counts


if __name__ == "__main__":
    print(repair_business_codes())
