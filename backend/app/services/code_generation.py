import re
from uuid import uuid4

from sqlalchemy.orm import Session


MAX_CODE_LENGTH = 64
ID_DIGITS = 6


def sequence_segment(item_id: int, digits: int = ID_DIGITS) -> str:
    """Build the fixed-length numeric suffix for one business id."""
    return str(item_id % (10**digits)).zfill(digits)


def compact_code(*parts: object, max_length: int = MAX_CODE_LENGTH) -> str:
    """Join non-empty code parts without separators and keep within the column limit."""
    normalized_parts = [
        re.sub(r"[^A-Z0-9]+", "", str(part or "").upper())
        for part in parts
        if str(part or "").strip()
    ]
    code = "".join(normalized_parts)
    if len(code) <= max_length:
        return code
    suffix = normalized_parts[-1]
    prefix_budget = max_length - len(suffix)
    return f"{''.join(normalized_parts[:-1])[:prefix_budget]}{suffix}"


def work_type_code(name: str | None, item_id: int) -> str:
    """Generate fixed-length work type code: GZ + 6-digit id."""
    return compact_code("GZ", sequence_segment(item_id))


def work_level_code(work_type_name: str | None, level_name: str | None, item_id: int) -> str:
    """Generate fixed-length work level code: DJ + 6-digit id."""
    return compact_code("DJ", sequence_segment(item_id))


def work_direction_code(
    work_type_name: str | None,
    level_name: str | None,
    direction_name: str | None,
    item_id: int,
) -> str:
    """Generate fixed-length work direction code: FX + 6-digit id."""
    return compact_code("FX", sequence_segment(item_id))


def certificate_code(
    work_type_name: str | None,
    level_name: str | None,
    direction_name: str | None,
    item_id: int,
) -> str:
    """Generate fixed-length certificate code: ZS + 6-digit id."""
    return compact_code("ZS", sequence_segment(item_id))


def course_product_code(
    work_type_name: str | None,
    product_type: str | None,
    sales_channel: str | None,
    item_id: int,
) -> str:
    """Generate fixed-length product package code: TC + 6-digit id."""
    return compact_code("TC", sequence_segment(item_id))


def course_sku_code(item_id: int) -> str:
    """Generate fixed-length product SKU code: SKU + 6-digit id."""
    return compact_code("SKU", sequence_segment(item_id))


def course_product_fee_component_code(item_id: int) -> str:
    """Generate fixed-length product fee component code: FJ + 6-digit id."""
    return compact_code("FJ", sequence_segment(item_id))


def education_course_code(item_id: int) -> str:
    """Generate fixed-length education course code: KC + 6-digit id."""
    return compact_code("KC", sequence_segment(item_id))


def education_course_category_code(item_id: int) -> str:
    """Generate fixed-length education course category code: FL + 6-digit id."""
    return compact_code("FL", sequence_segment(item_id))


def course_order_fee_item_code(item_id: int) -> str:
    """Generate fixed-length order fee item code: OF + 6-digit id."""
    return compact_code("OF", sequence_segment(item_id))


def legacy_student_order_code(legacy_student_id: int) -> str:
    """Generate fixed-length legacy student order code: DD + 6-digit legacy id."""
    return compact_code("DD", sequence_segment(legacy_student_id))


def ensure_unique_code(
    db: Session,
    model: type,
    field_name: str,
    candidate: str,
    current_id: int,
) -> str:
    """Return a unique code by appending a numeric suffix only when needed."""
    field = getattr(model, field_name)
    suffix = 1
    value = candidate
    while (
        db.query(model.id)
        .filter(field == value, model.id != current_id)
        .first()
        is not None
    ):
        suffix += 1
        value = compact_code(candidate, suffix)
    return value


def pending_code(prefix: str = "PENDING") -> str:
    """Return a unique temporary code used before a database id is available."""
    return compact_code(prefix, uuid4().hex[:12].upper())
