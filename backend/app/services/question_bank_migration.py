"""Deprecated question-bank migration shim.

The real sync implementation now lives in
`sync-service/app/reconciliation/question_bank_migrator.py`.
"""

from __future__ import annotations


def migrate_question_bank_data(*args, **kwargs):
    """Raise a migration routing error for old entrypoints."""
    raise RuntimeError("Question bank migration has moved to sync-service. Use sync-question-bank there.")
