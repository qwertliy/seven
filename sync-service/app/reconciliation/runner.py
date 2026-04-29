from app.reconciliation.certificate_migrator import sync_certificate_dimensions
from app.reconciliation.c_crm_migrator import (
    clear_c_crm_data,
    get_c_crm_source_counts,
    sync_c_crm_customers,
    sync_c_crm_fields,
    sync_c_crm_follow,
    sync_c_crm_leads,
    sync_c_crm_orders,
    verify_c_crm_migration,
)
from app.reconciliation.migrator import get_source_counts, run_auth_migration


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
