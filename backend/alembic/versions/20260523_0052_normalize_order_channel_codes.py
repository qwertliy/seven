"""normalize order channel codes

Revision ID: 20260523_0052
Revises: 20260523_0051
Create Date: 2026-05-23
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260523_0052"
down_revision = "20260523_0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Normalize existing order channel codes to readable source-aware values."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE system_order_channels
            SET channel_code = 'QD' ||
                CASE channel_type
                    WHEN 'PRIVATE_ENTERPRISE' THEN 'PE'
                    WHEN 'STATE_OWNED_ENTERPRISE' THEN 'SOE'
                    WHEN 'SOCIAL_ORGANIZATION' THEN 'SO'
                    WHEN 'INDIVIDUAL' THEN 'IND'
                    WHEN 'B_CONTRACT' THEN 'BC'
                    WHEN 'SPECIAL' THEN 'SP'
                    ELSE 'GEN'
                END ||
                'L' || LPAD(legacy_id::text, 6, '0'),
                updated_by = COALESCE(updated_by, 1),
                updated_at = NOW()
            WHERE source_type = 'LEGACY_DITCH'
              AND legacy_id IS NOT NULL
              AND is_deleted = FALSE
              AND channel_code LIKE 'LEGACY_DITCH_%'
            """
        )
    )


def downgrade() -> None:
    """Restore legacy ditch channel codes to their original migration shape."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE system_order_channels
            SET channel_code = 'LEGACY_DITCH_' || legacy_id::text,
                updated_by = COALESCE(updated_by, 1),
                updated_at = NOW()
            WHERE source_type = 'LEGACY_DITCH'
              AND legacy_id IS NOT NULL
              AND is_deleted = FALSE
              AND channel_code ~ '^QD[A-Z]+L[0-9]{6}$'
            """
        )
    )
