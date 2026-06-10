from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.progress import ProgressReporter, sync_stage


SOURCE_TYPE = "JHSX"
DEFAULT_CATEGORY_NAME = "旧系统课程"
DEFAULT_OPERATOR_ID = 1
STUDY_BATCH_SIZE = 2000


@dataclass
class LegacyCourseLearningSummary:
    """Counters for one legacy course learning migration run."""

    source_courses: int = 0
    source_chapters: int = 0
    source_lessons: int = 0
    source_study_records: int = 0
    courses_upserted: int = 0
    courses_linked_certificates: int = 0
    courses_unmatched_certificates: int = 0
    chapters_upserted: int = 0
    lessons_upserted: int = 0
    study_records_upserted: int = 0
    unmatched_students: int = 0
    orphan_lessons: int = 0
    orphan_study_records: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)


def _fetchall(connection: Connection, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return query rows as dictionaries."""
    return [dict(row) for row in connection.execute(text(query), params or {}).mappings().all()]


def _scalar(connection: Connection, query: str, params: dict[str, Any] | None = None) -> int:
    """Return one integer scalar result."""
    return int(connection.execute(text(query), params or {}).scalar_one() or 0)


def _safe_int(value: Any | None, default: int = 0) -> int:
    """Convert one value into int with fallback."""
    try:
        if value in (None, ""):
            return default
        return int(float(str(value)))
    except (TypeError, ValueError):
        return default


def _clean_text(value: Any | None) -> str | None:
    """Trim one nullable text value."""
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


def _parse_json(value: Any | None) -> Any | None:
    """Parse JSON-like text while preserving unparseable payloads."""
    if value in (None, ""):
        return None
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(str(value))
    except json.JSONDecodeError:
        return {"raw": str(value)}


def _json_param(value: Any | None) -> str | None:
    """Serialize a value for PostgreSQL JSON columns."""
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, default=str)


def _legacy_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    """Return a JSON-safe source row snapshot."""
    return {key: (value.isoformat() if isinstance(value, datetime) else value) for key, value in row.items()}


def _course_code(legacy_id: int) -> str:
    """Build a deterministic readable course code for legacy courses."""
    return f"KCSX{legacy_id:06d}"


def _category_code(legacy_id: int = 1) -> str:
    """Build a deterministic readable category code for legacy courses."""
    return f"FLSX{legacy_id:06d}"


def _legacy_course_kind(value: Any | None) -> str:
    """Convert legacy product course type into a readable code."""
    return "PRACTICE" if _safe_int(value) == 2 else "THEORY"


def _course_status(value: Any | None) -> str:
    """Convert legacy course status into new course status."""
    return "ON_SHELF" if _safe_int(value) == 1 else "OFF_SHELF"


def _active_status(value: Any | None) -> str:
    """Convert legacy active status into common active status."""
    return "ACTIVE" if _safe_int(value) == 1 else "DISABLED"


def _duration_seconds(video_info: Any | None) -> int:
    """Return duration seconds from parsed legacy video info."""
    if isinstance(video_info, dict):
        return _safe_int(video_info.get("time"))
    return 0


def _duration_minutes(duration_seconds: int) -> int:
    """Convert seconds into rounded-up minutes."""
    if duration_seconds <= 0:
        return 0
    return max(1, int((duration_seconds + 59) // 60))


def _ensure_columns(target: Connection) -> None:
    """Ensure target schema exists when Alembic has not been applied yet."""
    statements = [
        "ALTER TABLE education_courses ADD COLUMN IF NOT EXISTS certificate_id INTEGER",
        "ALTER TABLE education_courses ADD COLUMN IF NOT EXISTS legacy_product_course_id INTEGER",
        "ALTER TABLE education_courses ADD COLUMN IF NOT EXISTS legacy_word_class_id INTEGER",
        "ALTER TABLE education_courses ADD COLUMN IF NOT EXISTS legacy_card_level_class_id INTEGER",
        "ALTER TABLE education_courses ADD COLUMN IF NOT EXISTS legacy_word_direction_class_id INTEGER",
        "ALTER TABLE education_courses ADD COLUMN IF NOT EXISTS legacy_course_kind VARCHAR(32)",
        "ALTER TABLE education_courses ADD COLUMN IF NOT EXISTS cover_url VARCHAR(500)",
        "ALTER TABLE education_courses ADD COLUMN IF NOT EXISTS source_type VARCHAR(32)",
        "ALTER TABLE education_courses ADD COLUMN IF NOT EXISTS source_payload JSONB",
        "ALTER TABLE education_course_chapters ADD COLUMN IF NOT EXISTS legacy_video_chapter_id INTEGER",
        "ALTER TABLE education_course_chapters ADD COLUMN IF NOT EXISTS description TEXT",
        "ALTER TABLE education_course_chapters ADD COLUMN IF NOT EXISTS source_type VARCHAR(32)",
        "ALTER TABLE education_course_chapters ADD COLUMN IF NOT EXISTS source_payload JSONB",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS legacy_video_article_id INTEGER",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS cover_url VARCHAR(500)",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS content TEXT",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS duration_seconds INTEGER",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS video_info JSONB",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS attachments JSONB",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS read_number INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS play_number INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS legacy_watch_count INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS source_type VARCHAR(32)",
        "ALTER TABLE education_course_lessons ADD COLUMN IF NOT EXISTS source_payload JSONB",
        """
        CREATE TABLE IF NOT EXISTS education_course_study_records (
            id SERIAL PRIMARY KEY,
            legacy_study_record_id INTEGER,
            legacy_student_id INTEGER,
            legacy_user_id INTEGER,
            student_id INTEGER REFERENCES students(id),
            course_id INTEGER NOT NULL REFERENCES education_courses(id),
            chapter_id INTEGER NOT NULL REFERENCES education_course_chapters(id),
            lesson_id INTEGER NOT NULL REFERENCES education_course_lessons(id),
            max_progress_seconds INTEGER NOT NULL DEFAULT 0,
            progress_seconds INTEGER NOT NULL DEFAULT 0,
            study_time_seconds INTEGER NOT NULL DEFAULT 0,
            study_num INTEGER NOT NULL DEFAULT 0,
            add_study_num INTEGER NOT NULL DEFAULT 0,
            allow_num INTEGER,
            watch_count INTEGER NOT NULL DEFAULT 0,
            is_complete_watch BOOLEAN NOT NULL DEFAULT FALSE,
            last_studied_at TIMESTAMPTZ,
            source_type VARCHAR(32) NOT NULL DEFAULT 'JHSX',
            source_payload JSONB,
            is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
            created_by INTEGER,
            updated_by INTEGER,
            remark TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_education_course_study_records_source_legacy ON education_course_study_records (source_type, legacy_study_record_id)",
        "CREATE INDEX IF NOT EXISTS ix_education_courses_certificate_id ON education_courses (certificate_id)",
        "CREATE INDEX IF NOT EXISTS ix_education_course_study_records_student_id ON education_course_study_records (student_id)",
        "CREATE INDEX IF NOT EXISTS ix_education_course_study_records_course_id ON education_course_study_records (course_id)",
        "CREATE INDEX IF NOT EXISTS ix_education_course_study_records_lesson_id ON education_course_study_records (lesson_id)",
        "CREATE INDEX IF NOT EXISTS ix_education_course_study_records_last_studied_at ON education_course_study_records (last_studied_at)",
    ]
    for statement in statements:
        target.execute(text(statement))
    _ensure_course_certificate_foreign_key(target)
    _apply_database_comments(target)
    _ensure_permissions(target)


def _ensure_course_certificate_foreign_key(target: Connection) -> None:
    """Ensure the direct course-certificate foreign key exists."""
    target.execute(
        text(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname = 'fk_education_courses_certificate_id'
                      AND conrelid = 'education_courses'::regclass
                ) THEN
                    ALTER TABLE education_courses
                    ADD CONSTRAINT fk_education_courses_certificate_id
                    FOREIGN KEY (certificate_id) REFERENCES certificates(id);
                END IF;
            END $$;
            """
        )
    )


def _apply_database_comments(target: Connection) -> None:
    """Apply Chinese comments for legacy course learning migration objects."""
    table_comments = {
        "education_course_study_records": "课程学习记录表",
    }
    column_comments = {
        ("education_courses", "certificate_id"): "证书ID",
        ("education_courses", "legacy_product_course_id"): "老系统课程ID",
        ("education_courses", "legacy_word_class_id"): "老系统工种ID",
        ("education_courses", "legacy_card_level_class_id"): "老系统等级ID",
        ("education_courses", "legacy_word_direction_class_id"): "老系统方向ID",
        ("education_courses", "legacy_course_kind"): "老系统课程类型",
        ("education_courses", "cover_url"): "课程封面地址",
        ("education_courses", "source_type"): "数据来源类型",
        ("education_courses", "source_payload"): "来源数据快照",
        ("education_course_chapters", "legacy_video_chapter_id"): "老系统视频章节ID",
        ("education_course_chapters", "description"): "章节描述",
        ("education_course_chapters", "source_type"): "数据来源类型",
        ("education_course_chapters", "source_payload"): "来源数据快照",
        ("education_course_lessons", "legacy_video_article_id"): "老系统视频课时ID",
        ("education_course_lessons", "cover_url"): "课时封面地址",
        ("education_course_lessons", "content"): "课时正文",
        ("education_course_lessons", "duration_seconds"): "时长秒数",
        ("education_course_lessons", "video_info"): "视频信息",
        ("education_course_lessons", "attachments"): "附件资料",
        ("education_course_lessons", "read_number"): "阅读人数",
        ("education_course_lessons", "play_number"): "播放次数",
        ("education_course_lessons", "legacy_watch_count"): "老系统观看次数",
        ("education_course_lessons", "source_type"): "数据来源类型",
        ("education_course_lessons", "source_payload"): "来源数据快照",
        ("education_course_study_records", "legacy_study_record_id"): "老系统学习记录ID",
        ("education_course_study_records", "legacy_student_id"): "老系统学员ID",
        ("education_course_study_records", "legacy_user_id"): "老系统用户ID",
        ("education_course_study_records", "student_id"): "学员ID",
        ("education_course_study_records", "course_id"): "课程ID",
        ("education_course_study_records", "chapter_id"): "课程章节ID",
        ("education_course_study_records", "lesson_id"): "课程课时ID",
        ("education_course_study_records", "max_progress_seconds"): "最大观看进度秒数",
        ("education_course_study_records", "progress_seconds"): "当前观看进度秒数",
        ("education_course_study_records", "study_time_seconds"): "学习总时长秒数",
        ("education_course_study_records", "study_num"): "完整复看次数",
        ("education_course_study_records", "add_study_num"): "后台增加学习次数",
        ("education_course_study_records", "allow_num"): "允许学习次数",
        ("education_course_study_records", "watch_count"): "可观看次数",
        ("education_course_study_records", "is_complete_watch"): "是否完整观看",
        ("education_course_study_records", "last_studied_at"): "最后学习时间",
        ("education_course_study_records", "source_type"): "数据来源类型",
        ("education_course_study_records", "source_payload"): "来源数据快照",
        ("education_course_study_records", "is_deleted"): "是否删除",
        ("education_course_study_records", "created_by"): "创建人ID",
        ("education_course_study_records", "updated_by"): "更新人ID",
        ("education_course_study_records", "remark"): "备注",
        ("education_course_study_records", "id"): "主键ID",
        ("education_course_study_records", "created_at"): "创建时间",
        ("education_course_study_records", "updated_at"): "更新时间",
    }
    for table_name, comment in table_comments.items():
        target.exec_driver_sql(f"COMMENT ON TABLE {table_name} IS {_sql_literal(comment)}")
    for (table_name, column_name), comment in column_comments.items():
        target.exec_driver_sql(f"COMMENT ON COLUMN {table_name}.{column_name} IS {_sql_literal(comment)}")


def _sql_literal(value: str) -> str:
    """Return one safely quoted SQL string literal for static comment DDL."""
    return "'" + value.replace("'", "''") + "'"


def _ensure_permissions(target: Connection) -> None:
    """Ensure learning-record permissions exist when Alembic cannot run."""
    parent_id = target.execute(
        text("SELECT id FROM unified_permissions WHERE code = 'education:student:menu' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if parent_id is None:
        return
    role_id = target.execute(
        text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    rows = [
        ("education:course-study-record:menu", "学习记录", 13),
        ("education:course-study-record:export", "导出学习记录", 14),
        ("education:course-study-record:update", "修正学习记录", 15),
    ]
    for code, name, sort in rows:
        permission_id = target.execute(
            text(
                """
                INSERT INTO unified_permissions (
                    code, name, type, parent_id, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (:code, :name, 'BUTTON', :parent_id, :sort, 'ACTIVE', FALSE, :operator_id, :operator_id)
                ON CONFLICT (code) DO UPDATE SET
                    name = EXCLUDED.name,
                    type = EXCLUDED.type,
                    parent_id = EXCLUDED.parent_id,
                    sort = EXCLUDED.sort,
                    status = 'ACTIVE',
                    is_deleted = FALSE,
                    updated_by = :operator_id
                RETURNING id
                """
            ),
            {"code": code, "name": name, "parent_id": parent_id, "sort": sort, "operator_id": DEFAULT_OPERATOR_ID},
        ).scalar_one()
        if role_id is not None:
            target.execute(
                text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    VALUES (:role_id, :permission_id, :operator_id)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": role_id, "permission_id": permission_id, "operator_id": DEFAULT_OPERATOR_ID},
            )


def _ensure_legacy_category(target: Connection) -> int:
    """Ensure the fallback legacy course category exists."""
    existing = target.execute(
        text(
            """
            SELECT id FROM education_course_categories
            WHERE category_name = :name AND is_deleted = FALSE
            ORDER BY id
            LIMIT 1
            """
        ),
        {"name": DEFAULT_CATEGORY_NAME},
    ).scalar_one_or_none()
    if existing is not None:
        return int(existing)
    category_id = int(
        target.execute(
            text(
                """
                INSERT INTO education_course_categories (
                    category_code, category_name, parent_id, icon_key, sort, status, is_deleted, created_by, updated_by, remark
                )
                VALUES (:code, :name, NULL, 'fire', 999, 'ACTIVE', FALSE, :operator_id, :operator_id, '旧系统课程迁移自动创建')
                RETURNING id
                """
            ),
            {"code": _category_code(), "name": DEFAULT_CATEGORY_NAME, "operator_id": DEFAULT_OPERATOR_ID},
        ).scalar_one()
    )
    return category_id


def get_legacy_course_learning_source_counts() -> LegacyCourseLearningSummary:
    """Return source counts for legacy course learning migration."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    with source_engine.connect() as source:
        return LegacyCourseLearningSummary(
            source_courses=_scalar(source, "SELECT COUNT(*) FROM product_courses WHERE deleted = 0"),
            source_chapters=_scalar(source, "SELECT COUNT(*) FROM video_chapters WHERE deleted = 0"),
            source_lessons=_scalar(source, "SELECT COUNT(*) FROM video_articles WHERE deleted = 0"),
            source_study_records=_scalar(source, "SELECT COUNT(*) FROM video_article_study_records WHERE deleted = 0"),
        )


def verify_legacy_course_learning_migration() -> dict[str, Any]:
    """Return source and target counts for legacy course learning migration."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with source_engine.connect() as source, target_engine.connect() as target:
        return {
            "source": {
                "courses": _scalar(source, "SELECT COUNT(*) FROM product_courses WHERE deleted = 0"),
                "chapters": _scalar(source, "SELECT COUNT(*) FROM video_chapters WHERE deleted = 0"),
                "lessons": _scalar(source, "SELECT COUNT(*) FROM video_articles WHERE deleted = 0"),
                "studyRecords": _scalar(source, "SELECT COUNT(*) FROM video_article_study_records WHERE deleted = 0"),
            },
            "target": {
                "courses": _scalar(target, "SELECT COUNT(*) FROM education_courses WHERE source_type = 'JHSX' AND is_deleted = FALSE"),
                "coursesWithCertificate": _scalar(target, "SELECT COUNT(*) FROM education_courses WHERE source_type = 'JHSX' AND certificate_id IS NOT NULL AND is_deleted = FALSE"),
                "coursesWithoutCertificate": _scalar(target, "SELECT COUNT(*) FROM education_courses WHERE source_type = 'JHSX' AND certificate_id IS NULL AND is_deleted = FALSE"),
                "chapters": _scalar(target, "SELECT COUNT(*) FROM education_course_chapters WHERE source_type = 'JHSX' AND is_deleted = FALSE"),
                "lessons": _scalar(target, "SELECT COUNT(*) FROM education_course_lessons WHERE source_type = 'JHSX' AND is_deleted = FALSE"),
                "studyRecords": _scalar(target, "SELECT COUNT(*) FROM education_course_study_records WHERE source_type = 'JHSX' AND is_deleted = FALSE"),
                "unmatchedStudents": _scalar(target, "SELECT COUNT(*) FROM education_course_study_records WHERE source_type = 'JHSX' AND student_id IS NULL AND is_deleted = FALSE"),
            },
        }


def sync_legacy_course_learning_data(
    *,
    dry_run: bool = False,
    sample_limit: int | None = None,
    sync_resources_only: bool = False,
    sync_study_only: bool = False,
) -> LegacyCourseLearningSummary:
    """Sync legacy courses, lessons and study records into the new system."""
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = LegacyCourseLearningSummary()
    with source_engine.connect() as source, target_engine.begin() as target:
        with sync_stage("legacy course schema setup"):
            if not dry_run:
                _ensure_columns(target)
            category_id = _ensure_legacy_category(target) if not dry_run else 0

        limit_sql = " LIMIT :limit" if sample_limit is not None else ""
        params = {"limit": sample_limit} if sample_limit is not None else {}

        if not sync_study_only:
            course_rows = _fetchall(source, f"SELECT * FROM product_courses WHERE deleted = 0 ORDER BY id{limit_sql}", params)
            summary.source_courses = len(course_rows)
            progress = ProgressReporter("legacy courses", len(course_rows))
            course_map: dict[int, int] = {}
            for row in course_rows:
                if not dry_run:
                    course_id, certificate_id = _upsert_course(target, row, category_id)
                    course_map[int(row["id"])] = course_id
                    summary.courses_upserted += 1
                    if certificate_id is None:
                        summary.courses_unmatched_certificates += 1
                    else:
                        summary.courses_linked_certificates += 1
                progress.advance()
            progress.finish()
            if dry_run:
                course_map = {int(row["id"]): 0 for row in course_rows}

            chapter_rows = _fetchall(source, f"SELECT * FROM video_chapters WHERE deleted = 0 ORDER BY id{limit_sql}", params)
            summary.source_chapters = len(chapter_rows)
            if not course_map:
                course_map = _target_course_map(target)
            progress = ProgressReporter("legacy course chapters", len(chapter_rows))
            chapter_map: dict[int, int] = {}
            for row in chapter_rows:
                course_id = course_map.get(int(row["course_id"]))
                if course_id is None:
                    summary.errors.append({"type": "MISSING_COURSE", "legacyChapterId": row["id"], "legacyCourseId": row["course_id"]})
                    progress.advance()
                    continue
                if not dry_run:
                    chapter_id = _upsert_chapter(target, row, course_id)
                    chapter_map[int(row["id"])] = {"chapter_id": chapter_id, "course_id": course_id}
                    summary.chapters_upserted += 1
                progress.advance()
            progress.finish()
            if dry_run:
                chapter_map = {int(row["id"]): {"chapter_id": 0, "course_id": 0} for row in chapter_rows}

            lesson_rows = _fetchall(source, f"SELECT * FROM video_articles WHERE deleted = 0 ORDER BY id{limit_sql}", params)
            summary.source_lessons = len(lesson_rows)
            if not chapter_map:
                chapter_map = _target_chapter_map(target)
            progress = ProgressReporter("legacy course lessons", len(lesson_rows))
            for row in lesson_rows:
                chapter_payload = chapter_map.get(int(row["chapter_id"]))
                if chapter_payload is None:
                    summary.orphan_lessons += 1
                    summary.errors.append({"type": "MISSING_CHAPTER", "legacyArticleId": row["id"], "legacyChapterId": row["chapter_id"]})
                    progress.advance()
                    continue
                if not dry_run:
                    _upsert_lesson(target, row, chapter_payload)
                    summary.lessons_upserted += 1
                progress.advance()
            progress.finish()

        if not sync_resources_only:
            study_rows = _fetchall(source, f"SELECT * FROM video_article_study_records WHERE deleted = 0 ORDER BY id{limit_sql}", params)
            summary.source_study_records = len(study_rows)
            if dry_run:
                lesson_rows = _fetchall(source, "SELECT id FROM video_articles WHERE deleted = 0")
                lesson_map = {int(row["id"]): {"lesson_id": 0, "course_id": 0, "chapter_id": 0} for row in lesson_rows}
            else:
                lesson_map = _target_lesson_map(target)
            legacy_student_map = _legacy_student_identity_map(source)
            target_phone_map, target_id_card_map = _target_student_identity_maps(target)
            progress = ProgressReporter("legacy course study records", len(study_rows))
            batch_payloads: list[dict[str, Any]] = []
            for row in study_rows:
                lesson_payload = lesson_map.get(int(row["article_id"]))
                if lesson_payload is None:
                    summary.orphan_study_records += 1
                    summary.errors.append({"type": "MISSING_LESSON", "legacyStudyRecordId": row["id"], "legacyArticleId": row["article_id"]})
                    progress.advance()
                    continue
                student_id = _match_target_student_id(
                    int(row["student_id"]),
                    legacy_student_map,
                    target_phone_map,
                    target_id_card_map,
                )
                if student_id is None:
                    summary.unmatched_students += 1
                if not dry_run:
                    batch_payloads.append(_study_record_payload(row, lesson_payload, student_id))
                    if len(batch_payloads) >= STUDY_BATCH_SIZE:
                        _upsert_study_record_batch(target, batch_payloads)
                        summary.study_records_upserted += len(batch_payloads)
                        batch_payloads = []
                progress.advance()
            if batch_payloads:
                _upsert_study_record_batch(target, batch_payloads)
                summary.study_records_upserted += len(batch_payloads)
            progress.finish()

        if not dry_run:
            _refresh_course_counts(target)
    return summary


def _target_course_map(target: Connection) -> dict[int, int]:
    """Return legacy course id to target course id map."""
    rows = _fetchall(target, "SELECT id, legacy_product_course_id FROM education_courses WHERE source_type = 'JHSX'")
    return {int(row["legacy_product_course_id"]): int(row["id"]) for row in rows if row["legacy_product_course_id"] is not None}


def _target_chapter_map(target: Connection) -> dict[int, dict[str, int]]:
    """Return legacy chapter id to target chapter payload map."""
    rows = _fetchall(target, "SELECT id, course_id, legacy_video_chapter_id FROM education_course_chapters WHERE source_type = 'JHSX'")
    return {
        int(row["legacy_video_chapter_id"]): {"chapter_id": int(row["id"]), "course_id": int(row["course_id"])}
        for row in rows
        if row["legacy_video_chapter_id"] is not None
    }


def _target_lesson_map(target: Connection) -> dict[int, dict[str, int]]:
    """Return legacy article id to target lesson payload map."""
    rows = _fetchall(
        target,
        """
        SELECT id, course_id, chapter_id, legacy_video_article_id, duration_seconds
        FROM education_course_lessons
        WHERE source_type = 'JHSX'
        """,
    )
    return {
        int(row["legacy_video_article_id"]): {
            "lesson_id": int(row["id"]),
            "course_id": int(row["course_id"]),
            "chapter_id": int(row["chapter_id"]),
            "duration_seconds": int(row["duration_seconds"] or 0),
        }
        for row in rows
        if row["legacy_video_article_id"] is not None
    }


def _normalize_digits(value: Any | None) -> str:
    """Return only digits from one nullable value."""
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _normalize_id_card(value: Any | None) -> str:
    """Normalize one nullable ID card value for matching."""
    return str(value or "").strip().upper()


def _legacy_student_identity_map(source: Connection) -> dict[int, dict[str, str]]:
    """Return JH-SX legacy student identities keyed by source student id."""
    rows = _fetchall(
        source,
        """
        SELECT id, tel, id_card
        FROM students
        WHERE deleted = 0
        """,
    )
    return {
        int(row["id"]): {
            "phone": _normalize_digits(row.get("tel")),
            "idCard": _normalize_id_card(row.get("id_card")),
        }
        for row in rows
    }


def _target_student_identity_maps(target: Connection) -> tuple[dict[str, int], dict[str, int]]:
    """Return target student identity maps by unique phone and unique ID card."""
    rows = _fetchall(
        target,
        """
        SELECT id, phone, id_card_no
        FROM students
        WHERE is_deleted = FALSE
        """,
    )
    phone_counts: dict[str, int] = {}
    phone_values: dict[str, int] = {}
    id_card_counts: dict[str, int] = {}
    id_card_values: dict[str, int] = {}
    for row in rows:
        phone = _normalize_digits(row.get("phone"))
        if phone:
            phone_counts[phone] = phone_counts.get(phone, 0) + 1
            phone_values[phone] = int(row["id"])
        id_card = _normalize_id_card(row.get("id_card_no"))
        if id_card:
            id_card_counts[id_card] = id_card_counts.get(id_card, 0) + 1
            id_card_values[id_card] = int(row["id"])
    return (
        {phone: value for phone, value in phone_values.items() if phone_counts.get(phone) == 1},
        {id_card: value for id_card, value in id_card_values.items() if id_card_counts.get(id_card) == 1},
    )


def _match_target_student_id(
    legacy_student_id: int,
    legacy_student_map: dict[int, dict[str, str]],
    target_phone_map: dict[str, int],
    target_id_card_map: dict[str, int],
) -> int | None:
    """Match one JH-SX legacy student to a target student by source identity."""
    legacy_student = legacy_student_map.get(legacy_student_id)
    if legacy_student is None:
        return None
    phone = legacy_student.get("phone")
    if phone and phone in target_phone_map:
        return target_phone_map[phone]
    id_card = legacy_student.get("idCard")
    if id_card and id_card in target_id_card_map:
        return target_id_card_map[id_card]
    return None


def _match_certificate_id(target: Connection, row: dict[str, Any]) -> int | None:
    """Match one target certificate by legacy work type, level and direction ids."""
    legacy_work_type_id = row.get("word_class_id")
    if legacy_work_type_id in (None, ""):
        return None
    legacy_level_id = row.get("card_level_class_id")
    legacy_direction_id = row.get("word_direction_class_id")
    return target.execute(
        text(
            """
            SELECT c.id
            FROM certificates c
            JOIN work_types wt ON wt.id = c.work_type_id
            LEFT JOIN work_levels wl ON wl.id = c.work_level_id
            LEFT JOIN work_directions wd ON wd.id = c.work_direction_id
            WHERE c.is_deleted = FALSE
              AND c.status = 'ACTIVE'
              AND wt.is_deleted = FALSE
              AND wt.legacy_id = :legacy_work_type_id
              AND (
                  (:legacy_level_id IS NULL AND c.work_level_id IS NULL)
                  OR wl.legacy_id = :legacy_level_id
              )
              AND (
                  (:legacy_direction_id IS NULL AND c.work_direction_id IS NULL)
                  OR wd.legacy_id = :legacy_direction_id
              )
            ORDER BY
              CASE WHEN c.status = 'ACTIVE' THEN 0 ELSE 1 END,
              c.id ASC
            LIMIT 1
            """
        ),
        {
            "legacy_work_type_id": _safe_int(legacy_work_type_id),
            "legacy_level_id": _safe_int(legacy_level_id) if legacy_level_id not in (None, "") else None,
            "legacy_direction_id": _safe_int(legacy_direction_id) if legacy_direction_id not in (None, "") else None,
        },
    ).scalar_one_or_none()


def _upsert_course(target: Connection, row: dict[str, Any], category_id: int) -> tuple[int, int | None]:
    """Create or update one legacy course."""
    legacy_id = int(row["id"])
    certificate_id = _match_certificate_id(target, row)
    payload = {
        "legacy_id": legacy_id,
        "certificate_id": certificate_id,
        "course_code": _course_code(legacy_id),
        "course_name": _clean_text(row.get("name")) or f"旧系统课程{legacy_id}",
        "category_id": category_id,
        "category_name": DEFAULT_CATEGORY_NAME,
        "course_type": "RECORDED",
        "legacy_course_kind": _legacy_course_kind(row.get("type")),
        "cover_url": _clean_text(row.get("cover")),
        "course_intro": _clean_text(row.get("description")),
        "status": _course_status(row.get("status")),
        "legacy_word_class_id": row.get("word_class_id"),
        "legacy_card_level_class_id": row.get("card_level_class_id"),
        "legacy_word_direction_class_id": row.get("word_direction_class_id"),
        "source_payload": _json_param(_legacy_snapshot(row)),
        "created_at": row.get("create_time"),
        "updated_at": row.get("update_time"),
        "operator_id": DEFAULT_OPERATOR_ID,
    }
    course_id = int(
        target.execute(
            text(
                """
                INSERT INTO education_courses (
                    course_code, course_name, category_name, category_id, certificate_id, course_type, price, course_intro,
                    legacy_product_course_id, legacy_word_class_id, legacy_card_level_class_id, legacy_word_direction_class_id,
                    legacy_course_kind, cover_url, source_type, source_payload, lesson_count, student_count, teacher_name,
                    status, is_trial, is_deleted, created_by, updated_by, remark, created_at, updated_at
                )
                VALUES (
                    :course_code, :course_name, :category_name, :category_id, :certificate_id, :course_type, 0, :course_intro,
                    :legacy_id, :legacy_word_class_id, :legacy_card_level_class_id, :legacy_word_direction_class_id,
                    :legacy_course_kind, :cover_url, 'JHSX', CAST(:source_payload AS JSONB), 0, 0, NULL,
                    :status, FALSE, FALSE, :operator_id, :operator_id, '旧系统课程迁移', :created_at, :updated_at
                )
                ON CONFLICT (course_code) DO UPDATE SET
                    course_name = EXCLUDED.course_name,
                    category_name = EXCLUDED.category_name,
                    category_id = EXCLUDED.category_id,
                    certificate_id = EXCLUDED.certificate_id,
                    course_intro = EXCLUDED.course_intro,
                    legacy_product_course_id = EXCLUDED.legacy_product_course_id,
                    legacy_word_class_id = EXCLUDED.legacy_word_class_id,
                    legacy_card_level_class_id = EXCLUDED.legacy_card_level_class_id,
                    legacy_word_direction_class_id = EXCLUDED.legacy_word_direction_class_id,
                    legacy_course_kind = EXCLUDED.legacy_course_kind,
                    cover_url = EXCLUDED.cover_url,
                    source_type = EXCLUDED.source_type,
                    source_payload = EXCLUDED.source_payload,
                    status = EXCLUDED.status,
                    is_deleted = FALSE,
                    updated_by = :operator_id,
                    updated_at = EXCLUDED.updated_at
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    )
    return course_id, certificate_id


def _upsert_chapter(target: Connection, row: dict[str, Any], course_id: int) -> int:
    """Create or update one legacy course chapter."""
    legacy_id = int(row["id"])
    existing_id = target.execute(
        text(
            """
            SELECT id FROM education_course_chapters
            WHERE source_type = 'JHSX' AND legacy_video_chapter_id = :legacy_id
            LIMIT 1
            """
        ),
        {"legacy_id": legacy_id},
    ).scalar_one_or_none()
    chapter_name = _clean_text(row.get("name")) or f"旧系统章节{legacy_id}"
    if _name_exists(
        target,
        "education_course_chapters",
        "chapter_name",
        chapter_name,
        course_id=course_id,
        exclude_id=existing_id,
    ):
        chapter_name = f"{chapter_name}旧ID{legacy_id}"
    payload = {
        "course_id": course_id,
        "legacy_id": legacy_id,
        "id": existing_id,
        "chapter_name": chapter_name,
        "description": _clean_text(row.get("description")),
        "status": _active_status(row.get("status")),
        "source_payload": _json_param(_legacy_snapshot(row)),
        "sort": legacy_id,
        "created_at": row.get("create_time"),
        "updated_at": row.get("update_time"),
        "operator_id": DEFAULT_OPERATOR_ID,
    }
    chapter_id = int(
        target.execute(
            text(
                """
                INSERT INTO education_course_chapters (
                    course_id, chapter_name, legacy_video_chapter_id, description, source_type, source_payload,
                    sort, status, is_deleted, created_by, updated_by, remark, created_at, updated_at
                )
                VALUES (
                    :course_id, :chapter_name, :legacy_id, :description, 'JHSX', CAST(:source_payload AS JSONB),
                    :sort, :status, FALSE, :operator_id, :operator_id, '旧系统章节迁移', :created_at, :updated_at
                )
                ON CONFLICT (course_id, chapter_name) DO UPDATE SET
                    legacy_video_chapter_id = EXCLUDED.legacy_video_chapter_id,
                    description = EXCLUDED.description,
                    source_type = EXCLUDED.source_type,
                    source_payload = EXCLUDED.source_payload,
                    sort = EXCLUDED.sort,
                    status = EXCLUDED.status,
                    is_deleted = FALSE,
                    updated_by = :operator_id,
                    updated_at = EXCLUDED.updated_at
                RETURNING id
                """
                if existing_id is None
                else """
                UPDATE education_course_chapters
                SET course_id = :course_id,
                    chapter_name = :chapter_name,
                    legacy_video_chapter_id = :legacy_id,
                    description = :description,
                    source_type = 'JHSX',
                    source_payload = CAST(:source_payload AS JSONB),
                    sort = :sort,
                    status = :status,
                    is_deleted = FALSE,
                    updated_by = :operator_id,
                    updated_at = :updated_at
                WHERE id = :id
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    )
    return chapter_id


def _upsert_lesson(target: Connection, row: dict[str, Any], chapter_payload: dict[str, int]) -> int:
    """Create or update one legacy course lesson."""
    legacy_id = int(row["id"])
    existing_id = target.execute(
        text(
            """
            SELECT id FROM education_course_lessons
            WHERE source_type = 'JHSX' AND legacy_video_article_id = :legacy_id
            LIMIT 1
            """
        ),
        {"legacy_id": legacy_id},
    ).scalar_one_or_none()
    video_info = _parse_json(row.get("video_info"))
    duration_seconds = _duration_seconds(video_info)
    lesson_title = _clean_text(row.get("title")) or f"旧系统课时{legacy_id}"
    if _name_exists(
        target,
        "education_course_lessons",
        "lesson_title",
        lesson_title,
        chapter_id=chapter_payload["chapter_id"],
        exclude_id=existing_id,
    ):
        lesson_title = f"{lesson_title}旧ID{legacy_id}"
    payload = {
        "course_id": chapter_payload["course_id"],
        "chapter_id": chapter_payload["chapter_id"],
        "legacy_id": legacy_id,
        "id": existing_id,
        "lesson_title": lesson_title,
        "cover_url": _clean_text(row.get("cover")),
        "content": _clean_text(row.get("content")),
        "duration_seconds": duration_seconds,
        "duration_minutes": _duration_minutes(duration_seconds),
        "video_info": _json_param(video_info),
        "attachments": _json_param(_parse_json(row.get("attachments"))),
        "read_number": _safe_int(row.get("read_number")),
        "play_number": _safe_int(row.get("play_number")),
        "legacy_watch_count": _safe_int(row.get("watch_count")),
        "video_url": _clean_text(row.get("video")),
        "is_free": _safe_int(row.get("is_try")) == 1,
        "sort": _safe_int(row.get("sort"), legacy_id),
        "status": _active_status(row.get("status")),
        "source_payload": _json_param(_legacy_snapshot(row)),
        "created_at": row.get("create_time"),
        "updated_at": row.get("update_time"),
        "operator_id": DEFAULT_OPERATOR_ID,
    }
    return int(
        target.execute(
            text(
                """
                INSERT INTO education_course_lessons (
                    course_id, chapter_id, lesson_title, legacy_video_article_id, cover_url, content,
                    duration_seconds, duration_minutes, video_info, attachments, read_number, play_number,
                    legacy_watch_count, source_type, source_payload, sort, status, is_free, video_url,
                    is_deleted, created_by, updated_by, remark, created_at, updated_at
                )
                VALUES (
                    :course_id, :chapter_id, :lesson_title, :legacy_id, :cover_url, :content,
                    :duration_seconds, :duration_minutes, CAST(:video_info AS JSONB), CAST(:attachments AS JSONB), :read_number, :play_number,
                    :legacy_watch_count, 'JHSX', CAST(:source_payload AS JSONB), :sort, :status, :is_free, :video_url,
                    FALSE, :operator_id, :operator_id, '旧系统课时迁移', :created_at, :updated_at
                )
                ON CONFLICT (chapter_id, lesson_title) DO UPDATE SET
                    legacy_video_article_id = EXCLUDED.legacy_video_article_id,
                    cover_url = EXCLUDED.cover_url,
                    content = EXCLUDED.content,
                    duration_seconds = EXCLUDED.duration_seconds,
                    duration_minutes = EXCLUDED.duration_minutes,
                    video_info = EXCLUDED.video_info,
                    attachments = EXCLUDED.attachments,
                    read_number = EXCLUDED.read_number,
                    play_number = EXCLUDED.play_number,
                    legacy_watch_count = EXCLUDED.legacy_watch_count,
                    source_type = EXCLUDED.source_type,
                    source_payload = EXCLUDED.source_payload,
                    sort = EXCLUDED.sort,
                    status = EXCLUDED.status,
                    is_free = EXCLUDED.is_free,
                    video_url = EXCLUDED.video_url,
                    is_deleted = FALSE,
                    updated_by = :operator_id,
                    updated_at = EXCLUDED.updated_at
                RETURNING id
                """
                if existing_id is None
                else """
                UPDATE education_course_lessons
                SET course_id = :course_id,
                    chapter_id = :chapter_id,
                    lesson_title = :lesson_title,
                    legacy_video_article_id = :legacy_id,
                    cover_url = :cover_url,
                    content = :content,
                    duration_seconds = :duration_seconds,
                    duration_minutes = :duration_minutes,
                    video_info = CAST(:video_info AS JSONB),
                    attachments = CAST(:attachments AS JSONB),
                    read_number = :read_number,
                    play_number = :play_number,
                    legacy_watch_count = :legacy_watch_count,
                    source_type = 'JHSX',
                    source_payload = CAST(:source_payload AS JSONB),
                    sort = :sort,
                    status = :status,
                    is_free = :is_free,
                    video_url = :video_url,
                    is_deleted = FALSE,
                    updated_by = :operator_id,
                    updated_at = :updated_at
                WHERE id = :id
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    )


def _name_exists(
    target: Connection,
    table_name: str,
    name_column: str,
    value: str,
    *,
    course_id: int | None = None,
    chapter_id: int | None = None,
    exclude_id: int | None = None,
) -> bool:
    """Return whether one scoped name already exists in a target table."""
    if table_name == "education_course_chapters":
        query = """
            SELECT 1 FROM education_course_chapters
            WHERE course_id = :course_id
              AND chapter_name = :value
              AND is_deleted = FALSE
              AND (:exclude_id IS NULL OR id != :exclude_id)
            LIMIT 1
        """
        params = {"course_id": course_id, "value": value, "exclude_id": exclude_id}
    elif table_name == "education_course_lessons":
        query = """
            SELECT 1 FROM education_course_lessons
            WHERE chapter_id = :chapter_id
              AND lesson_title = :value
              AND is_deleted = FALSE
              AND (:exclude_id IS NULL OR id != :exclude_id)
            LIMIT 1
        """
        params = {"chapter_id": chapter_id, "value": value, "exclude_id": exclude_id}
    else:
        raise ValueError(f"Unsupported scoped name table: {table_name}.{name_column}")
    return target.execute(text(query), params).first() is not None


def _study_record_payload(row: dict[str, Any], lesson_payload: dict[str, int], student_id: int | None) -> dict[str, Any]:
    """Build one study-record upsert payload."""
    legacy_id = int(row["id"])
    study_num = _safe_int(row.get("study_num"))
    raw_max_progress_seconds = _safe_int(row.get("max_progress"))
    is_complete_watch = _safe_int(row.get("is_complete_watch")) == 1 or study_num >= 1
    lesson_duration_seconds = int(lesson_payload.get("duration_seconds") or 0)
    max_progress_seconds = raw_max_progress_seconds
    if is_complete_watch and lesson_duration_seconds > 0:
        max_progress_seconds = max(raw_max_progress_seconds, lesson_duration_seconds)
    return {
        "legacy_id": legacy_id,
        "legacy_student_id": row.get("student_id"),
        "legacy_user_id": row.get("user_id"),
        "student_id": student_id,
        "course_id": lesson_payload["course_id"],
        "chapter_id": lesson_payload["chapter_id"],
        "lesson_id": lesson_payload["lesson_id"],
        "max_progress_seconds": max_progress_seconds,
        "progress_seconds": _safe_int(row.get("progress")),
        "study_time_seconds": _safe_int(row.get("study_time")),
        "study_num": study_num,
        "add_study_num": _safe_int(row.get("add_study_num")),
        "allow_num": row.get("allow_num"),
        "watch_count": _safe_int(row.get("watch_count")),
        "is_complete_watch": is_complete_watch,
        "last_studied_at": row.get("last_time"),
        "source_payload": _json_param(_legacy_snapshot(row)),
        "created_at": row.get("create_time"),
        "updated_at": row.get("update_time"),
        "operator_id": DEFAULT_OPERATOR_ID,
    }


def _upsert_study_record_batch(target: Connection, payloads: list[dict[str, Any]]) -> None:
    """Create or update legacy study records in batches."""
    if not payloads:
        return
    target.execute(
        text(
            """
            INSERT INTO education_course_study_records (
                legacy_study_record_id, legacy_student_id, legacy_user_id, student_id, course_id, chapter_id, lesson_id,
                max_progress_seconds, progress_seconds, study_time_seconds, study_num, add_study_num, allow_num,
                watch_count, is_complete_watch, last_studied_at, source_type, source_payload, is_deleted,
                created_by, updated_by, remark, created_at, updated_at
            )
            VALUES (
                :legacy_id, :legacy_student_id, :legacy_user_id, :student_id, :course_id, :chapter_id, :lesson_id,
                :max_progress_seconds, :progress_seconds, :study_time_seconds, :study_num, :add_study_num, :allow_num,
                :watch_count, :is_complete_watch, :last_studied_at, 'JHSX', CAST(:source_payload AS JSONB), FALSE,
                :operator_id, :operator_id, '旧系统学习记录迁移', :created_at, :updated_at
            )
            ON CONFLICT (source_type, legacy_study_record_id) DO UPDATE SET
                legacy_student_id = EXCLUDED.legacy_student_id,
                legacy_user_id = EXCLUDED.legacy_user_id,
                student_id = EXCLUDED.student_id,
                course_id = EXCLUDED.course_id,
                chapter_id = EXCLUDED.chapter_id,
                lesson_id = EXCLUDED.lesson_id,
                max_progress_seconds = EXCLUDED.max_progress_seconds,
                progress_seconds = EXCLUDED.progress_seconds,
                study_time_seconds = EXCLUDED.study_time_seconds,
                study_num = EXCLUDED.study_num,
                add_study_num = EXCLUDED.add_study_num,
                allow_num = EXCLUDED.allow_num,
                watch_count = EXCLUDED.watch_count,
                is_complete_watch = EXCLUDED.is_complete_watch,
                last_studied_at = EXCLUDED.last_studied_at,
                source_payload = EXCLUDED.source_payload,
                is_deleted = FALSE,
                updated_by = EXCLUDED.updated_by,
                updated_at = EXCLUDED.updated_at
            """
        ),
        payloads,
    )


def _refresh_course_counts(target: Connection) -> None:
    """Refresh migrated course lesson and student counters."""
    target.execute(
        text(
            """
            UPDATE education_courses c
            SET lesson_count = COALESCE(lesson_counts.lesson_count, 0),
                student_count = COALESCE(study_counts.student_count, 0),
                updated_at = now()
            FROM (
                SELECT course_id, COUNT(*) AS lesson_count
                FROM education_course_lessons
                WHERE source_type = 'JHSX' AND is_deleted = FALSE
                GROUP BY course_id
            ) lesson_counts
            LEFT JOIN (
                SELECT course_id, COUNT(DISTINCT student_id) AS student_count
                FROM education_course_study_records
                WHERE source_type = 'JHSX' AND is_deleted = FALSE AND student_id IS NOT NULL
                GROUP BY course_id
            ) study_counts ON study_counts.course_id = lesson_counts.course_id
            WHERE c.id = lesson_counts.course_id
              AND c.source_type = 'JHSX'
            """
        )
    )
