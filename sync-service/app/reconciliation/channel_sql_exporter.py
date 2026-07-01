from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine

from app.config import get_settings
from app.reconciliation.channel_migrator import _fetchall
from app.reconciliation.channel_sql_templates import channel_sql_footer, channel_sql_header
from app.reconciliation.student_migrator import _student_source_url


CHANNEL_STAGE_COLUMNS = [
    "id",
    "name",
    "status",
    "company_type",
    "source_class_id",
    "user_id",
    "plan",
    "created_at",
    "updated_at",
]
PRICE_STAGE_COLUMNS = [
    "id",
    "name",
    "status",
    "class_class_id",
    "source_class_id",
    "cooperation_money",
    "money",
    "ditch_class_id",
    "created_at",
    "updated_at",
]
STUDENT_CHANNEL_STAGE_COLUMNS = ["id", "source_class_id", "ditch_class_id"]
USER_STAGE_COLUMNS = ["id", "name"]
STAGE_COLUMNS = {
    "tmp_legacy_channel_source": CHANNEL_STAGE_COLUMNS,
    "tmp_legacy_channel_price_source": PRICE_STAGE_COLUMNS,
    "tmp_legacy_channel_student_source": STUDENT_CHANNEL_STAGE_COLUMNS,
    "tmp_legacy_channel_user_source": USER_STAGE_COLUMNS,
}


@dataclass
class ChannelSqlSummary:
    """Summary counters for one legacy channel SQL export."""

    source_channels: int = 0
    source_prices: int = 0
    source_student_channel_rows: int = 0
    source_users: int = 0


class ChannelSqlWriter:
    """Write one PostgreSQL SQL file with legacy channel staging data."""

    def __init__(self, output_path: Path, force: bool) -> None:
        self.output_path = output_path
        self.force = force
        self._handle = output_path.open("w", encoding="utf-8", newline="\n")
        self._current_table: str | None = None

    def close(self) -> None:
        """Close the SQL output handle."""
        if self._current_table is not None:
            self.end_copy()
        self._handle.close()

    def write_header(self) -> None:
        """Write SQL prelude, schema guards and staging-table definitions."""
        self._handle.write(channel_sql_header(self.output_path, datetime.now()))

    def write_footer(self) -> None:
        """Write SQL transformation, upsert and verification statements."""
        if self._current_table is not None:
            self.end_copy()
        self._handle.write(channel_sql_footer(self.force))

    def start_copy(self, table: str) -> None:
        """Start one COPY data section."""
        if self._current_table is not None:
            self.end_copy()
        columns = ", ".join(STAGE_COLUMNS[table])
        self._current_table = table
        self._handle.write(f"COPY {table} ({columns}) FROM stdin;\n")

    def end_copy(self) -> None:
        """End the active COPY data section."""
        self._handle.write("\\.\n\n")
        self._current_table = None

    def write_rows(self, table: str, rows: list[dict[str, Any]]) -> None:
        """Write many staging rows in one COPY block."""
        if not rows:
            return
        if self._current_table != table:
            self.start_copy(table)
        for row in rows:
            self._handle.write("\t".join(_copy_value(row.get(column)) for column in STAGE_COLUMNS[table]))
            self._handle.write("\n")


def export_channel_migration_sql(output_path: str | None = None, force: bool = False) -> tuple[Path, ChannelSqlSummary]:
    """Export legacy channel and student order channel migration SQL."""
    output = (
        Path(output_path)
        if output_path
        else Path("rb_local") / f"legacy_channel_migration_{datetime.now():%Y%m%d_%H%M%S}.sql"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    with source_engine.connect() as source:
        channels = _fetchall(
            source,
            """
            SELECT id, name, status, company_type, source_class_id, user_id, plan, created_at, updated_at
            FROM ditch_class
            WHERE deleted_at IS NULL
            ORDER BY id
            """,
        )
        prices = _fetchall(
            source,
            """
            SELECT id, name, status, class_class_id, source_class_id, cooperation_money, money, ditch_class_id, created_at, updated_at
            FROM source_details_class
            WHERE deleted_at IS NULL
            ORDER BY id
            """,
        )
        student_channels = _fetchall(
            source,
            """
            SELECT id, source_class_id, ditch_class_id
            FROM students
            WHERE deleted_at IS NULL
            ORDER BY id
            """,
        )
        users = _fetchall(
            source,
            """
            SELECT id, name
            FROM users
            WHERE name IS NOT NULL AND name <> '' AND deleted_at IS NULL
            ORDER BY id
            """,
        )

    writer = ChannelSqlWriter(output, force=force)
    try:
        writer.write_header()
        writer.write_rows("tmp_legacy_channel_source", channels)
        writer.write_rows("tmp_legacy_channel_price_source", prices)
        writer.write_rows("tmp_legacy_channel_student_source", student_channels)
        writer.write_rows("tmp_legacy_channel_user_source", users)
        writer.write_footer()
    finally:
        writer.close()
    return output, ChannelSqlSummary(
        source_channels=len(channels),
        source_prices=len(prices),
        source_student_channel_rows=len(student_channels),
        source_users=len(users),
    )


def _copy_value(value: Any) -> str:
    """Escape one value for PostgreSQL COPY text format."""
    if value is None:
        return r"\N"
    if isinstance(value, bool):
        return "t" if value else "f"
    if isinstance(value, datetime):
        value = value.isoformat(sep=" ")
    if isinstance(value, Decimal):
        value = str(value)
    text_value = str(value)
    return text_value.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")
