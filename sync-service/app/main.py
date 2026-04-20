import sys

from app.reconciliation.runner import (
    print_source_summary,
    print_sync_plan,
    run_auth_sync,
    run_certificate_dimension_sync,
)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if command == "plan":
        print_sync_plan()
    elif command == "summary":
        print_source_summary()
    elif command == "sync-auth":
        run_auth_sync()
    elif command == "sync-certificate-dimensions":
        run_certificate_dimension_sync()
    else:
        raise SystemExit(f"Unsupported command: {command}")
