from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings


DEFAULT_OPERATOR_ID = 1


@dataclass
class CourseSkuSyncSummary:
    """Counters for course SKU generation and course stat backfill."""

    certificate_groups: int = 0
    skus_created: int = 0
    skus_updated: int = 0
    sku_certificates_replaced: int = 0
    courses_bound: int = 0
    course_stats_refreshed: int = 0


def _fetchall(connection: Connection, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return query rows as dictionaries."""
    return [dict(row) for row in connection.execute(text(query), params or {}).mappings().all()]


def _sku_code(certificate_id: int) -> str:
    """Build a deterministic readable SKU code for one certificate's courses."""
    return f"KCSKU{certificate_id:06d}"


def _json_param(value: Any) -> str:
    """Serialize JSON payloads for PostgreSQL JSON columns."""
    return json.dumps(value, ensure_ascii=False, default=str)


def _course_resource_refs(courses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build SKU resource references from course rows."""
    return [
        {
            "resourceType": "ONLINE_COURSE",
            "resourceId": int(course["id"]),
            "resourceName": course["course_name"],
            "summary": course["course_name"],
        }
        for course in sorted(courses, key=lambda item: (str(item["course_name"]), int(item["id"])))
    ]


def _load_certificate_course_groups(target: Connection) -> dict[int, dict[str, Any]]:
    """Load active course groups keyed by certificate id."""
    rows = _fetchall(
        target,
        """
        SELECT
            c.id,
            c.course_name,
            c.certificate_id,
            cert.certificate_name
        FROM education_courses c
        JOIN certificates cert ON cert.id = c.certificate_id
        WHERE c.is_deleted = FALSE
          AND c.certificate_id IS NOT NULL
          AND cert.is_deleted = FALSE
        ORDER BY cert.id ASC, c.course_name ASC, c.id ASC
        """,
    )
    groups: dict[int, dict[str, Any]] = {}
    for row in rows:
        certificate_id = int(row["certificate_id"])
        group = groups.setdefault(
            certificate_id,
            {
                "certificateId": certificate_id,
                "certificateName": row["certificate_name"],
                "courses": [],
            },
        )
        group["courses"].append({"id": row["id"], "course_name": row["course_name"]})
    return groups


def _upsert_course_sku_for_certificate(
    target: Connection,
    *,
    certificate_id: int,
    certificate_name: str,
    courses: list[dict[str, Any]],
) -> tuple[int, bool]:
    """Create or update one online-course SKU for a certificate."""
    sku_code = _sku_code(certificate_id)
    sku_name = f"{certificate_name}线上课程"
    resource_refs = _course_resource_refs(courses)
    existing_id = target.execute(
        text("SELECT id FROM course_skus WHERE sku_code = :sku_code LIMIT 1"),
        {"sku_code": sku_code},
    ).scalar_one_or_none()
    params = {
        "sku_code": sku_code,
        "sku_name": sku_name,
        "resource_refs": _json_param(resource_refs),
        "activation_rule_config": _json_param({"validityDays": 365}),
        "certificate_id": certificate_id,
        "operator_id": DEFAULT_OPERATOR_ID,
        "remark": "课程迁移按证书自动生成的线上课程SKU",
    }
    if existing_id is None:
        sku_id = target.execute(
            text(
                """
                INSERT INTO course_skus (
                    sku_code, sku_name, category, delivery_template, activation_rule_type,
                    activation_rule_config, resource_refs, sale_mode, base_price, status,
                    owner_id, is_deleted, created_by, updated_by, remark, created_at, updated_at
                )
                VALUES (
                    :sku_code, :sku_name, 'ONLINE_COURSE', 'IMMEDIATE_OPEN', 'IMMEDIATE_OPEN',
                    CAST(:activation_rule_config AS JSON), CAST(:resource_refs AS JSON), 'BUNDLE_ONLY',
                    0, 'ACTIVE', NULL, FALSE, :operator_id, :operator_id, :remark, now(), now()
                )
                RETURNING id
                """
            ),
            params,
        ).scalar_one()
        created = True
    else:
        sku_id = int(existing_id)
        target.execute(
            text(
                """
                UPDATE course_skus
                SET sku_name = :sku_name,
                    category = 'ONLINE_COURSE',
                    delivery_template = 'IMMEDIATE_OPEN',
                    activation_rule_type = 'IMMEDIATE_OPEN',
                    activation_rule_config = CAST(:activation_rule_config AS JSON),
                    resource_refs = CAST(:resource_refs AS JSON),
                    sale_mode = 'BUNDLE_ONLY',
                    base_price = COALESCE(base_price, 0),
                    status = 'ACTIVE',
                    is_deleted = FALSE,
                    updated_by = :operator_id,
                    remark = :remark,
                    updated_at = now()
                WHERE id = :sku_id
                """
            ),
            {**params, "sku_id": sku_id},
        )
        created = False
    target.execute(text("DELETE FROM course_sku_certificates WHERE sku_id = :sku_id"), {"sku_id": sku_id})
    target.execute(
        text(
            """
            INSERT INTO course_sku_certificates (
                sku_id, certificate_id, sort, status, created_by, updated_by, created_at, updated_at
            )
            VALUES (:sku_id, :certificate_id, 0, 'ACTIVE', :operator_id, :operator_id, now(), now())
            """
        ),
        {"sku_id": sku_id, "certificate_id": certificate_id, "operator_id": DEFAULT_OPERATOR_ID},
    )
    return sku_id, created


def refresh_course_stat_counters(target: Connection) -> int:
    """Refresh lesson and student counters for all courses."""
    result = target.execute(
        text(
            """
            WITH lesson_counts AS (
                SELECT course_id, COUNT(*) AS lesson_count
                FROM education_course_lessons
                WHERE is_deleted = FALSE
                GROUP BY course_id
            ),
            order_students AS (
                SELECT
                    (resource_ref.value ->> 'resourceId')::integer AS course_id,
                    COUNT(DISTINCT orders.student_id) AS student_count
                FROM c_orders orders
                JOIN course_product_skus product_skus
                  ON product_skus.product_id = orders.product_id
                 AND product_skus.status = 'ACTIVE'
                JOIN course_skus skus
                  ON skus.id = product_skus.sku_id
                 AND skus.is_deleted = FALSE
                 AND skus.category = 'ONLINE_COURSE'
                CROSS JOIN LATERAL jsonb_array_elements(COALESCE(skus.resource_refs::jsonb, '[]'::jsonb)) AS resource_ref(value)
                WHERE orders.is_deleted = FALSE
                  AND orders.student_id IS NOT NULL
                  AND COALESCE(orders.order_effect_status, 'VALID') = 'VALID'
                  AND (
                      orders.payment_status = 'PAID'
                      OR (orders.payment_status = 'FREE_SERVICE' AND orders.free_service_approval_status = 'APPROVED')
                  )
                  AND resource_ref.value ->> 'resourceType' = 'ONLINE_COURSE'
                  AND resource_ref.value ->> 'resourceId' ~ '^[0-9]+$'
                GROUP BY (resource_ref.value ->> 'resourceId')::integer
            ),
            study_students AS (
                SELECT course_id, COUNT(DISTINCT student_id) AS student_count
                FROM education_course_study_records
                WHERE is_deleted = FALSE AND student_id IS NOT NULL
                GROUP BY course_id
            )
            UPDATE education_courses courses
            SET lesson_count = COALESCE(lesson_counts.lesson_count, 0),
                student_count = COALESCE(NULLIF(order_students.student_count, 0), study_students.student_count, 0),
                updated_at = now()
            FROM education_courses source_courses
            LEFT JOIN lesson_counts ON lesson_counts.course_id = source_courses.id
            LEFT JOIN order_students ON order_students.course_id = source_courses.id
            LEFT JOIN study_students ON study_students.course_id = source_courses.id
            WHERE courses.id = source_courses.id
              AND courses.is_deleted = FALSE
            """
        )
    )
    return int(result.rowcount or 0)


def sync_course_skus_from_courses() -> CourseSkuSyncSummary:
    """Create certificate online-course SKUs and refresh course counters."""
    settings = get_settings()
    engine = create_engine(settings.target_postgres_url, future=True)
    summary = CourseSkuSyncSummary()
    with engine.begin() as target:
        groups = _load_certificate_course_groups(target)
        summary.certificate_groups = len(groups)
        for group in groups.values():
            _sku_id, created = _upsert_course_sku_for_certificate(
                target,
                certificate_id=group["certificateId"],
                certificate_name=group["certificateName"],
                courses=group["courses"],
            )
            if created:
                summary.skus_created += 1
            else:
                summary.skus_updated += 1
            summary.sku_certificates_replaced += 1
            summary.courses_bound += len(group["courses"])
        summary.course_stats_refreshed = refresh_course_stat_counters(target)
    return summary


def verify_course_sku_sync() -> dict[str, int]:
    """Return verification counts for generated online-course SKUs."""
    settings = get_settings()
    engine = create_engine(settings.target_postgres_url, future=True)
    with engine.connect() as target:
        return {
            "certificateCourseGroups": int(
                target.execute(
                    text(
                        """
                        SELECT COUNT(DISTINCT certificate_id)
                        FROM education_courses
                        WHERE is_deleted = FALSE AND certificate_id IS NOT NULL
                        """
                    )
                ).scalar_one()
                or 0
            ),
            "generatedSkus": int(
                target.execute(
                    text(
                        """
                        SELECT COUNT(*)
                        FROM course_skus
                        WHERE sku_code LIKE 'KCSKU%' AND category = 'ONLINE_COURSE' AND is_deleted = FALSE
                        """
                    )
                ).scalar_one()
                or 0
            ),
            "generatedSkuResources": int(
                target.execute(
                    text(
                        """
                        SELECT COALESCE(SUM(jsonb_array_length(COALESCE(resource_refs::jsonb, '[]'::jsonb))), 0)
                        FROM course_skus
                        WHERE sku_code LIKE 'KCSKU%' AND category = 'ONLINE_COURSE' AND is_deleted = FALSE
                        """
                    )
                ).scalar_one()
                or 0
            ),
            "coursesWithLessons": int(
                target.execute(
                    text(
                        """
                        SELECT COUNT(*)
                        FROM education_courses
                        WHERE is_deleted = FALSE AND lesson_count > 0
                        """
                    )
                ).scalar_one()
                or 0
            ),
            "coursesWithStudents": int(
                target.execute(
                    text(
                        """
                        SELECT COUNT(*)
                        FROM education_courses
                        WHERE is_deleted = FALSE AND student_count > 0
                        """
                    )
                ).scalar_one()
                or 0
            ),
        }
