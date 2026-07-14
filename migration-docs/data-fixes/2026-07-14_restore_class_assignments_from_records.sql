-- 生产数据修复：按照 education_class_assignment_records 恢复订单分班关系
--
-- 场景：
--   同步数据后订单/班级学员关系丢失，但 education_class_assignment_records 中仍保留了分班目标。
--   本脚本按每个订单最新一条有效分班记录，恢复：
--     1. c_orders.teaching_class_id / teacher_id
--     2. education_class_students 班级学员关系
--     3. education_classes.student_count 班级人数
--     4. system_logs 批量修复日志
--
-- 有效分班记录：
--   1. education_class_assignment_records.is_deleted = false
--   2. class_id、student_id、order_id 均不为空
--   3. status IN ('SUCCESS', 'IGNORED')
--      说明：业务里人工“班主任分配或重新分班”会把记录标记为 IGNORED，但 class_id 已代表最终班级。
--
-- 执行建议：
--   1. 生产执行前先确认具备时间点恢复能力，或单独备份 c_orders / education_class_students / education_classes / system_logs。
--   2. 在同一个 psql 会话中执行本 SQL。脚本会输出候选、可修复、跳过明细。
--   3. 如存在跳过记录，脚本会在写入前抛错并回滚，需先处理跳过原因后再执行。
--   4. 脚本会写入永久备份表 data_fix_20260714_class_assignment_backup，可用于审计或手工回看。

BEGIN;

DROP TABLE IF EXISTS tmp_class_assignment_params;
DROP TABLE IF EXISTS tmp_class_assignment_latest_records;
DROP TABLE IF EXISTS tmp_class_assignment_targets;
DROP TABLE IF EXISTS tmp_class_assignment_fixable;
DROP TABLE IF EXISTS tmp_class_assignment_skipped;
DROP TABLE IF EXISTS tmp_class_assignment_student_targets;
DROP TABLE IF EXISTS tmp_class_assignment_old_rows_to_remove;
DROP TABLE IF EXISTS tmp_class_assignment_restored_students;
DROP TABLE IF EXISTS tmp_class_assignment_updated_orders;
DROP TABLE IF EXISTS tmp_class_assignment_touched_classes;
DROP TABLE IF EXISTS tmp_class_assignment_updated_classes;

CREATE TEMP TABLE tmp_class_assignment_params AS
SELECT
    ('RESTORE_CLASS_ASSIGNMENTS_' || to_char(clock_timestamp(), 'YYYYMMDDHH24MISSMS'))::varchar(96) AS batch_no,
    NULL::integer AS operator_id,
    '生产 SQL 修复'::varchar(64) AS operator_name,
    clock_timestamp() AS executed_at;

CREATE TEMP TABLE tmp_class_assignment_latest_records AS
SELECT DISTINCT ON (r.order_id)
    r.id AS record_id,
    r.order_id,
    r.order_no,
    r.student_id,
    r.student_name_snapshot,
    r.phone_snapshot,
    r.product_id,
    r.product_name_snapshot,
    r.certificate_id,
    r.certificate_name_snapshot,
    r.class_id,
    r.class_name_snapshot,
    r.head_teacher_id,
    r.head_teacher_name_snapshot,
    r.status AS record_status,
    r.source AS record_source,
    r.handled_at AS record_handled_at,
    r.created_at AS record_created_at,
    r.updated_at AS record_updated_at
FROM education_class_assignment_records r
WHERE r.is_deleted = false
  AND r.order_id IS NOT NULL
  AND r.student_id IS NOT NULL
  AND r.class_id IS NOT NULL
  AND r.status IN ('SUCCESS', 'IGNORED')
ORDER BY
    r.order_id,
    COALESCE(r.handled_at, r.updated_at, r.created_at) DESC,
    r.id DESC;

CREATE TEMP TABLE tmp_class_assignment_targets AS
SELECT
    r.*,
    o.id AS existing_order_id,
    o.is_deleted AS order_is_deleted,
    o.student_id AS order_student_id,
    o.teaching_class_id AS old_teaching_class_id,
    o.teacher_id AS old_teacher_id,
    o.product_id AS order_product_id,
    o.product_name AS order_product_name,
    o.certificate_id AS order_certificate_id,
    o.certificate_name AS order_certificate_name,
    o.updated_by AS old_order_updated_by,
    o.updated_at AS old_order_updated_at,
    s.id AS existing_student_id,
    s.is_deleted AS student_is_deleted,
    s.student_name AS current_student_name,
    s.phone AS current_student_phone,
    c.id AS existing_class_id,
    c.is_deleted AS class_is_deleted,
    c.status AS class_status,
    c.class_name AS current_class_name,
    c.head_teacher_id AS class_head_teacher_id,
    c.head_teacher_name AS class_head_teacher_name,
    cs.id AS existing_class_student_id,
    cs.is_deleted AS old_class_student_is_deleted,
    cs.status AS old_class_student_status,
    cs.order_id AS old_class_student_order_id,
    cs.updated_by AS old_class_student_updated_by,
    cs.updated_at AS old_class_student_updated_at,
    CASE
        WHEN o.id IS NULL THEN '订单不存在'
        WHEN o.is_deleted IS TRUE THEN '订单已删除'
        WHEN s.id IS NULL THEN '学员不存在'
        WHEN s.is_deleted IS TRUE THEN '学员已删除'
        WHEN c.id IS NULL THEN '目标班级不存在'
        WHEN c.is_deleted IS TRUE THEN '目标班级已删除'
        WHEN c.status IS DISTINCT FROM 'ACTIVE' THEN '目标班级不是启用状态'
        WHEN o.student_id IS NOT NULL AND o.student_id <> r.student_id THEN '记录学员与订单当前学员不一致'
        ELSE NULL
    END AS skip_reason
FROM tmp_class_assignment_latest_records r
LEFT JOIN c_orders o ON o.id = r.order_id
LEFT JOIN students s ON s.id = r.student_id
LEFT JOIN education_classes c ON c.id = r.class_id
LEFT JOIN education_class_students cs ON cs.class_id = r.class_id AND cs.student_id = r.student_id;

CREATE TEMP TABLE tmp_class_assignment_fixable AS
SELECT *
FROM tmp_class_assignment_targets
WHERE skip_reason IS NULL;

CREATE TEMP TABLE tmp_class_assignment_skipped AS
SELECT *
FROM tmp_class_assignment_targets
WHERE skip_reason IS NOT NULL;

CREATE TEMP TABLE tmp_class_assignment_student_targets AS
SELECT DISTINCT ON (class_id, student_id)
    *
FROM tmp_class_assignment_fixable
ORDER BY
    class_id,
    student_id,
    COALESCE(record_handled_at, record_updated_at, record_created_at) DESC,
    record_id DESC;

SELECT
    (SELECT count(*) FROM education_class_assignment_records WHERE is_deleted = false AND status IN ('SUCCESS', 'IGNORED') AND order_id IS NOT NULL AND student_id IS NOT NULL AND class_id IS NOT NULL) AS raw_effective_record_count,
    (SELECT count(*) FROM tmp_class_assignment_latest_records) AS latest_order_record_count,
    (SELECT count(*) FROM tmp_class_assignment_fixable) AS fixable_order_record_count,
    (SELECT count(*) FROM tmp_class_assignment_student_targets) AS fixable_class_student_count,
    (SELECT count(*) FROM tmp_class_assignment_skipped) AS skipped_count;

SELECT skip_reason, count(*) AS count
FROM tmp_class_assignment_skipped
GROUP BY skip_reason
ORDER BY count DESC, skip_reason;

SELECT
    record_id,
    order_id,
    order_no,
    student_id,
    student_name_snapshot,
    class_id,
    class_name_snapshot,
    skip_reason
FROM tmp_class_assignment_skipped
ORDER BY record_id
LIMIT 200;

DO $$
DECLARE
    skipped_count integer;
BEGIN
    SELECT count(*) INTO skipped_count FROM tmp_class_assignment_skipped;
    IF skipped_count > 0 THEN
        RAISE EXCEPTION '存在 % 条分班记录无法安全恢复，已回滚。请先查看 tmp_class_assignment_skipped 输出并处理后重试。', skipped_count;
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS data_fix_20260714_class_assignment_backup (
    batch_no varchar(96) NOT NULL,
    backed_up_at timestamptz NOT NULL DEFAULT now(),
    record_id integer NOT NULL,
    order_id integer NOT NULL,
    order_no varchar(64),
    student_id integer NOT NULL,
    class_id integer NOT NULL,
    old_teaching_class_id integer,
    old_teacher_id integer,
    old_order_updated_by integer,
    old_order_updated_at timestamptz,
    existing_class_student_id integer,
    old_class_student_is_deleted boolean,
    old_class_student_status varchar(32),
    old_class_student_order_id integer,
    old_class_student_updated_by integer,
    old_class_student_updated_at timestamptz,
    old_other_active_class_student_rows jsonb,
    target_snapshot jsonb
);

CREATE TEMP TABLE tmp_class_assignment_old_rows_to_remove AS
SELECT DISTINCT ON (cs.id)
    cs.id,
    cs.class_id,
    cs.student_id,
    cs.order_id,
    cs.status,
    cs.is_deleted,
    cs.updated_by,
    cs.updated_at,
    f.order_id AS target_order_id,
    f.class_id AS target_class_id,
    f.current_class_name AS target_class_name
FROM education_class_students cs
JOIN tmp_class_assignment_fixable f
  ON f.student_id = cs.student_id
 AND (
        f.order_id = cs.order_id
        OR (f.old_teaching_class_id IS NOT NULL AND f.old_teaching_class_id = cs.class_id)
     )
WHERE cs.is_deleted = false
  AND cs.status = 'ACTIVE'
  AND cs.class_id <> f.class_id
ORDER BY cs.id, COALESCE(f.record_handled_at, f.record_updated_at, f.record_created_at) DESC, f.record_id DESC;

INSERT INTO data_fix_20260714_class_assignment_backup (
    batch_no,
    record_id,
    order_id,
    order_no,
    student_id,
    class_id,
    old_teaching_class_id,
    old_teacher_id,
    old_order_updated_by,
    old_order_updated_at,
    existing_class_student_id,
    old_class_student_is_deleted,
    old_class_student_status,
    old_class_student_order_id,
    old_class_student_updated_by,
    old_class_student_updated_at,
    old_other_active_class_student_rows,
    target_snapshot
)
SELECT
    p.batch_no,
    f.record_id,
    f.order_id,
    f.order_no,
    f.student_id,
    f.class_id,
    f.old_teaching_class_id,
    f.old_teacher_id,
    f.old_order_updated_by,
    f.old_order_updated_at,
    f.existing_class_student_id,
    f.old_class_student_is_deleted,
    f.old_class_student_status,
    f.old_class_student_order_id,
    f.old_class_student_updated_by,
    f.old_class_student_updated_at,
    COALESCE(
        (
            SELECT jsonb_agg(to_jsonb(old_row) ORDER BY old_row.id)
            FROM tmp_class_assignment_old_rows_to_remove old_row
            WHERE old_row.student_id = f.student_id
              AND old_row.target_order_id = f.order_id
        ),
        '[]'::jsonb
    ) AS old_other_active_class_student_rows,
    jsonb_build_object(
        'recordId', f.record_id,
        'recordStatus', f.record_status,
        'recordSource', f.record_source,
        'orderId', f.order_id,
        'orderNo', f.order_no,
        'studentId', f.student_id,
        'studentName', COALESCE(NULLIF(btrim(f.current_student_name), ''), f.student_name_snapshot),
        'classId', f.class_id,
        'className', COALESCE(NULLIF(btrim(f.current_class_name), ''), f.class_name_snapshot),
        'headTeacherId', f.class_head_teacher_id,
        'headTeacherName', f.class_head_teacher_name
    ) AS target_snapshot
FROM tmp_class_assignment_student_targets f
CROSS JOIN tmp_class_assignment_params p;

UPDATE education_class_students cs
SET
    is_deleted = true,
    status = 'REMOVED',
    updated_by = p.operator_id,
    updated_at = p.executed_at,
    remark = concat('按分班记录重新分配至【', old_row.target_class_name, '】，批次：', p.batch_no)
FROM tmp_class_assignment_old_rows_to_remove old_row
CROSS JOIN tmp_class_assignment_params p
WHERE cs.id = old_row.id;

INSERT INTO education_class_students (
    class_id,
    student_id,
    order_id,
    product_id,
    product_name_snapshot,
    certificate_id,
    certificate_name_snapshot,
    student_name_snapshot,
    phone_snapshot,
    joined_at,
    join_method,
    status,
    is_deleted,
    created_by,
    updated_by,
    remark
)
SELECT
    f.class_id,
    f.student_id,
    f.order_id,
    COALESCE(f.order_product_id, f.product_id),
    COALESCE(NULLIF(btrim(f.order_product_name), ''), f.product_name_snapshot),
    COALESCE(f.order_certificate_id, f.certificate_id),
    COALESCE(NULLIF(btrim(f.order_certificate_name), ''), f.certificate_name_snapshot),
    COALESCE(NULLIF(btrim(f.current_student_name), ''), f.student_name_snapshot, '未知学员'),
    COALESCE(NULLIF(btrim(f.current_student_phone), ''), f.phone_snapshot),
    p.executed_at,
    'AUTO',
    'ACTIVE',
    false,
    p.operator_id,
    p.operator_id,
    concat('按分班记录恢复，记录ID：', f.record_id, '，批次：', p.batch_no)
FROM tmp_class_assignment_student_targets f
CROSS JOIN tmp_class_assignment_params p
ON CONFLICT ON CONSTRAINT uq_education_class_students_class_student
DO UPDATE SET
    order_id = EXCLUDED.order_id,
    product_id = EXCLUDED.product_id,
    product_name_snapshot = EXCLUDED.product_name_snapshot,
    certificate_id = EXCLUDED.certificate_id,
    certificate_name_snapshot = EXCLUDED.certificate_name_snapshot,
    student_name_snapshot = EXCLUDED.student_name_snapshot,
    phone_snapshot = EXCLUDED.phone_snapshot,
    joined_at = EXCLUDED.joined_at,
    join_method = EXCLUDED.join_method,
    status = 'ACTIVE',
    is_deleted = false,
    updated_by = EXCLUDED.updated_by,
    updated_at = now(),
    remark = EXCLUDED.remark;

CREATE TEMP TABLE tmp_class_assignment_restored_students AS
SELECT DISTINCT cs.id, cs.class_id, cs.student_id, cs.order_id
FROM education_class_students cs
JOIN tmp_class_assignment_fixable f
  ON f.class_id = cs.class_id
 AND f.student_id = cs.student_id
WHERE cs.is_deleted = false
  AND cs.status = 'ACTIVE';

CREATE TEMP TABLE tmp_class_assignment_updated_orders (
    order_id integer,
    order_no varchar(64),
    teaching_class_id integer,
    teacher_id integer
);

WITH updated AS (
    UPDATE c_orders o
    SET
        teaching_class_id = f.class_id,
        teacher_id = f.class_head_teacher_id,
        updated_by = p.operator_id,
        updated_at = p.executed_at
    FROM tmp_class_assignment_fixable f
    CROSS JOIN tmp_class_assignment_params p
    WHERE o.id = f.order_id
    RETURNING
        o.id AS order_id,
        o.order_no,
        o.teaching_class_id,
        o.teacher_id
)
INSERT INTO tmp_class_assignment_updated_orders
SELECT *
FROM updated;

CREATE TEMP TABLE tmp_class_assignment_touched_classes AS
SELECT class_id FROM tmp_class_assignment_fixable
UNION
SELECT old_teaching_class_id AS class_id FROM tmp_class_assignment_fixable WHERE old_teaching_class_id IS NOT NULL
UNION
SELECT class_id FROM tmp_class_assignment_old_rows_to_remove;

CREATE TEMP TABLE tmp_class_assignment_updated_classes (
    class_id integer,
    class_name varchar(128),
    student_count integer
);

WITH counts AS (
    SELECT
        c.id AS class_id,
        count(cs.id)::integer AS active_student_count
    FROM education_classes c
    LEFT JOIN education_class_students cs
      ON cs.class_id = c.id
     AND cs.is_deleted = false
     AND cs.status = 'ACTIVE'
    WHERE c.id IN (SELECT class_id FROM tmp_class_assignment_touched_classes WHERE class_id IS NOT NULL)
    GROUP BY c.id
),
updated AS (
    UPDATE education_classes c
    SET
        student_count = counts.active_student_count,
        updated_at = p.executed_at
    FROM counts
    CROSS JOIN tmp_class_assignment_params p
    WHERE c.id = counts.class_id
    RETURNING c.id AS class_id, c.class_name, c.student_count
)
INSERT INTO tmp_class_assignment_updated_classes
SELECT *
FROM updated;

INSERT INTO system_logs (
    request_id,
    module,
    module_name,
    action,
    operation_type,
    content,
    operator_id,
    operator_name,
    target_type,
    target_id,
    target_name,
    request_method,
    request_path,
    diff_data,
    success,
    status_code,
    result_code,
    result_message,
    is_sensitive,
    source,
    created_at,
    updated_at
)
SELECT
    p.batch_no,
    'education',
    '教务管理',
    'education:class-assignment:restore-from-records',
    'UPDATE',
    concat('按分班记录恢复订单分班关系', (SELECT count(*) FROM tmp_class_assignment_fixable), '条'),
    p.operator_id,
    p.operator_name,
    'education_class_assignment_record',
    NULL,
    '按分班记录恢复分班',
    'SQL',
    'migration-docs/data-fixes/2026-07-14_restore_class_assignments_from_records.sql',
    jsonb_build_object(
        'batchNo', p.batch_no,
        'fixableOrderRecordCount', (SELECT count(*) FROM tmp_class_assignment_fixable),
        'fixableClassStudentCount', (SELECT count(*) FROM tmp_class_assignment_student_targets),
        'restoredClassStudentCount', (SELECT count(*) FROM tmp_class_assignment_restored_students),
        'updatedOrderCount', (SELECT count(*) FROM tmp_class_assignment_updated_orders),
        'removedOldClassStudentCount', (SELECT count(*) FROM tmp_class_assignment_old_rows_to_remove),
        'updatedClassCount', (SELECT count(*) FROM tmp_class_assignment_updated_classes),
        'backupTable', 'data_fix_20260714_class_assignment_backup'
    )::text,
    true,
    200,
    'SUCCESS',
    '分班关系恢复完成',
    true,
    'SQL',
    p.executed_at,
    p.executed_at
FROM tmp_class_assignment_params p;

SELECT
    p.batch_no,
    (SELECT count(*) FROM tmp_class_assignment_fixable) AS restored_order_record_count,
    (SELECT count(*) FROM tmp_class_assignment_student_targets) AS restored_class_student_target_count,
    (SELECT count(*) FROM tmp_class_assignment_restored_students) AS active_class_student_count,
    (SELECT count(*) FROM tmp_class_assignment_updated_orders) AS updated_order_count,
    (SELECT count(*) FROM tmp_class_assignment_old_rows_to_remove) AS removed_old_class_student_count,
    (SELECT count(*) FROM tmp_class_assignment_updated_classes) AS updated_class_count,
    (SELECT count(*) FROM data_fix_20260714_class_assignment_backup b WHERE b.batch_no = p.batch_no) AS backup_count
FROM tmp_class_assignment_params p;

SELECT *
FROM tmp_class_assignment_updated_classes
ORDER BY class_id
LIMIT 200;

COMMIT;
