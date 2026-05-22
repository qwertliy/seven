from __future__ import annotations

import argparse
import json

from app.services.question_bank_migration import migrate_question_bank_data


def main() -> None:
    """Run the question bank migration script."""
    parser = argparse.ArgumentParser(description="Deprecated question bank migration entrypoint")
    parser.parse_args()
    result = migrate_question_bank_data()
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
