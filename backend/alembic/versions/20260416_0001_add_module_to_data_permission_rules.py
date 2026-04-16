from alembic import op
import sqlalchemy as sa

revision = "20260416_0001"
down_revision = "20260414_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "data_permission_rules",
        sa.Column("module", sa.String(length=128), nullable=False, server_default="*"),
    )
    op.alter_column("data_permission_rules", "module", server_default=None)

    op.create_unique_constraint(
        "uq_data_permission_rules_role_module",
        "data_permission_rules",
        ["role_id", "module"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_data_permission_rules_role_module",
        "data_permission_rules",
        type_="unique",
    )
    op.drop_column("data_permission_rules", "module")
