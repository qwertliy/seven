"""merge education lifecycle exam and certificate receive migrations

Revision ID: 20260518_0057
Revises: 20260513_0042
Create Date: 2026-05-18
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260518_0057"
down_revision = "20260513_0042"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists in public schema."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _foreign_key_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one foreign key exists in public schema."""
    return fk_name in {fk["name"] for fk in sa.inspect(connection).get_foreign_keys(table_name, schema="public")}


def _permission_id_by_code(connection, code: str) -> int | None:
    """Fetch one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Apply consolidated lifecycle, exam arrangement, and certificate receive changes."""
    connection = op.get_bind()

    op.execute("CREATE INDEX IF NOT EXISTS ix_c_orders_teacher_id ON c_orders (teacher_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_c_orders_created_id ON c_orders (created_at, id)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_education_exam_scores_order_round_attempt "
        "ON education_exam_scores (order_id, round_no, attempt_no)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_student_material_submissions_order_review "
        "ON student_material_submissions (order_id, review_status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_c_orders_enrollment_created_id "
        "ON c_orders (enrollment_status, created_at, id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_education_exam_scores_order_pass "
        "ON education_exam_scores (order_id, pass_status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_education_exam_scores_order_latest "
        "ON education_exam_scores (order_id, round_no DESC, attempt_no DESC, id DESC)"
    )

    parent_id = _permission_id_by_code(connection, "education:exam-score:menu")
    existing_id = _permission_id_by_code(connection, "education:exam-score:update")
    payload = {
        "parent_id": parent_id,
        "code": "education:exam-score:update",
        "name": "编辑考试信息",
    }
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (parent_id, type, code, name, sort, status, is_deleted, created_by, updated_by)
                VALUES (:parent_id, 'BUTTON', :code, :name, 2, 'ACTIVE', FALSE, 1, 1)
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        payload["id"] = existing_id
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id, type = 'BUTTON', name = :name, sort = 2, status = 'ACTIVE', is_deleted = FALSE, updated_by = 1
                WHERE id = :id
                """
            ),
            payload,
        )
        permission_id = existing_id
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET sort = 3, updated_by = 1
            WHERE code = 'education:exam-score:sync' AND is_deleted = FALSE
            """
        )
    )
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if super_admin_role_id:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id)
                VALUES (:role_id, :permission_id)
                ON CONFLICT DO NOTHING
                """
            ),
            {"role_id": super_admin_role_id, "permission_id": permission_id},
        )

    op.execute(
        sa.text(
            """
            WITH latest_legacy AS (
                SELECT DISTINCT ON (order_id)
                    order_id,
                    COALESCE(NULLIF(raw_snapshot #>> '{row,zx_learn_pass}', ''), '2')::integer AS learn_pass,
                    COALESCE(NULLIF(raw_snapshot #>> '{row,zx_theory_pass}', ''), '2')::integer AS theory_pass
                FROM education_exam_scores
                WHERE order_id IS NOT NULL
                  AND raw_snapshot #>> '{row,zx_learn_pass}' IS NOT NULL
                  AND raw_snapshot #>> '{row,zx_theory_pass}' IS NOT NULL
                ORDER BY order_id, synced_at DESC NULLS LAST, id DESC
            ),
            derived AS (
                SELECT
                    order_id,
                    CASE
                        WHEN learn_pass = 1 AND theory_pass = 1 THEN 'PASSED'
                        WHEN learn_pass = 2 AND theory_pass = 2 THEN 'WAIT_EXAM'
                        WHEN learn_pass = 2 OR theory_pass = 2 THEN 'WAIT_EXAM'
                        WHEN learn_pass = 1 OR theory_pass = 1 THEN 'PARTIAL_FAILED'
                        ELSE 'FAILED'
                    END AS exam_status
                FROM latest_legacy
            )
            UPDATE c_orders o
            SET exam_status = derived.exam_status,
                updated_at = NOW(),
                updated_by = 1
            FROM derived
            WHERE o.id = derived.order_id
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE c_orders
            SET exam_status = 'WAIT_EXAM',
                updated_at = NOW(),
                updated_by = 1
            WHERE exam_status = 'SYNCED'
            """
        )
    )

    if not _column_exists(connection, "c_orders", "exam_next_action"):
        op.add_column(
            "c_orders",
            sa.Column("exam_next_action", sa.String(length=32), nullable=True, comment="考试下一步动作"),
        )
    op.execute("CREATE INDEX IF NOT EXISTS ix_c_orders_exam_next_action ON c_orders (exam_next_action)")
    op.execute("COMMENT ON COLUMN c_orders.exam_next_action IS '考试下一步动作'")

    arrangement_columns = [
        ("round_no", sa.Column("round_no", sa.Integer(), nullable=False, server_default="1")),
        ("payment_no", sa.Column("payment_no", sa.Integer(), nullable=False, server_default="1")),
        ("attempt_no", sa.Column("attempt_no", sa.Integer(), nullable=False, server_default="1")),
        ("makeup_type", sa.Column("makeup_type", sa.String(32), nullable=False, server_default="NORMAL")),
        ("registration_status", sa.Column("registration_status", sa.String(32), nullable=False, server_default="PENDING")),
        ("pre_registration_no", sa.Column("pre_registration_no", sa.String(100), nullable=True)),
        ("is_shortlisted", sa.Column("is_shortlisted", sa.Boolean(), nullable=False, server_default=sa.text("false"))),
        ("shortlisted_at", sa.Column("shortlisted_at", sa.DateTime(timezone=True), nullable=True)),
    ]
    for column_name, column in arrangement_columns:
        if not _column_exists(connection, "education_exam_arrangements", column_name):
            op.add_column("education_exam_arrangements", column)

    for index_name, columns_ in [
        ("ix_education_exam_arrangements_round_no", ["round_no"]),
        ("ix_education_exam_arrangements_payment_no", ["payment_no"]),
        ("ix_education_exam_arrangements_attempt_no", ["attempt_no"]),
        ("ix_education_exam_arrangements_makeup_type", ["makeup_type"]),
        ("ix_education_exam_arrangements_registration_status", ["registration_status"]),
        ("ix_education_exam_arrangements_pre_registration_no", ["pre_registration_no"]),
        ("ix_education_exam_arrangements_is_shortlisted", ["is_shortlisted"]),
        ("ix_education_exam_arrangements_order_round_attempt", ["order_id", "round_no", "payment_no", "attempt_no"]),
    ]:
        if not _index_exists(connection, "education_exam_arrangements", index_name):
            op.create_index(index_name, "education_exam_arrangements", columns_)

    op.execute("COMMENT ON COLUMN education_exam_arrangements.round_no IS '考试批次'")
    op.execute("COMMENT ON COLUMN education_exam_arrangements.payment_no IS '第几次缴费'")
    op.execute("COMMENT ON COLUMN education_exam_arrangements.attempt_no IS '批次内考试次数'")
    op.execute("COMMENT ON COLUMN education_exam_arrangements.makeup_type IS '考试类型'")
    op.execute("COMMENT ON COLUMN education_exam_arrangements.registration_status IS '报名提交状态'")
    op.execute("COMMENT ON COLUMN education_exam_arrangements.pre_registration_no IS '预报名编号'")
    op.execute("COMMENT ON COLUMN education_exam_arrangements.is_shortlisted IS '是否入围'")
    op.execute("COMMENT ON COLUMN education_exam_arrangements.shortlisted_at IS '入围时间'")

    if not _column_exists(connection, "education_exam_scores", "arrangement_id"):
        op.add_column(
            "education_exam_scores",
            sa.Column("arrangement_id", sa.Integer(), sa.ForeignKey("education_exam_arrangements.id"), nullable=True),
        )
    if not _index_exists(connection, "education_exam_scores", "ix_education_exam_scores_arrangement_id"):
        op.create_index("ix_education_exam_scores_arrangement_id", "education_exam_scores", ["arrangement_id"])
    op.execute("COMMENT ON COLUMN education_exam_scores.arrangement_id IS '考试安排ID'")

    if _index_exists(connection, "education_exam_arrangements", "ix_education_exam_arrangements_order_subject"):
        op.drop_index("ix_education_exam_arrangements_order_subject", table_name="education_exam_arrangements")
    if _index_exists(connection, "education_exam_arrangements", "ix_education_exam_arrangements_subject_type"):
        op.drop_index("ix_education_exam_arrangements_subject_type", table_name="education_exam_arrangements")
    if _index_exists(connection, "education_exam_arrangements", "ix_education_exam_arrangements_rule_subject_id"):
        op.drop_index("ix_education_exam_arrangements_rule_subject_id", table_name="education_exam_arrangements")
    if _foreign_key_exists(connection, "education_exam_arrangements", "education_exam_arrangements_rule_subject_id_fkey"):
        op.drop_constraint("education_exam_arrangements_rule_subject_id_fkey", "education_exam_arrangements", type_="foreignkey")
    for column_name in ["rule_subject_id", "subject_name", "subject_type"]:
        if _column_exists(connection, "education_exam_arrangements", column_name):
            op.drop_column("education_exam_arrangements", column_name)

    columns = [
        ("certificate_receiver_type", sa.Column("certificate_receiver_type", sa.String(32), nullable=True)),
        ("certificate_received_at", sa.Column("certificate_received_at", sa.String(64), nullable=True)),
        ("certificate_receive_file", sa.Column("certificate_receive_file", sa.JSON(), nullable=True)),
    ]
    for column_name, column in columns:
        if not _column_exists(connection, "c_orders", column_name):
            op.add_column("c_orders", column)
    if not _index_exists(connection, "c_orders", "ix_c_orders_certificate_status"):
        op.create_index("ix_c_orders_certificate_status", "c_orders", ["certificate_status"])
    if not _index_exists(connection, "c_orders", "ix_c_orders_certificate_receiver_type"):
        op.create_index("ix_c_orders_certificate_receiver_type", "c_orders", ["certificate_receiver_type"])
    op.execute("COMMENT ON COLUMN c_orders.certificate_receiver_type IS '证书领取人类型'")
    op.execute("COMMENT ON COLUMN c_orders.certificate_received_at IS '证书领取时间'")
    op.execute("COMMENT ON COLUMN c_orders.certificate_receive_file IS '证书委托领取文件'")
    apply_model_comments(Base.metadata)

    op.execute(
        sa.text(
            """
            WITH latest_key AS (
                SELECT DISTINCT ON (order_id)
                    order_id,
                    round_no,
                    payment_no,
                    attempt_no,
                    makeup_type
                FROM education_exam_scores
                WHERE order_id IS NOT NULL
                ORDER BY order_id, round_no DESC, payment_no DESC, attempt_no DESC
            ),
            latest_subjects AS (
                SELECT
                    es.order_id,
                    COUNT(*) AS subject_count,
                    COUNT(*) FILTER (WHERE es.pass_status = 'PASSED') AS passed_count,
                    COUNT(*) FILTER (WHERE es.pass_status IN ('FAILED', 'ABSENT')) AS failed_count,
                    COUNT(*) FILTER (WHERE es.pass_status = 'UNKNOWN') AS unknown_count,
                    MAX(lk.makeup_type) AS makeup_type
                FROM education_exam_scores es
                JOIN latest_key lk
                  ON lk.order_id = es.order_id
                 AND lk.round_no = es.round_no
                 AND lk.payment_no = es.payment_no
                 AND lk.attempt_no = es.attempt_no
                GROUP BY es.order_id
            ),
            legacy_final AS (
                SELECT DISTINCT ON (order_id)
                    order_id,
                    COALESCE(NULLIF(raw_snapshot #>> '{row,zx_learn_pass}', ''), '2')::integer AS learn_pass,
                    COALESCE(NULLIF(raw_snapshot #>> '{row,zx_theory_pass}', ''), '2')::integer AS theory_pass
                FROM education_exam_scores
                WHERE order_id IS NOT NULL
                  AND raw_snapshot #>> '{row,zx_learn_pass}' IS NOT NULL
                  AND raw_snapshot #>> '{row,zx_theory_pass}' IS NOT NULL
                ORDER BY order_id, synced_at DESC NULLS LAST, id DESC
            ),
            status_base AS (
                SELECT
                    o.id AS order_id,
                    CASE
                        WHEN lf.learn_pass = 1 AND lf.theory_pass = 1 THEN 'PASSED'
                        WHEN lf.learn_pass = 2 OR lf.theory_pass = 2 THEN 'WAIT_EXAM'
                        WHEN lf.learn_pass = 1 OR lf.theory_pass = 1 THEN 'PARTIAL_FAILED'
                        WHEN lf.learn_pass = 0 AND lf.theory_pass = 0 THEN 'FAILED'
                        WHEN ls.subject_count IS NULL THEN
                            CASE
                                WHEN o.exam_status IN ('PASSED', 'WAIT_EXAM', 'PARTIAL_FAILED', 'FAILED') THEN o.exam_status
                                WHEN o.exam_status IN ('SINGLE_PENDING_MAKEUP', 'SINGLE_FAILED', 'FAILED_PARTIAL') THEN 'PARTIAL_FAILED'
                                WHEN o.exam_status IN ('ALL_PENDING_MAKEUP', 'ALL_FAILED', 'FAILED_BOTH') THEN 'FAILED'
                                ELSE 'WAIT_EXAM'
                            END
                        WHEN ls.passed_count = ls.subject_count THEN 'PASSED'
                        WHEN ls.unknown_count > 0 THEN 'WAIT_EXAM'
                        WHEN ls.failed_count = ls.subject_count THEN 'FAILED'
                        WHEN ls.failed_count > 0 THEN 'PARTIAL_FAILED'
                        ELSE 'WAIT_EXAM'
                    END AS exam_status,
                    ls.subject_count,
                    ls.passed_count,
                    ls.failed_count,
                    ls.unknown_count,
                    COALESCE(ls.makeup_type, 'NORMAL') AS makeup_type,
                    lf.learn_pass,
                    lf.theory_pass
                FROM c_orders o
                LEFT JOIN latest_subjects ls ON ls.order_id = o.id
                LEFT JOIN legacy_final lf ON lf.order_id = o.id
                WHERE o.is_deleted = FALSE
            ),
            derived AS (
                SELECT
                    order_id,
                    exam_status,
                    CASE
                        WHEN learn_pass = 1 AND theory_pass = 1 THEN 'NONE'
                        WHEN learn_pass = 2 OR theory_pass = 2 THEN 'WAIT_RESULT'
                        WHEN subject_count IS NULL THEN
                            CASE
                                WHEN exam_status = 'PASSED' THEN 'NONE'
                                ELSE 'WAIT_RESULT'
                            END
                        WHEN passed_count = subject_count THEN 'NONE'
                        WHEN unknown_count > 0 THEN 'WAIT_RESULT'
                        WHEN exam_status = 'WAIT_EXAM' THEN 'WAIT_RESULT'
                        WHEN exam_status = 'FAILED' AND makeup_type = 'NORMAL' THEN 'FREE_RETAKE'
                        WHEN exam_status = 'FAILED' THEN 'REAPPLY'
                        WHEN (
                            COALESCE((CASE WHEN learn_pass = 0 THEN 1 ELSE 0 END), 0)
                            + COALESCE((CASE WHEN theory_pass = 0 THEN 1 ELSE 0 END), 0)
                        ) = 1 AND makeup_type IN ('NORMAL', 'FREE_RETAKE') THEN 'MAKEUP'
                        WHEN failed_count = 1 AND makeup_type IN ('NORMAL', 'FREE_RETAKE') THEN 'MAKEUP'
                        WHEN failed_count > 0 THEN 'REAPPLY'
                        ELSE 'WAIT_RESULT'
                    END AS exam_next_action
                FROM status_base
            )
            UPDATE c_orders o
            SET exam_status = derived.exam_status,
                exam_next_action = derived.exam_next_action,
                updated_at = NOW(),
                updated_by = 1
            FROM derived
            WHERE o.id = derived.order_id
            """
        )
    )

    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_c_orders_exam_status_created_id "
        "ON c_orders (exam_status, created_at DESC, id DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_c_orders_enrollment_exam_status_created_id "
        "ON c_orders (enrollment_status, exam_status, created_at DESC, id DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_c_orders_lifecycle_wait_exam_page "
        "ON c_orders (created_at DESC, id DESC, certificate_id) "
        "WHERE is_deleted = FALSE AND enrollment_status = 'APPROVED' AND exam_status = 'WAIT_EXAM'"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_c_orders_lifecycle_passed_page "
        "ON c_orders (created_at DESC, id DESC, certificate_id) "
        "WHERE is_deleted = FALSE AND exam_status = 'PASSED'"
    )


def downgrade() -> None:
    """Revert the consolidated migration as far as derived data allows."""
    connection = op.get_bind()
    op.execute("DROP INDEX IF EXISTS ix_c_orders_lifecycle_passed_page")
    op.execute("DROP INDEX IF EXISTS ix_c_orders_lifecycle_wait_exam_page")
    op.execute("DROP INDEX IF EXISTS ix_c_orders_enrollment_exam_status_created_id")
    op.execute("DROP INDEX IF EXISTS ix_c_orders_exam_status_created_id")
    if _index_exists(connection, "c_orders", "ix_c_orders_certificate_receiver_type"):
        op.drop_index("ix_c_orders_certificate_receiver_type", table_name="c_orders")
    if _index_exists(connection, "c_orders", "ix_c_orders_certificate_status"):
        op.drop_index("ix_c_orders_certificate_status", table_name="c_orders")
    for column_name in ["certificate_receive_file", "certificate_received_at", "certificate_receiver_type"]:
        if _column_exists(connection, "c_orders", column_name):
            op.drop_column("c_orders", column_name)

    if _index_exists(connection, "education_exam_scores", "ix_education_exam_scores_arrangement_id"):
        op.drop_index("ix_education_exam_scores_arrangement_id", table_name="education_exam_scores")
    if _column_exists(connection, "education_exam_scores", "arrangement_id"):
        op.drop_column("education_exam_scores", "arrangement_id")

    for index_name in [
        "ix_education_exam_arrangements_order_round_attempt",
        "ix_education_exam_arrangements_is_shortlisted",
        "ix_education_exam_arrangements_pre_registration_no",
        "ix_education_exam_arrangements_registration_status",
        "ix_education_exam_arrangements_makeup_type",
        "ix_education_exam_arrangements_attempt_no",
        "ix_education_exam_arrangements_payment_no",
        "ix_education_exam_arrangements_round_no",
    ]:
        if _index_exists(connection, "education_exam_arrangements", index_name):
            op.drop_index(index_name, table_name="education_exam_arrangements")
    for column_name in ["shortlisted_at", "is_shortlisted", "pre_registration_no", "registration_status", "makeup_type", "attempt_no", "payment_no", "round_no"]:
        if _column_exists(connection, "education_exam_arrangements", column_name):
            op.drop_column("education_exam_arrangements", column_name)

    if not _column_exists(connection, "education_exam_arrangements", "subject_type"):
        op.add_column("education_exam_arrangements", sa.Column("subject_type", sa.String(32), nullable=False, server_default="ARRANGEMENT"))
    if not _column_exists(connection, "education_exam_arrangements", "subject_name"):
        op.add_column("education_exam_arrangements", sa.Column("subject_name", sa.String(64), nullable=False, server_default="考试安排"))
    if not _column_exists(connection, "education_exam_arrangements", "rule_subject_id"):
        op.add_column("education_exam_arrangements", sa.Column("rule_subject_id", sa.Integer(), nullable=True))
        op.create_foreign_key(
            "education_exam_arrangements_rule_subject_id_fkey",
            "education_exam_arrangements",
            "education_exam_rule_subjects",
            ["rule_subject_id"],
            ["id"],
        )
    if not _index_exists(connection, "education_exam_arrangements", "ix_education_exam_arrangements_subject_type"):
        op.create_index("ix_education_exam_arrangements_subject_type", "education_exam_arrangements", ["subject_type"])
    if not _index_exists(connection, "education_exam_arrangements", "ix_education_exam_arrangements_rule_subject_id"):
        op.create_index("ix_education_exam_arrangements_rule_subject_id", "education_exam_arrangements", ["rule_subject_id"])
    if not _index_exists(connection, "education_exam_arrangements", "ix_education_exam_arrangements_order_subject"):
        op.create_index("ix_education_exam_arrangements_order_subject", "education_exam_arrangements", ["order_id", "subject_type"])

    op.execute("DROP INDEX IF EXISTS ix_c_orders_exam_next_action")
    if _column_exists(connection, "c_orders", "exam_next_action"):
        op.drop_column("c_orders", "exam_next_action")

    op.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET sort = 2, updated_by = 1
            WHERE code = 'education:exam-score:sync' AND is_deleted = FALSE
            """
        )
    )
    op.execute("UPDATE unified_permissions SET is_deleted = TRUE WHERE code = 'education:exam-score:update'")
