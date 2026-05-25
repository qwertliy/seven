from app.reconciliation.certificate_migrator import sync_certificate_dimensions
from app.reconciliation.class_product_migrator import print_class_product_plan, sync_class_products
from app.reconciliation.channel_migrator import (
    get_channel_source_counts,
    sync_legacy_student_order_channels,
    sync_order_channels,
    verify_channel_migration,
)
from app.reconciliation.c_crm_migrator import (
    clear_c_crm_data,
    get_c_crm_source_counts,
    sync_legacy_course_order_cleanup,
    sync_legacy_order_student_links,
    sync_c_crm_customers,
    sync_c_crm_fields,
    sync_c_crm_follow,
    sync_c_crm_leads,
    sync_c_crm_orders,
    verify_c_crm_migration,
)
from app.reconciliation.exam_migrator import get_legacy_exam_source_counts, sync_legacy_exams
from app.reconciliation.migrator import get_source_counts, run_auth_migration
from app.reconciliation.question_bank_migrator import clear_question_bank_data, sync_question_bank_data
from app.reconciliation.student_migrator import get_student_source_counts, sync_students_and_orders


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


def run_certificate_dimension_sync() -> None:
    sync_certificate_dimensions()
    print("Certificate dimension sync completed.")


def print_class_product_summary() -> None:
    """Print local JSON class product migration summary."""
    print_class_product_plan()


def run_class_product_sync() -> None:
    """Sync clean dimensions, certificates and products from legacy class JSON files."""
    result = sync_class_products()
    print("Class product migration completed.")
    print(f"- mappings: {result.mappings}")
    print(f"- active classes: {result.active_classes}")
    print(f"- target work types: {result.target_work_types}")
    print(f"- target work levels: {result.target_work_levels}")
    print(f"- target work directions: {result.target_work_directions}")
    print(f"- work types upserted: {result.work_types_upserted}")
    print(f"- work levels upserted: {result.work_levels_upserted}")
    print(f"- work directions upserted: {result.work_directions_upserted}")
    print(f"- certificates upserted: {result.certificates_upserted}")
    print(f"- products upserted: {result.products_upserted}")


def print_channel_summary() -> None:
    """Print legacy order channel source counts."""
    counts = get_channel_source_counts()
    print("Legacy channel source summary:")
    print(f"- channels: {counts.source_channels}")
    print(f"- prices: {counts.source_prices}")


def run_channel_sync() -> None:
    """Sync legacy order channels and channel product prices."""
    result = sync_order_channels()
    print("Legacy channel migration completed.")
    print(f"- source channels: {result.source_channels}")
    print(f"- source prices: {result.source_prices}")
    print(f"- channels upserted: {result.channels_upserted}")
    print(f"- prices upserted: {result.prices_upserted}")
    print(f"- missing products: {len(result.missing_products)}")
    print(f"- missing channels: {len(result.missing_channels)}")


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
    print(f"- orders: {counts.orders}")
    print(f"- payments: {counts.payments}")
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
    sync_c_crm_orders()
    print("C CRM order/payment sync completed.")


def run_c_crm_customer_sync() -> None:
    sync_c_crm_customers()
    print("C CRM customer sync completed.")


def run_c_crm_lead_sync() -> None:
    sync_c_crm_leads()
    print("C CRM lead sync completed.")


def run_c_crm_follow_sync() -> None:
    sync_c_crm_follow()
    print("C CRM follow sync completed.")


def run_c_crm_order_sync() -> None:
    """Sync C-end orders, generated electronic contracts and payment records."""
    sync_c_crm_orders()
    print("C CRM order/payment sync completed.")


def run_order_student_link_sync() -> None:
    """Bind migrated old-system orders to normalized students by phone."""
    linked_count = sync_legacy_order_student_links()
    print("Legacy order student link sync completed.")
    print(f"- orders linked by phone: {linked_count}")


def run_legacy_course_order_cleanup() -> None:
    """Backfill products, deduplicate and relink migrated legacy course orders."""
    result = sync_legacy_course_order_cleanup()
    print("Legacy course order cleanup completed.")
    print(f"- products linked: {result['linkedProducts']}")
    print(f"- duplicate orders removed: {result['deduplicatedOrders']}")
    print(f"- student links refreshed: {result['linkedStudents']}")


def print_c_crm_verify() -> None:
    result = verify_c_crm_migration()
    print("C CRM migration verification:")
    print(f"- source customers: {result['source']['customers']}")
    print(f"- target customers: {result['target']['customers']}")
    print(f"- source leads: {result['source']['leads']}")
    print(f"- target leads: {result['target']['leads']}")
    print(f"- source orders: {result['source']['orders']}")
    print(f"- target orders: {result['target']['orders']}")
    print(f"- source payments: {result['source']['payments']}")
    print(f"- target payments: {result['target']['payments']}")
    print(f"- source dictionary items: {result['source']['dictionaryItems']}")
    print(f"- target field options: {result['target']['fieldOptions']}")
    print(f"- source follow records: {result['source']['followRecords']}")
    print(f"- target follow records: {result['target']['followRecords']}")
    print(f"- target lead assignments: {result['target']['leadAssignments']}")


def print_student_summary() -> None:
    """Print legacy student migration source counts."""
    counts = get_student_source_counts()
    print("Legacy student source summary:")
    print(f"- total students: {counts.source_total}")
    print(f"- not deleted students: {counts.source_not_deleted}")
    print(f"- distinct phones: {counts.source_distinct_phones}")


def print_legacy_exam_summary() -> None:
    """Print legacy exam source counts."""
    counts = get_legacy_exam_source_counts()
    print("Legacy exam source summary:")
    print(f"- exams: {counts.source_total}")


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


def run_legacy_exam_sync() -> None:
    """Sync legacy fire operator exam time and score rows."""
    result = sync_legacy_exams()
    print("Legacy exam sync completed.")
    print(f"- source exams: {result.source_total}")
    print(f"- matched orders: {result.matched_orders}")
    print(f"- unmatched legacy students: {result.unmatched_legacy_students}")
    print(f"- skipped non-fire orders: {result.skipped_non_fire}")
    print(f"- arrangements upserted: {result.arrangement_rows_upserted}")
    print(f"- score rows upserted: {result.score_rows_upserted}")


def run_student_sync() -> None:
    """Sync legacy students into normalized students and unified orders."""
    result = sync_students_and_orders()
    print("Student/order migration completed.")
    print(f"- source total: {result.source_total}")
    print(f"- source not deleted: {result.source_not_deleted}")
    print(f"- source distinct phones: {result.source_distinct_phones}")
    print(f"- students upserted: {result.students_upserted}")
    print(f"- orders upserted: {result.orders_upserted}")
    print(f"- customers upserted: {result.customers_upserted}")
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
    print(f"- existing legacy orders linked by phone: {result.existing_orders_linked}")
    print(f"- samples: {result.sample_mappings}")
