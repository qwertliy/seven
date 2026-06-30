from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.reconciliation.certificate_migrator import (
    LEGACY_WORK_DIRECTIONS,
    LEGACY_WORK_LEVELS,
    LEGACY_WORK_TYPES,
    _business_code,
    _normalize_text,
    _status_from_int,
)


@dataclass
class CertificateDimensionSqlSummary:
    """Summary counters for one certificate-dimension SQL export."""

    work_types: int = 0
    work_levels: int = 0
    work_directions: int = 0


def export_certificate_dimensions_sql(output_path: str | None = None) -> tuple[Path, CertificateDimensionSqlSummary]:
    """Export a clean certificate-dimension rebuild SQL file."""
    output = (
        Path(output_path)
        if output_path
        else Path("rb_local") / f"certificate_dimension_migration_{datetime.now():%Y%m%d_%H%M%S}.sql"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = _build_sql_lines()
    output.write_text("\n".join(rows) + "\n", encoding="utf-8")
    active_type_ids = {item["legacy_id"] for item in LEGACY_WORK_TYPES}
    return output, CertificateDimensionSqlSummary(
        work_types=len(LEGACY_WORK_TYPES),
        work_levels=len([item for item in LEGACY_WORK_LEVELS if item["work_type_legacy_id"] in active_type_ids]),
        work_directions=len([item for item in LEGACY_WORK_DIRECTIONS if item["work_type_legacy_id"] in active_type_ids]),
    )


def _sql_literal(value: object | None) -> str:
    """Render one Python value as a PostgreSQL SQL literal."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    text_value = str(value).replace("'", "''")
    return f"'{text_value}'"


def _build_sql_lines() -> list[str]:
    """Build the SQL script for a clean certificate-dimension rebuild."""
    active_type_ids = {item["legacy_id"] for item in LEGACY_WORK_TYPES}
    active_level_rows = [item for item in LEGACY_WORK_LEVELS if item["work_type_legacy_id"] in active_type_ids]
    active_direction_rows = [item for item in LEGACY_WORK_DIRECTIONS if item["work_type_legacy_id"] in active_type_ids]
    lines = [
        "-- 证书维度迁移离线 SQL",
        "-- 生成方式：PYTHONPATH=sync-service python sync-service/app/main.py sync-certificate-dimensions",
        f"-- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
        "-- 执行方式：psql -v ON_ERROR_STOP=1 -f <file>",
        "",
        "BEGIN;",
        "SET LOCAL client_min_messages = warning;",
        "",
        "TRUNCATE TABLE work_directions, work_levels, work_types CASCADE;",
        "",
    ]
    for sort, row in enumerate(LEGACY_WORK_TYPES, start=1):
        lines.append(
            "INSERT INTO work_types (id, code, name, sort, status, is_deleted, created_by, updated_by) VALUES "
            f"({_sql_literal(row['legacy_id'])}, {_sql_literal(_business_code('GZ', row['legacy_id']))}, "
            f"{_sql_literal(row['name'])}, {_sql_literal(sort)}, {_sql_literal(_status_from_int(row['status']))}, "
            "FALSE, 1, 1);"
        )
    lines.append("")
    for row in active_level_rows:
        lines.append(
            "INSERT INTO work_levels (id, work_type_id, code, name, sort, status, is_deleted, created_by, updated_by) VALUES "
            f"({_sql_literal(row['legacy_id'])}, {_sql_literal(row['work_type_legacy_id'])}, "
            f"{_sql_literal(_business_code('DJ', row['legacy_id']))}, {_sql_literal(row['name'])}, "
            f"{_sql_literal(row['sort'])}, {_sql_literal(_status_from_int(row['status']))}, FALSE, 1, 1);"
        )
    lines.append("")
    for sort, row in enumerate(active_direction_rows, start=1):
        lines.append(
            "INSERT INTO work_directions (id, work_type_id, work_level_id, code, name, short_name, sort, status, is_deleted, created_by, updated_by) VALUES "
            f"({_sql_literal(row['legacy_id'])}, {_sql_literal(row['work_type_legacy_id'])}, "
            f"{_sql_literal(row['work_level_legacy_id'])}, {_sql_literal(_business_code('FX', row['legacy_id']))}, "
            f"{_sql_literal(row['name'])}, {_sql_literal(_normalize_text(row['short_name']))}, "
            f"{_sql_literal(sort)}, {_sql_literal(_status_from_int(row['status']))}, FALSE, 1, 1);"
        )
    max_work_type_id = max((row["legacy_id"] for row in LEGACY_WORK_TYPES), default=1)
    max_work_level_id = max((row["legacy_id"] for row in active_level_rows), default=1)
    max_work_direction_id = max((row["legacy_id"] for row in active_direction_rows), default=1)
    lines.extend(
        [
            "",
            "SELECT setval(pg_get_serial_sequence('work_types', 'id'), GREATEST(%d, 1), true);" % max_work_type_id,
            "SELECT setval(pg_get_serial_sequence('work_levels', 'id'), GREATEST(%d, 1), true);" % max_work_level_id,
            "SELECT setval(pg_get_serial_sequence('work_directions', 'id'), GREATEST(%d, 1), true);" % max_work_direction_id,
            "",
            "COMMIT;",
            "",
        ]
    )
    return lines
