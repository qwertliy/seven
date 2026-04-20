from app.reconciliation.certificate_migrator import sync_certificate_dimensions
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
