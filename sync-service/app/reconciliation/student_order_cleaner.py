from __future__ import annotations

from dataclasses import dataclass, field
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings


LEGACY_ORDER_WHERE = """
(
    co.source_type = 'legacy_student'
    OR co.legacy_student_id IS NOT NULL
    OR co.legacy_student_num IS NOT NULL
)
"""

LEGACY_STUDENT_WHERE = """
(
    s.source_type = 'legacy_student'
    OR s.legacy_primary_student_id IS NOT NULL
    OR s.legacy_student_ids IS NOT NULL
)
"""


@dataclass
class StudentOrderClearOptions:
    """Options for clearing migrated legacy student/order data."""

    confirm: bool = False
    include_practice: bool = False
    include_course_study: bool = False
    min_legacy_student_id: int | None = None
    reset_sequence: bool = False


@dataclass
class StudentOrderClearResult:
    """Summary of one migrated student/order cleanup run."""

    dry_run: bool
    include_practice: bool
    include_course_study: bool
    min_legacy_student_id: int | None = None
    reset_sequence: bool = False
    counts: dict[str, int] = field(default_factory=dict)
    updated: dict[str, int] = field(default_factory=dict)
    deleted: dict[str, int] = field(default_factory=dict)
    skipped_tables: list[str] = field(default_factory=list)
    protected_counts: dict[str, int] = field(default_factory=dict)
    blocked_reason: str | None = None
    remaining: dict[str, int] = field(default_factory=dict)


def clear_student_order_data(options: StudentOrderClearOptions) -> StudentOrderClearResult:
    """Clear migrated legacy student/order data from the target PostgreSQL database."""
    settings = get_settings()
    target_engine = create_engine(settings.target_postgres_url, future=True)
    result = StudentOrderClearResult(
        dry_run=not options.confirm,
        include_practice=options.include_practice,
        include_course_study=options.include_course_study,
        min_legacy_student_id=options.min_legacy_student_id,
        reset_sequence=options.reset_sequence,
    )
    with target_engine.begin() as connection:
        _create_scope_tables(connection, options.min_legacy_student_id)
        result.protected_counts = _protected_counts(connection, options)
        for spec in _cleanup_specs(options):
            if not _table_exists(connection, spec.table):
                result.skipped_tables.append(spec.table)
                continue
            missing_columns = [column for column in spec.required_columns if not _column_exists(connection, spec.table, column)]
            if missing_columns:
                result.skipped_tables.append(f"{spec.table} (missing columns: {', '.join(missing_columns)})")
                continue
            result.counts[spec.table] = _count(connection, spec.count_sql)
        if options.confirm and result.protected_counts:
            detail = ", ".join(f"{table_name}={row_count}" for table_name, row_count in result.protected_counts.items())
            result.blocked_reason = (
                "Refusing to delete students while optional learning/practice records are still linked. "
                f"Protected rows: {detail}. "
                "Rerun with --include-course-study and/or --include-practice when those records should be cleared."
            )
            result.remaining = _remaining_counts(connection)
            return result
        if options.confirm:
            _run_pre_delete_updates(connection, result)
            for spec in _cleanup_specs(options):
                if spec.table not in result.counts:
                    continue
                result.deleted[spec.table] = _delete(connection, spec.delete_sql)
        if options.confirm and options.reset_sequence:
            _reset_sequences(connection, result)
        result.remaining = _remaining_counts(connection)
    return result


@dataclass(frozen=True)
class _CleanupSpec:
    table: str
    count_sql: str
    delete_sql: str
    required_columns: tuple[str, ...]


def _table_exists(connection: Connection, table_name: str) -> bool:
    """Return whether a public table exists in the target database."""
    return bool(
        connection.execute(
            text(
                """
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = :table_name
                """
            ),
            {"table_name": table_name},
        ).scalar_one_or_none()
    )


def _column_exists(connection: Connection, table_name: str, column_name: str) -> bool:
    """Return whether a public table column exists in the target database."""
    return bool(
        connection.execute(
            text(
                """
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = :table_name
                  AND column_name = :column_name
                """
            ),
            {"table_name": table_name, "column_name": column_name},
        ).scalar_one_or_none()
    )


def _count(connection: Connection, query: str) -> int:
    """Return one integer count for a cleanup query."""
    return int(connection.execute(text(query)).scalar_one() or 0)


def _delete(connection: Connection, query: str) -> int:
    """Execute one cleanup statement and return affected rows."""
    return int(connection.execute(text(query)).rowcount or 0)


def _create_scope_tables(connection: Connection, min_legacy_student_id: int | None) -> None:
    """Create temporary order, student and customer scope tables for cleanup."""
    min_student_filter = (
        f"AND s.legacy_primary_student_id >= {int(min_legacy_student_id)}"
        if min_legacy_student_id is not None
        else ""
    )
    connection.execute(
        text(
            f"""
            CREATE TEMP TABLE tmp_legacy_student_order_clear_base_students AS
            SELECT DISTINCT s.id AS student_id
            FROM students s
            WHERE {LEGACY_STUDENT_WHERE}
            {min_student_filter}
            """
        )
    )
    connection.execute(text("CREATE INDEX ON tmp_legacy_student_order_clear_base_students (student_id)"))

    base_customer_filter = "TRUE" if min_legacy_student_id is None else "FALSE"
    connection.execute(
        text(
            f"""
            CREATE TEMP TABLE tmp_legacy_student_order_clear_base_customers AS
            SELECT DISTINCT c.id AS customer_id
            FROM customers c
            WHERE c.source_code = 'legacy_student'
              AND c.is_deleted = FALSE
              AND {base_customer_filter}
            """
        )
    )
    connection.execute(text("CREATE INDEX ON tmp_legacy_student_order_clear_base_customers (customer_id)"))

    min_filter = (
        f"AND COALESCE(co.legacy_student_id, s.legacy_primary_student_id) >= {int(min_legacy_student_id)}"
        if min_legacy_student_id is not None
        else ""
    )
    connection.execute(
        text(
            f"""
            CREATE TEMP TABLE tmp_legacy_student_order_clear_orders AS
            SELECT DISTINCT
                co.id AS order_id,
                co.student_id,
                co.customer_id,
                co.legacy_student_id
            FROM c_orders co
            LEFT JOIN students s ON s.id = co.student_id
            WHERE (
                {LEGACY_ORDER_WHERE}
                {min_filter}
            )
               OR co.student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_base_students)
               OR co.customer_id IN (SELECT customer_id FROM tmp_legacy_student_order_clear_base_customers)
            """
        )
    )
    connection.execute(text("CREATE INDEX ON tmp_legacy_student_order_clear_orders (order_id)"))
    connection.execute(text("CREATE INDEX ON tmp_legacy_student_order_clear_orders (student_id)"))
    connection.execute(text("CREATE INDEX ON tmp_legacy_student_order_clear_orders (customer_id)"))

    connection.execute(
        text(
            f"""
            CREATE TEMP TABLE tmp_legacy_student_order_clear_students AS
            SELECT DISTINCT student_id
            FROM tmp_legacy_student_order_clear_base_students
            UNION
            SELECT DISTINCT student_id
            FROM tmp_legacy_student_order_clear_orders
            WHERE student_id IS NOT NULL
            """
        )
    )
    connection.execute(text("CREATE INDEX ON tmp_legacy_student_order_clear_students (student_id)"))

    connection.execute(
        text(
            """
            CREATE TEMP TABLE tmp_legacy_student_order_clear_fund_ledgers AS
            SELECT DISTINCT id AS fund_ledger_id
            FROM finance_fund_ledgers
            WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
               OR student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
            """
        )
    )
    connection.execute(text("CREATE INDEX ON tmp_legacy_student_order_clear_fund_ledgers (fund_ledger_id)"))

    connection.execute(
        text(
            """
            CREATE TEMP TABLE tmp_legacy_student_order_clear_customers AS
            SELECT DISTINCT customer_id
            FROM tmp_legacy_student_order_clear_base_customers
            UNION
            SELECT DISTINCT c.id AS customer_id
            FROM customers c
            WHERE c.source_code = 'legacy_student'
              AND c.is_deleted = FALSE
              AND EXISTS (
                  SELECT 1
                  FROM tmp_legacy_student_order_clear_orders o
                  WHERE o.customer_id = c.id
              )
            """
        )
    )
    connection.execute(text("CREATE INDEX ON tmp_legacy_student_order_clear_customers (customer_id)"))


def _cleanup_specs(options: StudentOrderClearOptions) -> list[_CleanupSpec]:
    """Return cleanup statements in dependency order."""
    specs = [
        _order_spec("c_contract_access_logs", "contract_id", "c_contracts", "id", "order_id"),
        _order_spec("c_contract_files", "contract_id", "c_contracts", "id", "order_id"),
        _order_spec("c_contract_signatures", "contract_id", "c_contracts", "id", "order_id"),
        _invoice_external_spec(),
        _invoice_child_by_application_spec("finance_invoice_adjustment_records", "application_id", "finance_invoice_applications", "id"),
        _invoice_child_by_application_spec("finance_invoice_application_items", "application_id", "finance_invoice_applications", "id", include_order_id=True),
        _order_direct_spec("finance_invoice_applications", "order_id"),
        _invoice_child_by_application_spec(
            "finance_invoice_approval_request_items",
            "request_id",
            "finance_invoice_approval_requests",
            "id",
            include_order_id=True,
        ),
        _order_direct_spec("finance_invoice_approval_requests", "order_id"),
        _fund_ledger_allocation_spec(),
        _order_direct_spec("finance_appraisal_fee_application_items", "order_id"),
        _order_direct_spec("finance_appraisal_fee_advance_payments", "source_order_id"),
        _order_direct_spec("finance_appraisal_fee_applications", "order_id"),
        _order_direct_spec("finance_rebate_application_items", "order_id"),
        _order_direct_spec("finance_rebate_applications", "order_id"),
        _order_direct_spec("c_order_product_change_applications", "order_id"),
        _order_direct_spec("finance_supplier_expenses", "order_id"),
        _order_direct_spec("finance_supplier_expense_application_items", "order_id"),
        _order_direct_spec("finance_receivable_items", "order_id"),
        _order_direct_spec("finance_receivables", "order_id"),
        _order_direct_spec("finance_refund_application_items", "order_id"),
        _order_direct_spec("student_material_submissions", "order_id"),
        _order_direct_spec("education_sync_tasks", "order_id"),
        _order_direct_spec("education_class_assignment_records", "order_id"),
        _order_direct_spec("education_class_students", "order_id"),
        _order_direct_spec("education_schedule_student_signs", "order_id"),
        _order_direct_spec("education_exam_scores", "order_id"),
        _order_direct_spec("education_exam_arrangements", "order_id"),
        _student_direct_spec("education_schedule_students", "student_id"),
        _payment_refund_spec(),
        _payment_notification_spec(),
        _order_direct_spec("c_order_refund_applications", "order_id"),
        _order_direct_spec("c_payment_orders", "order_id"),
        _order_direct_spec("c_payment_records", "order_id"),
        _order_direct_spec("finance_refund_applications", "order_id"),
        _fund_ledger_spec(),
        _order_direct_spec("c_order_performance_attributions", "order_id"),
        _order_direct_spec("c_order_fee_items", "order_id"),
        _order_direct_spec("c_contracts", "order_id"),
        _order_direct_spec("c_order_student_replacement_applications", "source_order_id"),
        _order_direct_spec("hanlian_academy_student_sync_records", "order_id"),
    ]
    if options.include_course_study:
        specs.append(_student_direct_spec("education_course_study_records", "student_id"))
    if options.include_practice:
        specs.extend(
            [
                _student_direct_spec("legacy_practice_migration_errors", "student_id"),
                _student_direct_spec("student_wrong_questions", "student_id"),
                _student_direct_spec("practice_answers", "student_id"),
                _student_direct_spec("practice_progress_stats", "student_id"),
                _student_direct_spec("practice_sessions", "student_id"),
                _student_direct_spec("legacy_practice_student_map", "student_id"),
            ]
        )
    specs.extend(
        [
            _order_direct_spec("c_orders", "id"),
            _student_change_application_spec(),
            _student_direct_spec("students", "id"),
            _customer_spec(),
        ]
    )
    return specs


def _run_pre_delete_updates(connection: Connection, result: StudentOrderClearResult) -> None:
    """Clear nullable circular references before deleting scoped rows."""
    if result.updated:
        return
    updates: list[tuple[str, str, tuple[str, ...]]] = [
        (
            "c_orders",
            """
            UPDATE c_orders
            SET fund_ledger_id = NULL,
                fund_ledger_approval_instance_id = NULL,
                free_service_approval_instance_id = NULL,
                service_first_approval_instance_id = NULL
            WHERE id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
               OR fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
            """,
            (
                "fund_ledger_id",
                "fund_ledger_approval_instance_id",
                "free_service_approval_instance_id",
                "service_first_approval_instance_id",
            ),
        ),
        (
            "finance_refund_applications",
            """
            UPDATE finance_refund_applications
            SET payment_order_id = NULL,
                fund_ledger_id = NULL,
                supplier_refund_receivable_id = NULL
            WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
               OR fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
               OR supplier_refund_receivable_id IN (
                   SELECT id
                   FROM finance_receivables
                   WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
                      OR student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
               )
            """,
            ("payment_order_id", "fund_ledger_id", "supplier_refund_receivable_id"),
        ),
        (
            "finance_refund_applications",
            """
            UPDATE finance_refund_applications
            SET supplier_expense_id = NULL
            WHERE supplier_expense_id IN (
                SELECT id
                FROM finance_supplier_expenses
                WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
                   OR student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
            )
            """,
            ("supplier_expense_id",),
        ),
        (
            "finance_supplier_expenses",
            """
            UPDATE finance_supplier_expenses
            SET application_id = NULL,
                application_item_id = NULL
            WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
               OR student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
            """,
            ("application_id", "application_item_id"),
        ),
        (
            "finance_supplier_expense_application_items",
            """
            UPDATE finance_supplier_expense_application_items
            SET expense_id = NULL
            WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
               OR student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
               OR expense_id IN (
                   SELECT id
                   FROM finance_supplier_expenses
                   WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
                      OR student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
               )
            """,
            ("expense_id",),
        ),
        *[
            (
                table_name,
                f"""
                UPDATE {table_name}
                SET customer_id = NULL
                WHERE customer_id IN (SELECT customer_id FROM tmp_legacy_student_order_clear_customers)
                """,
                ("customer_id",),
            )
            for table_name in [
                "c_order_performance_attributions",
                "c_order_product_change_applications",
                "c_order_refund_applications",
                "c_payment_records",
                "finance_appraisal_fee_advance_payments",
                "finance_fund_ledgers",
                "finance_invoice_application_items",
                "finance_invoice_applications",
                "finance_invoice_approval_request_items",
                "finance_invoice_approval_requests",
                "finance_rebate_application_items",
                "finance_rebate_applications",
                "finance_receivables",
                "finance_refund_applications",
                "finance_supplier_expense_application_items",
                "finance_supplier_expenses",
            ]
        ],
        (
            "c_payment_records",
            """
            UPDATE c_payment_records
            SET contract_id = NULL
            WHERE contract_id IN (
                SELECT id
                FROM c_contracts
                WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
            )
            """,
            ("contract_id",),
        ),
        (
            "finance_fund_ledgers",
            """
            UPDATE finance_fund_ledgers
            SET contract_id = NULL
            WHERE contract_id IN (
                SELECT id
                FROM c_contracts
                WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
            )
            """,
            ("contract_id",),
        ),
        (
            "finance_rebate_applications",
            """
            UPDATE finance_rebate_applications
            SET contract_id = NULL
            WHERE contract_id IN (
                SELECT id
                FROM c_contracts
                WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
            )
            """,
            ("contract_id",),
        ),
        (
            "finance_receivables",
            """
            UPDATE finance_receivables
            SET contract_id = NULL
            WHERE contract_id IN (
                SELECT id
                FROM c_contracts
                WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
            )
            """,
            ("contract_id",),
        ),
        (
            "education_classes",
            """
            UPDATE education_classes
            SET source_order_id = NULL
            WHERE source_order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
            """,
            ("source_order_id",),
        ),
        (
            "c_order_refund_applications",
            """
            UPDATE c_order_refund_applications
            SET payment_order_id = NULL,
                fund_ledger_id = NULL
            WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
               OR payment_order_id IN (
                   SELECT id
                   FROM c_payment_orders
                   WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
               )
               OR fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
            """,
            ("payment_order_id", "fund_ledger_id"),
        ),
        (
            "finance_appraisal_fee_advance_payments",
            """
            UPDATE finance_appraisal_fee_advance_payments
            SET payment_order_id = NULL,
                payment_record_id = NULL,
                fund_ledger_id = NULL,
                last_appraisal_application_id = NULL
            WHERE source_order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
               OR fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
            """,
            ("payment_order_id", "payment_record_id", "fund_ledger_id", "last_appraisal_application_id"),
        ),
        (
            "finance_invoice_approval_requests",
            """
            UPDATE finance_invoice_approval_requests
            SET fund_ledger_id = NULL
            WHERE fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
            """,
            ("fund_ledger_id",),
        ),
        (
            "finance_invoice_approval_request_items",
            """
            UPDATE finance_invoice_approval_request_items
            SET fund_ledger_id = NULL,
                allocation_id = NULL
            WHERE fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
               OR allocation_id IN (
                   SELECT id
                   FROM finance_fund_ledger_allocations
                   WHERE fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
               )
            """,
            ("fund_ledger_id", "allocation_id"),
        ),
        (
            "finance_invoice_applications",
            """
            UPDATE finance_invoice_applications
            SET fund_ledger_id = NULL
            WHERE fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
            """,
            ("fund_ledger_id",),
        ),
        (
            "finance_invoice_application_items",
            """
            UPDATE finance_invoice_application_items
            SET fund_ledger_id = NULL,
                allocation_id = NULL
            WHERE fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
               OR allocation_id IN (
                   SELECT id
                   FROM finance_fund_ledger_allocations
                   WHERE fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
               )
            """,
            ("fund_ledger_id", "allocation_id"),
        ),
        (
            "finance_supplier_expenses",
            """
            UPDATE finance_supplier_expenses
            SET fund_ledger_id = NULL
            WHERE fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
            """,
            ("fund_ledger_id",),
        ),
        (
            "finance_rebate_applications",
            """
            UPDATE finance_rebate_applications
            SET fund_ledger_id = NULL
            WHERE fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
            """,
            ("fund_ledger_id",),
        ),
        (
            "finance_appraisal_fee_applications",
            """
            UPDATE finance_appraisal_fee_applications
            SET fund_ledger_id = NULL
            WHERE fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
            """,
            ("fund_ledger_id",),
        ),
        (
            "c_order_product_change_applications",
            """
            UPDATE c_order_product_change_applications
            SET extra_payment_order_id = NULL,
                extra_fund_ledger_id = NULL,
                refund_application_id = NULL
            WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
               OR extra_fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
            """,
            ("extra_payment_order_id", "extra_fund_ledger_id", "refund_application_id"),
        ),
    ]
    for table_name, query, required_columns in updates:
        if not _table_exists(connection, table_name):
            continue
        if any(not _column_exists(connection, table_name, column_name) for column_name in required_columns):
            continue
        result.updated[table_name] = _delete(connection, query)


def _order_direct_spec(table_name: str, column_name: str, *, extra_where: str | None = None) -> _CleanupSpec:
    """Build a cleanup spec for a table with a direct order id reference."""
    where = f"{column_name} IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)"
    if extra_where:
        where = f"{where} AND {extra_where}"
    return _CleanupSpec(
        table=table_name,
        count_sql=f"SELECT COUNT(*) FROM {table_name} WHERE {where}",
        delete_sql=f"DELETE FROM {table_name} WHERE {where}",
        required_columns=(column_name,),
    )


def _student_direct_spec(table_name: str, column_name: str) -> _CleanupSpec:
    """Build a cleanup spec for a table with a direct student id reference."""
    where = f"{column_name} IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)"
    return _CleanupSpec(
        table=table_name,
        count_sql=f"SELECT COUNT(*) FROM {table_name} WHERE {where}",
        delete_sql=f"DELETE FROM {table_name} WHERE {where}",
        required_columns=(column_name,),
    )


def _order_spec(
    table_name: str,
    column_name: str,
    parent_table: str,
    parent_id_column: str,
    parent_order_column: str,
) -> _CleanupSpec:
    """Build a cleanup spec for a child table whose parent references a legacy order."""
    where = f"""
    {column_name} IN (
        SELECT p.{parent_id_column}
        FROM {parent_table} p
        JOIN tmp_legacy_student_order_clear_orders o ON o.order_id = p.{parent_order_column}
    )
    """
    return _CleanupSpec(
        table=table_name,
        count_sql=f"SELECT COUNT(*) FROM {table_name} WHERE {where}",
        delete_sql=f"DELETE FROM {table_name} WHERE {where}",
        required_columns=(column_name,),
    )


def _invoice_child_by_application_spec(
    table_name: str,
    column_name: str,
    parent_table: str,
    parent_id_column: str,
    *,
    include_order_id: bool = False,
) -> _CleanupSpec:
    """Build a cleanup spec for invoice child rows whose parent references a scoped order."""
    parent_where = f"""
    {column_name} IN (
        SELECT p.{parent_id_column}
        FROM {parent_table} p
        JOIN tmp_legacy_student_order_clear_orders o ON o.order_id = p.order_id
    )
    """
    order_where = " OR order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)" if include_order_id else ""
    where = f"({parent_where}{order_where})"
    required_columns = (column_name, "order_id") if include_order_id else (column_name,)
    return _CleanupSpec(
        table=table_name,
        count_sql=f"SELECT COUNT(*) FROM {table_name} WHERE {where}",
        delete_sql=f"DELETE FROM {table_name} WHERE {where}",
        required_columns=required_columns,
    )


def _invoice_external_spec() -> _CleanupSpec:
    """Build the cleanup spec for invoice external records through scoped invoice data."""
    where = """
    (
        application_id IN (
        SELECT id
        FROM finance_invoice_applications
        WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
        )
        OR adjustment_id IN (
            SELECT ar.id
            FROM finance_invoice_adjustment_records ar
            JOIN finance_invoice_applications ia ON ia.id = ar.application_id
            WHERE ia.order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
        )
    )
    """
    return _CleanupSpec(
        table="finance_invoice_external_records",
        count_sql=f"SELECT COUNT(*) FROM finance_invoice_external_records WHERE {where}",
        delete_sql=f"DELETE FROM finance_invoice_external_records WHERE {where}",
        required_columns=("application_id", "adjustment_id"),
    )


def _payment_refund_spec() -> _CleanupSpec:
    """Build the cleanup spec for payment refunds through scoped payment orders."""
    where = """
    payment_order_id IN (
        SELECT id
        FROM c_payment_orders
        WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
    )
    """
    return _CleanupSpec(
        table="c_payment_refunds",
        count_sql=f"SELECT COUNT(*) FROM c_payment_refunds WHERE {where}",
        delete_sql=f"DELETE FROM c_payment_refunds WHERE {where}",
        required_columns=("payment_order_id",),
    )


def _payment_notification_spec() -> _CleanupSpec:
    """Build the cleanup spec for payment notifications through scoped payment orders."""
    where = """
    payment_order_id IN (
        SELECT id
        FROM c_payment_orders
        WHERE order_id IN (SELECT order_id FROM tmp_legacy_student_order_clear_orders)
    )
    """
    return _CleanupSpec(
        table="c_payment_notifications",
        count_sql=f"SELECT COUNT(*) FROM c_payment_notifications WHERE {where}",
        delete_sql=f"DELETE FROM c_payment_notifications WHERE {where}",
        required_columns=("payment_order_id",),
    )


def _fund_ledger_allocation_spec() -> _CleanupSpec:
    """Build the cleanup spec for allocations linked to scoped legacy fund ledgers."""
    where = """
    fund_ledger_id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
    """
    return _CleanupSpec(
        table="finance_fund_ledger_allocations",
        count_sql=f"SELECT COUNT(*) FROM finance_fund_ledger_allocations WHERE {where}",
        delete_sql=f"DELETE FROM finance_fund_ledger_allocations WHERE {where}",
        required_columns=("fund_ledger_id",),
    )


def _fund_ledger_spec() -> _CleanupSpec:
    """Build the cleanup spec for migrated fund ledgers related to scoped students or orders."""
    where = """
    id IN (SELECT fund_ledger_id FROM tmp_legacy_student_order_clear_fund_ledgers)
    """
    return _CleanupSpec(
        table="finance_fund_ledgers",
        count_sql=f"SELECT COUNT(*) FROM finance_fund_ledgers WHERE {where}",
        delete_sql=f"DELETE FROM finance_fund_ledgers WHERE {where}",
        required_columns=("id", "order_id", "student_id", "ledger_no"),
    )


def _student_change_application_spec() -> _CleanupSpec:
    """Build the cleanup spec for migrated student change applications."""
    where = "student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)"
    return _CleanupSpec(
        table="student_change_applications",
        count_sql=f"SELECT COUNT(*) FROM student_change_applications WHERE {where}",
        delete_sql=f"DELETE FROM student_change_applications WHERE {where}",
        required_columns=("student_id",),
    )


def _customer_spec() -> _CleanupSpec:
    """Build the cleanup spec for customer placeholders created by student migration."""
    where = "id IN (SELECT customer_id FROM tmp_legacy_student_order_clear_customers)"
    return _CleanupSpec(
        table="customers",
        count_sql=f"SELECT COUNT(*) FROM customers WHERE {where}",
        delete_sql=f"DELETE FROM customers WHERE {where}",
        required_columns=("id", "source_code"),
    )


def _protected_counts(connection: Connection, options: StudentOrderClearOptions) -> dict[str, int]:
    """Return optional linked-row counts that would block student deletion unless included."""
    checks: dict[str, str] = {}
    if not options.include_course_study:
        checks["education_course_study_records"] = """
            SELECT COUNT(*)
            FROM education_course_study_records
            WHERE student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
        """
    if not options.include_practice:
        checks.update(
            {
                "legacy_practice_migration_errors": """
                    SELECT COUNT(*)
                    FROM legacy_practice_migration_errors
                    WHERE student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
                """,
                "student_wrong_questions": """
                    SELECT COUNT(*)
                    FROM student_wrong_questions
                    WHERE student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
                """,
                "practice_answers": """
                    SELECT COUNT(*)
                    FROM practice_answers
                    WHERE student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
                """,
                "practice_progress_stats": """
                    SELECT COUNT(*)
                    FROM practice_progress_stats
                    WHERE student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
                """,
                "practice_sessions": """
                    SELECT COUNT(*)
                    FROM practice_sessions
                    WHERE student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
                """,
                "legacy_practice_student_map": """
                    SELECT COUNT(*)
                    FROM legacy_practice_student_map
                    WHERE student_id IN (SELECT student_id FROM tmp_legacy_student_order_clear_students)
                """,
            }
        )
    protected: dict[str, int] = {}
    for table_name, query in checks.items():
        if not _table_exists(connection, table_name):
            continue
        row_count = _count(connection, query)
        if row_count > 0:
            protected[table_name] = row_count
    return protected


def _reset_sequences(connection: Connection, result: StudentOrderClearResult) -> None:
    """Reset serial sequences for tables that were fully cleared during cleanup."""
    for table_name, deleted_count in result.deleted.items():
        if deleted_count <= 0 or not _column_exists(connection, table_name, "id"):
            continue
        remaining_count = _count(
            connection,
            f"SELECT COUNT(*) FROM {table_name} WHERE TRUE",
        )
        if remaining_count > 0:
            continue
        sequence_name = connection.execute(text("SELECT pg_get_serial_sequence(:table_name, 'id')"), {"table_name": table_name}).scalar_one_or_none()
        if not sequence_name:
            continue
        connection.execute(
            text(
                """
                SELECT setval(
                    :sequence_name,
                    1,
                    FALSE
                )
                """
            ),
            {"sequence_name": sequence_name},
        )


def _remaining_counts(connection: Connection) -> dict[str, int]:
    """Return remaining legacy student/order counts after a cleanup attempt."""
    checks: dict[str, str] = {
        "students": f"SELECT COUNT(*) FROM students s WHERE {LEGACY_STUDENT_WHERE}",
        "c_orders": f"SELECT COUNT(*) FROM c_orders co WHERE {LEGACY_ORDER_WHERE}",
        "student_material_submissions": """
            SELECT COUNT(*)
            FROM student_material_submissions sms
            JOIN c_orders co ON co.id = sms.order_id
            WHERE co.source_type = 'legacy_student'
        """,
        "education_exam_scores": """
            SELECT COUNT(*)
            FROM education_exam_scores
            WHERE legacy_student_id IS NOT NULL
        """,
    }
    return {name: _count(connection, query) for name, query in checks.items() if _table_exists(connection, name)}
