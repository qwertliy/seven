def print_sync_plan() -> None:
    mappings = {
        "system_user": "unified_users",
        "role": "unified_roles",
        "menu": "unified_permissions",
        "dept": "unified_departments",
        "post": "unified_posts",
        "za_customer_info": "customers",
        "za_clue_basic_info": "leads",
        "za_enterprise_info": "enterprise_customers",
        "course_order": "contracts",
    }

    for source_table, target_table in mappings.items():
        print(f"{source_table} -> {target_table}")
