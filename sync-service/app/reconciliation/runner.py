from app.reconciliation.certificate_sql_exporter import export_certificate_dimensions_sql
from app.reconciliation.class_product_migrator import print_class_product_plan
from app.reconciliation.class_product_sql_exporter import export_class_products_sql
from app.reconciliation.channel_migrator import (
    get_channel_source_counts,
    sync_legacy_student_order_channels,
    sync_order_channels,
    verify_channel_migration,
)
from app.reconciliation.channel_sql_exporter import export_channel_migration_sql
from app.reconciliation.c_crm_migrator import (
    clear_c_crm_data,
    get_c_crm_source_counts,
    sync_legacy_order_student_links,
    sync_c_crm_customers,
    sync_c_crm_fields,
    sync_c_crm_follow,
    sync_c_crm_leads,
    verify_c_crm_migration,
)
from app.reconciliation.exam_migrator import export_legacy_exam_sql, get_legacy_exam_source_counts, sync_legacy_exams
from app.reconciliation.legacy_cost_migrator import get_legacy_cost_source_counts, sync_legacy_costs
from app.reconciliation.legacy_order_correction_sql import (
    LegacyOrderCorrectionSqlOptions,
    generate_legacy_order_correction_sql,
)
from app.reconciliation.legacy_teaching_sql_exporter import export_legacy_teaching_sql, get_legacy_teaching_source_counts
from app.reconciliation.legacy_teaching_class_sql_exporter import (
    export_legacy_teaching_class_sql,
    get_legacy_teaching_class_source_counts,
)
from app.reconciliation.course_learning_migrator import (
    get_legacy_course_learning_source_counts,
    sync_legacy_course_learning_data,
    verify_legacy_course_learning_migration,
)
from app.reconciliation.course_sku_migrator import sync_course_skus_from_courses, verify_course_sku_sync
from app.reconciliation.migrator import get_source_counts, run_auth_migration
from app.reconciliation.question_bank_migrator import clear_question_bank_data, sync_question_bank_data
from app.reconciliation.question_bank_sql_exporter import export_question_bank_sql
from app.reconciliation.student_migrator import get_student_source_counts, sync_students_and_orders
from app.reconciliation.student_order_cleaner import StudentOrderClearOptions, clear_student_order_data
from app.reconciliation.student_sql_exporter import export_student_order_sql


def print_sync_plan() -> None:
    mappings = {
        "company": "unified_companies",
        "system_user": "unified_users",
        "department": "unified_departments",
        "post": "unified_posts",
    }

    for source_table, target_table in mappings.items():
        print(f"{source_table} -> {target_table}")


def print_source_summary() -> None:
    counts = get_source_counts()
    print("Legacy auth source summary:")
    print(f"- companies: {counts.companies}")
    print(f"- departments: {counts.departments}")
    print(f"- posts: {counts.posts}")
    print(f"- users: {counts.users}")
    print(f"- roles (ignored): {counts.roles}")
    print(f"- permissions (ignored): {counts.permissions}")
    print(f"- data permission rules (ignored): {counts.data_rules}")


def run_auth_sync() -> None:
    run_auth_migration()
    print("Auth migration completed.")


def run_certificate_dimension_sync(output_path: str | None = None) -> None:
    """Export a clean certificate-dimension rebuild SQL file."""
    output, summary = export_certificate_dimensions_sql(output_path=output_path)
    print("Certificate dimension migration SQL exported.")
    print(f"- output: {output}")
    print(f"- work types: {summary.work_types}")
    print(f"- work levels: {summary.work_levels}")
    print(f"- work directions: {summary.work_directions}")


def print_class_product_summary() -> None:
    """Print local JSON class product migration summary."""
    print_class_product_plan()


def run_class_product_sync(output_path: str | None = None) -> None:
    """Export a clean class-product rebuild SQL file."""
    output, result = export_class_products_sql(output_path=output_path)
    print("Class product migration SQL exported.")
    print(f"- output: {output}")
    print(f"- mappings: {result.mappings}")
    print(f"- active classes: {result.active_classes}")
    print(f"- target work types: {result.target_work_types}")
    print(f"- target work levels: {result.target_work_levels}")
    print(f"- target work directions: {result.target_work_directions}")
    print(f"- certificates: {result.certificates}")
    print(f"- products: {result.products}")
    print(f"- fee components: {result.fee_components}")


def print_channel_summary() -> None:
    """Print legacy order channel source counts."""
    counts = get_channel_source_counts()
    print("Legacy channel source summary:")
    print(f"- channels: {counts.source_channels}")
    print(f"- prices: {counts.source_prices}")


def run_channel_sync(output_path: str | None = None, force: bool = False) -> None:
    """Export legacy order channel and student order channel migration SQL."""
    output, result = export_channel_migration_sql(output_path=output_path, force=force)
    print("Legacy channel migration SQL exported.")
    print(f"- output: {output}")
    print(f"- source channels: {result.source_channels}")
    print(f"- source prices: {result.source_prices}")
    print(f"- source student channel rows: {result.source_student_channel_rows}")
    print(f"- source users: {result.source_users}")
    print(f"- force existing order channels: {force}")


def run_student_order_channel_sync(force: bool = False) -> None:
    """Backfill migrated student orders with legacy channel ids."""
    result = sync_legacy_student_order_channels(force=force)
    print("Legacy student order channel backfill completed.")
    print(f"- orders linked: {result.orders_linked}")
    print(f"- missing channels: {len(result.missing_channels)}")


def print_channel_verify() -> None:
    """Print channel migration verification counts."""
    result = verify_channel_migration()
    print("Channel migration verification:")
    print(f"- source channels: {result['source']['channels']}")
    print(f"- target entities: {result['target']['entities']}")
    print(f"- target contracts: {result['target']['contracts']}")
    print(f"- target channels: {result['target']['channels']}")
    print(f"- source prices: {result['source']['prices']}")
    print(f"- target prices: {result['target']['prices']}")
    print(f"- source student channel rows: {result['source']['studentChannelRows']}")
    print(f"- linked legacy student orders: {result['target']['linkedOrders']}")


def print_c_crm_summary() -> None:
    counts = get_c_crm_source_counts()
    print("Legacy C CRM source summary:")
    print(f"- dictionaries: {counts.dictionaries}")
    print(f"- dictionary items: {counts.dictionary_items}")
    print(f"- customers: {counts.customers}")
    print(f"- leads: {counts.leads}")
    print(f"- clue operation logs: {counts.clue_logs}")
    print(f"- latest follow records: {counts.clue_latest_follow}")
    print(f"- visit records: {counts.visit_records}")
    print(f"- call records: {counts.call_records}")
    print(f"- ad clues: {counts.ad_clues}")


def run_c_crm_fields_sync() -> None:
    sync_c_crm_fields()
    print("C CRM field sync completed.")


def run_c_crm_clear() -> None:
    """Clear C-end CRM data before a clean migration run."""
    clear_c_crm_data()
    print("C CRM data cleared.")


def run_c_crm_sync() -> None:
    """Run the full C-end CRM migration in dependency order."""
    sync_c_crm_fields()
    print("C CRM field sync completed.")
    sync_c_crm_customers()
    print("C CRM customer sync completed.")
    sync_c_crm_leads()
    print("C CRM lead sync completed.")
    sync_c_crm_follow()
    print("C CRM follow sync completed.")


def run_c_crm_customer_sync() -> None:
    sync_c_crm_customers()
    print("C CRM customer sync completed.")


def run_c_crm_lead_sync() -> None:
    sync_c_crm_leads()
    print("C CRM lead sync completed.")


def run_c_crm_follow_sync() -> None:
    sync_c_crm_follow()
    print("C CRM follow sync completed.")


def run_order_student_link_sync() -> None:
    """Bind migrated old-system orders to normalized students by phone."""
    linked_count = sync_legacy_order_student_links()
    print("Legacy order student link sync completed.")
    print(f"- orders linked by phone: {linked_count}")


def print_c_crm_verify() -> None:
    result = verify_c_crm_migration()
    print("C CRM migration verification:")
    print(f"- source customers: {result['source']['customers']}")
    print(f"- target customers: {result['target']['customers']}")
    print(f"- source leads: {result['source']['leads']}")
    print(f"- target leads: {result['target']['leads']}")
    print(f"- source dictionary items: {result['source']['dictionaryItems']}")
    print(f"- target field options: {result['target']['fieldOptions']}")
    print(f"- source follow records: {result['source']['followRecords']}")
    print(f"- target follow records: {result['target']['followRecords']}")
    print(f"- target lead assignments: {result['target']['leadAssignments']}")


def print_student_summary(min_legacy_student_id: int | None = None) -> None:
    """Print legacy student migration source counts."""
    counts = get_student_source_counts(min_legacy_student_id=min_legacy_student_id)
    print("Legacy student source summary:")
    if min_legacy_student_id is not None:
        print(f"- min legacy student id: {min_legacy_student_id}")
    print(f"- total students: {counts.source_total}")
    print(f"- not deleted students: {counts.source_not_deleted}")
    print(f"- distinct phones: {counts.source_distinct_phones}")


def print_legacy_exam_summary() -> None:
    """Print legacy exam source counts."""
    counts = get_legacy_exam_source_counts()
    print("Legacy exam source summary:")
    print(f"- exams: {counts.source_total}")


def print_legacy_cost_summary() -> None:
    """Print legacy student cost migration source counts."""
    counts = get_legacy_cost_source_counts()
    print("Legacy student cost source summary:")
    print(f"- source total: {counts.source_total}")
    print(f"- source active: {counts.source_active}")
    print(f"- migrated legacy orders: {counts.matched_orders}")
    print(f"- orphan cost rows: {counts.skipped_orphan_students}")
    print(f"- deleted-student cost rows: {counts.skipped_deleted_students}")
    print(f"- source pay amount: {counts.source_pay_amount}")
    print(f"- source refund amount: {counts.source_refund_amount}")
    print(f"- source payout amount: {counts.source_payout_amount}")


def print_legacy_teaching_summary() -> None:
    """Print legacy teaching plan and check-in source counts."""
    counts = get_legacy_teaching_source_counts()
    print("Legacy teaching source summary:")
    print(f"- source plans total: {counts.source_plans_total}")
    print(f"- source plans active: {counts.source_plans_active}")
    print(f"- source evaluates total: {counts.source_evaluates_total}")
    print(f"- source evaluates active: {counts.source_evaluates_active}")
    print(f"- source evaluate plans: {counts.source_evaluate_plan_count}")
    print(f"- source evaluate students: {counts.source_evaluate_student_count}")
    print(f"- source attended rows: {counts.attended_count}")
    print(f"- source pending rows: {counts.pending_count}")
    print(f"- matched legacy students: {counts.matched_legacy_students}")
    print(f"- matched target students: {counts.matched_target_students}")


def print_legacy_teaching_class_summary() -> None:
    """Print legacy teaching class source counts."""
    counts = get_legacy_teaching_class_source_counts()
    print("Legacy teaching class source summary:")
    print(f"- source classes total: {counts.source_classes_total}")
    print(f"- source classes active: {counts.source_classes_active}")
    print(f"- source order rows: {counts.source_order_rows}")
    print(f"- matched orders: {counts.matched_orders}")
    print(f"- matched students: {counts.matched_students}")
    print(f"- unmatched head teachers: {counts.unmatched_head_teachers}")
    print(f"- unmatched order teachers: {counts.unmatched_order_teachers}")
    print(f"- teacher mismatch orders: {counts.teacher_mismatch_orders}")
    print(f"- derived classes: {counts.derived_classes}")
    print(f"- missing target orders: {counts.missing_target_orders}")
    print(f"- missing target students: {counts.missing_target_students}")
    print(f"- students with multiple classes: {counts.students_with_multiple_classes}")


def print_legacy_course_learning_summary() -> None:
    """Print legacy course learning source counts."""
    counts = get_legacy_course_learning_source_counts()
    print("Legacy course learning source summary:")
    print(f"- courses: {counts.source_courses}")
    print(f"- chapters: {counts.source_chapters}")
    print(f"- lessons: {counts.source_lessons}")
    print(f"- study records: {counts.source_study_records}")


def run_course_sku_sync() -> None:
    """Create certificate online-course SKUs from existing course bindings."""
    result = sync_course_skus_from_courses()
    print("Course SKU sync completed.")
    print(f"- certificate groups: {result.certificate_groups}")
    print(f"- skus created: {result.skus_created}")
    print(f"- skus updated: {result.skus_updated}")
    print(f"- sku certificates replaced: {result.sku_certificates_replaced}")
    print(f"- courses bound: {result.courses_bound}")
    print(f"- course stats refreshed: {result.course_stats_refreshed}")


def print_course_sku_verify() -> None:
    """Print verification counts for generated course SKUs."""
    result = verify_course_sku_sync()
    print("Course SKU sync verification:")
    print(f"- certificate course groups: {result['certificateCourseGroups']}")
    print(f"- generated SKUs: {result['generatedSkus']}")
    print(f"- generated SKU resources: {result['generatedSkuResources']}")
    print(f"- courses with lessons: {result['coursesWithLessons']}")
    print(f"- courses with students: {result['coursesWithStudents']}")


def run_legacy_course_learning_sync(
    *,
    dry_run: bool = False,
    sample_limit: int | None = None,
    sync_resources_only: bool = False,
    sync_study_only: bool = False,
) -> None:
    """Sync legacy course resources and study records."""
    result = sync_legacy_course_learning_data(
        dry_run=dry_run,
        sample_limit=sample_limit,
        sync_resources_only=sync_resources_only,
        sync_study_only=sync_study_only,
    )
    print("Legacy course learning migration completed.")
    print(f"- dry run: {dry_run}")
    print(f"- source courses: {result.source_courses}")
    print(f"- source chapters: {result.source_chapters}")
    print(f"- source lessons: {result.source_lessons}")
    print(f"- source study records: {result.source_study_records}")
    print(f"- courses upserted: {result.courses_upserted}")
    print(f"- chapters upserted: {result.chapters_upserted}")
    print(f"- lessons upserted: {result.lessons_upserted}")
    print(f"- study records upserted: {result.study_records_upserted}")
    print(f"- courses linked certificates: {result.courses_linked_certificates}")
    print(f"- courses unmatched certificates: {result.courses_unmatched_certificates}")
    print(f"- unmatched students: {result.unmatched_students}")
    print(f"- orphan lessons: {result.orphan_lessons}")
    print(f"- orphan study records: {result.orphan_study_records}")
    print(f"- error count: {len(result.errors)}")


def print_legacy_course_learning_verify() -> None:
    """Print legacy course learning migration verification counts."""
    result = verify_legacy_course_learning_migration()
    print("Legacy course learning migration verification:")
    print(f"- source courses: {result['source']['courses']}")
    print(f"- target courses: {result['target']['courses']}")
    print(f"- target courses with certificate: {result['target']['coursesWithCertificate']}")
    print(f"- target courses without certificate: {result['target']['coursesWithoutCertificate']}")
    print(f"- source chapters: {result['source']['chapters']}")
    print(f"- target chapters: {result['target']['chapters']}")
    print(f"- source lessons: {result['source']['lessons']}")
    print(f"- target lessons: {result['target']['lessons']}")
    print(f"- source study records: {result['source']['studyRecords']}")
    print(f"- target study records: {result['target']['studyRecords']}")
    print(f"- unmatched students: {result['target']['unmatchedStudents']}")


def run_question_bank_clear() -> None:
    """Clear migrated question-bank data before a clean resync."""
    clear_question_bank_data()
    print("Question bank data cleared.")


def run_question_bank_sync(sample_limit: int | None = None, dry_run: bool = False) -> None:
    """Sync legacy question-bank data into the new system."""
    result = sync_question_bank_data(sample_limit=sample_limit, dry_run=dry_run)
    print("Question bank sync completed.")
    print(f"- students total: {result.students_total}")
    print(f"- students matched: {result.students_matched}")
    print(f"- students unmatched: {result.students_unmatched}")
    print(f"- bank upserted: {result.bank_upserted}")
    print(f"- subjects upserted: {result.subjects_upserted}")
    print(f"- chapters upserted: {result.chapters_upserted}")
    print(f"- questions upserted: {result.questions_upserted}")
    print(f"- options upserted: {result.options_upserted}")
    print(f"- rules upserted: {result.rules_upserted}")
    print(f"- papers upserted: {result.papers_upserted}")
    print(f"- paper questions upserted: {result.paper_questions_upserted}")
    print(f"- sessions upserted: {result.sessions_upserted}")
    print(f"- answers upserted: {result.answers_upserted}")
    print(f"- progress stats upserted: {result.progress_stats_upserted}")
    print(f"- wrong questions upserted: {result.wrong_questions_upserted}")
    print(f"- migration errors upserted: {result.migration_errors_upserted}")
    print(f"- skipped chapters: {result.skipped_chapters}")
    print(f"- skipped questions: {result.skipped_questions}")
    print(f"- error count: {len(result.errors)}")


def run_question_bank_sql_export(output_path: str | None = None, sample_limit: int | None = None) -> None:
    """Export question-bank migration SQL for manual import."""
    output, result = export_question_bank_sql(output_path=output_path, sample_limit=sample_limit)
    print("Question bank SQL exported.")
    print(f"- output: {output}")
    print(f"- students total: {result.students_total}")
    print(f"- students matched: {result.students_matched}")
    print(f"- students unmatched: {result.students_unmatched}")
    print(f"- bank rows: {result.bank_upserted}")
    print(f"- subject rows: {result.subjects_upserted}")
    print(f"- chapter rows: {result.chapters_upserted}")
    print(f"- question rows: {result.questions_upserted}")
    print(f"- option rows: {result.options_upserted}")
    print(f"- rule rows: {result.rules_upserted}")
    print(f"- paper rows: {result.papers_upserted}")
    print(f"- paper question rows: {result.paper_questions_upserted}")
    print(f"- session rows: {result.sessions_upserted}")
    print(f"- answer rows: {result.answers_upserted}")
    print(f"- progress rows: {result.progress_stats_upserted}")
    print(f"- wrong question rows: {result.wrong_questions_upserted}")
    print(f"- skipped chapters: {result.skipped_chapters}")
    print(f"- skipped questions: {result.skipped_questions}")


def run_legacy_exam_sync(
    min_legacy_exam_id: int | None = None,
    *,
    output_path: str | None = None,
    direct: bool = False,
) -> None:
    """Export or directly sync legacy fire operator exam time and score rows."""
    if direct:
        result = sync_legacy_exams(min_legacy_exam_id=min_legacy_exam_id)
        print("Legacy exam sync completed.")
    else:
        output, result = export_legacy_exam_sql(
            output_path=output_path,
            min_legacy_exam_id=min_legacy_exam_id,
        )
        print("Legacy exam migration SQL exported.")
        print(f"- output: {output}")
        print("- import: psql -v ON_ERROR_STOP=1 -f <output.sql>")
    if min_legacy_exam_id is not None:
        print(f"- min legacy exam id: {min_legacy_exam_id}")
    print(f"- source exams: {result.source_total}")
    print(f"- matched orders: {result.matched_orders}")
    print(f"- unmatched legacy students: {result.unmatched_legacy_students}")
    print(f"- skipped non-fire orders: {result.skipped_non_fire}")
    stat_label = "upserted" if direct else "planned"
    print(f"- arrangements {stat_label}: {result.arrangement_rows_upserted}")
    print(f"- score rows {stat_label}: {result.score_rows_upserted}")


def run_legacy_teaching_sync(
    output_path: str | None = None,
    min_legacy_plan_id: int | None = None,
) -> None:
    """Export legacy teaching plan and check-in migration SQL."""
    output, summary = export_legacy_teaching_sql(
        output_path=output_path,
        min_legacy_plan_id=min_legacy_plan_id,
    )
    print("Legacy teaching migration SQL exported.")
    print(f"- output: {output}")
    print("- import: psql -v ON_ERROR_STOP=1 -f <output.sql>")
    if min_legacy_plan_id is not None:
        print(f"- min legacy plan id: {min_legacy_plan_id}")
    print(f"- source plans: {summary.source_plans}")
    print(f"- source evaluates: {summary.source_evaluates}")
    print(f"- plans staged: {summary.plans_staged}")
    print(f"- teachers staged: {summary.teachers_staged}")
    print(f"- teachers existing: {summary.teachers_existing}")
    print(f"- teachers to create: {summary.teachers_to_create}")
    print(f"- students staged: {summary.students_staged}")
    print(f"- matched students: {summary.matched_students}")
    print(f"- skipped unmatched students: {summary.skipped_unmatched_students}")
    print(f"- skipped missing plan: {summary.skipped_missing_plan}")
    print(f"- matched teachers: {summary.matched_teachers}")
    print(f"- unmatched teachers: {len(summary.unmatched_teachers)}")
    print(f"- attendance status counts: {summary.attendance_status_counts}")
    print(f"- sign source counts: {summary.sign_source_counts}")


def run_legacy_teaching_class_sync(
    output_path: str | None = None,
    min_legacy_class_id: int | None = None,
) -> None:
    """Export legacy teaching class migration SQL."""
    output, summary = export_legacy_teaching_class_sql(
        output_path=output_path,
        min_legacy_class_id=min_legacy_class_id,
    )
    print("Legacy teaching class migration SQL exported.")
    print(f"- output: {output}")
    print("- import: psql -v ON_ERROR_STOP=1 -f <output.sql>")
    if min_legacy_class_id is not None:
        print(f"- min legacy class id: {min_legacy_class_id}")
    print(f"- source classes: {summary.source_classes}")
    print(f"- source order rows: {summary.source_order_rows}")
    print(f"- classes staged: {summary.classes_staged}")
    print(f"- orders staged: {summary.orders_staged}")
    print(f"- matched orders: {summary.matched_orders}")
    print(f"- matched students: {summary.matched_students}")
    print(f"- missing target orders: {summary.missing_target_orders}")
    print(f"- missing target students: {summary.missing_target_students}")
    print(f"- students with multiple classes: {summary.students_with_multiple_classes}")
    print(f"- teacher mismatch orders: {summary.teacher_mismatch_orders}")
    print(f"- derived classes: {summary.derived_classes}")
    print(f"- class status counts: {summary.class_status_counts}")
    print(f"- unmatched head teachers: {len(summary.unmatched_head_teachers)}")
    if summary.unmatched_head_teachers:
        print(f"- unmatched head teachers sample: {summary.unmatched_head_teachers[:10]}")
    print(f"- unmatched order teachers: {len(summary.unmatched_order_teachers)}")
    if summary.unmatched_order_teachers:
        print(f"- unmatched order teachers sample: {summary.unmatched_order_teachers[:10]}")


def run_legacy_cost_sync(
    sample_limit: int | None = None,
    dry_run: bool = False,
    min_legacy_cost_id: int | None = None,
) -> None:
    """Sync legacy student costs into finance tables."""
    result = sync_legacy_costs(
        sample_limit=sample_limit,
        dry_run=dry_run,
        min_legacy_cost_id=min_legacy_cost_id,
    )
    print("Legacy student cost sync completed.")
    print(f"- dry run: {dry_run}")
    if min_legacy_cost_id is not None:
        print(f"- min legacy cost id: {min_legacy_cost_id}")
    print(f"- source total: {result.source_total}")
    print(f"- source active processed: {result.source_active}")
    print(f"- matched cost rows: {result.matched_orders}")
    print(f"- unmatched orders: {result.unmatched_orders}")
    print(f"- receipt accounts upserted: {result.receipt_accounts_upserted}")
    print(f"- fee items upserted: {result.fee_items_upserted}")
    print(f"- payment records upserted: {result.payment_records_upserted}")
    print(f"- income ledgers upserted: {result.income_ledgers_upserted}")
    print(f"- refund applications upserted: {result.refund_applications_upserted}")
    print(f"- refund ledgers upserted: {result.refund_ledgers_upserted}")
    print(f"- payout ledgers upserted: {result.payout_ledgers_upserted}")
    print(f"- legacy default fee items deleted: {result.legacy_default_fee_items_deleted}")
    print(f"- orders recalculated: {result.orders_recalculated}")
    print(f"- source pay amount: {result.source_pay_amount}")
    print(f"- source refund amount: {result.source_refund_amount}")
    print(f"- source payout amount: {result.source_payout_amount}")
    print(f"- error count: {len(result.errors)}")


def run_student_sync(
    min_legacy_student_id: int | None = None,
    *,
    output_path: str | None = None,
    direct: bool = False,
) -> None:
    """Export or directly sync legacy students into normalized students and unified orders."""
    if direct:
        result = sync_students_and_orders(min_legacy_student_id=min_legacy_student_id)
        print("Student/order migration completed.")
    else:
        output, result = export_student_order_sql(
            output_path=output_path,
            min_legacy_student_id=min_legacy_student_id,
        )
        print("Student/order migration SQL exported.")
        print(f"- output: {output}")
        print("- import: psql -v ON_ERROR_STOP=1 -f <output.sql>")
    if min_legacy_student_id is not None:
        print(f"- min legacy student id: {min_legacy_student_id}")
    print(f"- source total: {result.source_total}")
    print(f"- source not deleted: {result.source_not_deleted}")
    print(f"- source distinct phones: {result.source_distinct_phones}")
    stat_label = "upserted" if direct else "planned"
    print(f"- students {stat_label}: {result.students_upserted}")
    print(f"- orders {stat_label}: {result.orders_upserted}")
    print(f"- customers {stat_label}: {result.customers_upserted}")
    print(f"- matched products: {result.matched_products}")
    print(f"- unmatched product class ids: {len(result.unmatched_products)}")
    for class_id, student_ids in list(sorted(result.unmatched_products.items()))[:20]:
        print(f"  - class {class_id}: {student_ids[:10]}")
    print(f"- matched source owners: {result.matched_source_owners}")
    print(f"- unmatched source owners: {len(result.unmatched_source_owners)}")
    for item in result.unmatched_source_owners[:20]:
        print(f"  - source_user_id {item['sourceUserId']}: legacy student {item['legacyStudentId']}")
    print(f"- matched owners: {result.matched_owners}")
    print(f"- unmatched owners: {len(result.unmatched_owners)}")
    for item in result.unmatched_owners[:20]:
        print(
            f"  - add_user_id {item['legacyUserId']} ({item.get('legacyUserName') or '-'}): "
            f"legacy student {item['legacyStudentId']}"
        )
    print(f"- matched teachers: {result.matched_teachers}")
    print(f"- unmatched teachers: {len(result.unmatched_teachers)}")
    for item in result.unmatched_teachers[:20]:
        print(
            f"  - user_id {item['legacyUserId']} ({item.get('legacyUserName') or '-'}): "
            f"legacy student {item['legacyStudentId']}"
        )
    print(f"- enrollment statuses: {result.enrollment_status_counts}")
    print(f"- payment statuses: {result.payment_status_counts}")
    print(f"- refund statuses: {result.refund_status_counts}")
    if direct:
        print(f"- existing legacy orders linked by phone: {result.existing_orders_linked}")
    else:
        print("- existing legacy orders linked by phone: calculated when SQL is imported")
    print(f"- samples: {result.sample_mappings}")


def run_student_order_clear(
    *,
    confirm: bool = False,
    include_practice: bool = False,
    include_course_study: bool = False,
    min_legacy_student_id: int | None = None,
    reset_sequence: bool = False,
) -> None:
    """Clear migrated legacy student/order data before a clean migration test run."""
    effective_reset_sequence = reset_sequence or confirm
    result = clear_student_order_data(
        StudentOrderClearOptions(
            confirm=confirm,
            include_practice=include_practice,
            include_course_study=include_course_study,
            min_legacy_student_id=min_legacy_student_id,
            reset_sequence=effective_reset_sequence,
        )
    )
    print("Legacy student/order cleanup completed.")
    print(f"- dry run: {result.dry_run}")
    print(f"- include practice: {result.include_practice}")
    print(f"- include course study: {result.include_course_study}")
    print(f"- reset sequence: {result.reset_sequence}")
    if result.min_legacy_student_id is not None:
        print(f"- min legacy student id: {result.min_legacy_student_id}")
    print("- planned rows:")
    for table_name, row_count in result.counts.items():
        print(f"  - {table_name}: {row_count}")
    if result.updated:
        print("- pre-delete updates:")
        for table_name, row_count in result.updated.items():
            print(f"  - {table_name}: {row_count}")
    if result.deleted:
        print("- deleted rows:")
        for table_name, row_count in result.deleted.items():
            print(f"  - {table_name}: {row_count}")
    if result.skipped_tables:
        print("- skipped tables:")
        for table_name in result.skipped_tables:
            print(f"  - {table_name}")
    if result.protected_counts:
        print("- protected optional rows:")
        for table_name, row_count in result.protected_counts.items():
            print(f"  - {table_name}: {row_count}")
        print("  - add --include-course-study and/or --include-practice to clear these rows")
    if result.blocked_reason:
        print(f"- blocked: {result.blocked_reason}")
    print("- remaining legacy rows:")
    for table_name, row_count in result.remaining.items():
        print(f"  - {table_name}: {row_count}")
    if result.dry_run:
        print("- no data changed; rerun with --confirm to execute cleanup")


def run_legacy_order_correction_sql(
    *,
    order_no: str,
    order_type: str,
    operator_id: int = 1,
    reason: str | None = None,
    deal_amount: str | None = None,
    include_appraisal_fee: bool = True,
    output_path: str | None = None,
) -> None:
    """Generate SQL that corrects one migrated legacy order's payment type."""
    sql = generate_legacy_order_correction_sql(
        LegacyOrderCorrectionSqlOptions(
            order_no=order_no,
            order_type=order_type,
            operator_id=operator_id,
            reason=reason,
            deal_amount=deal_amount,
            include_appraisal_fee=include_appraisal_fee,
        )
    )
    if output_path:
        from pathlib import Path

        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(sql, encoding="utf-8")
        print("Legacy order correction SQL exported.")
        print(f"- output: {output}")
        print("- import: psql -v ON_ERROR_STOP=1 -f <output.sql>")
    else:
        print(sql)
