from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings

CODE_DIGITS = 6


LEGACY_WORK_TYPES = [
    {"legacy_id": 29, "name": "消防设施操作员", "status": 1},
    {"legacy_id": 31, "name": "应急救援员", "status": 1},
    {"legacy_id": 33, "name": "消防安全管理员", "status": 1},
    {"legacy_id": 34, "name": "保安证", "status": 1},
    {"legacy_id": 35, "name": "注册安全工程师", "status": 1},
    {"legacy_id": 36, "name": "电工", "status": 1},
    {"legacy_id": 37, "name": "高处作业", "status": 1},
    {"legacy_id": 39, "name": "注册消防工程师", "status": 1},
    {"legacy_id": 40, "name": "焊接与热切割", "status": 1},
    {"legacy_id": 41, "name": "特种设备1", "status": 1},
]

LEGACY_WORK_LEVELS = [
    {"legacy_id": 29, "name": "初级", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 30, "name": "中级", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 31, "name": "高级", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 34, "name": "中级（合场）", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 40, "name": "消防演习", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 41, "name": "技能培训", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 42, "name": "代报名", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 43, "name": "初级（合场）", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 44, "name": "中级（理论）", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 46, "name": "初级（理论）", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 47, "name": "结业证", "work_type_legacy_id": 29, "status": 1, "sort": 0},
    {"legacy_id": 48, "name": "初级", "work_type_legacy_id": 31, "status": 1, "sort": 0},
    {"legacy_id": 49, "name": "中级", "work_type_legacy_id": 33, "status": 1, "sort": 0},
    {"legacy_id": 50, "name": "高级", "work_type_legacy_id": 33, "status": 1, "sort": 0},
    {"legacy_id": 51, "name": "初级", "work_type_legacy_id": 33, "status": 1, "sort": 3},
    {"legacy_id": 52, "name": "初级", "work_type_legacy_id": 34, "status": 1, "sort": 0},
    {"legacy_id": 53, "name": "初级", "work_type_legacy_id": 35, "status": 1, "sort": 0},
    {"legacy_id": 57, "name": "中级", "work_type_legacy_id": 35, "status": 1, "sort": 0},
    {"legacy_id": 54, "name": "操作证", "work_type_legacy_id": 36, "status": 1, "sort": 0},
    {"legacy_id": 56, "name": "操作证", "work_type_legacy_id": 37, "status": 1, "sort": 0},
    {"legacy_id": 59, "name": "一级", "work_type_legacy_id": 39, "status": 1, "sort": 0},
    {"legacy_id": 60, "name": "操作证", "work_type_legacy_id": 40, "status": 1, "sort": 0},
    {
        "legacy_id": 61,
        "name": "特种设备安全管理（A证）",
        "work_type_legacy_id": 41,
        "status": 1,
        "sort": 0,
    },
    {
        "legacy_id": 62,
        "name": "电梯维修维保(T证)",
        "work_type_legacy_id": 41,
        "status": 1,
        "sort": 0,
    },
    {"legacy_id": 2000000, "name": "cc11", "work_type_legacy_id": 41, "status": 1, "sort": 0},
]

LEGACY_WORK_DIRECTIONS = [
    {"legacy_id": 29, "name": "消防设施监控操作", "short_name": "监控", "work_type_legacy_id": 29, "work_level_legacy_id": 29, "status": 1},
    {"legacy_id": 27, "name": "消防设施监控操作", "short_name": "监控", "work_type_legacy_id": 29, "work_level_legacy_id": 30, "status": 1},
    {"legacy_id": 28, "name": "消防设施检测维修保养", "short_name": "维保", "work_type_legacy_id": 29, "work_level_legacy_id": 30, "status": 1},
    {"legacy_id": 34, "name": "中级监控", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 34, "status": 1},
    {"legacy_id": 35, "name": "中级维保", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 34, "status": 1},
    {"legacy_id": 41, "name": "演习", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 40, "status": 1},
    {"legacy_id": 42, "name": "控制室", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 41, "status": 1},
    {"legacy_id": 43, "name": "消防设施监控操作", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 42, "status": 1},
    {"legacy_id": 44, "name": "消防设施检测维修保养", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 42, "status": 1},
    {"legacy_id": 45, "name": "消防设施操作", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 43, "status": 1},
    {"legacy_id": 46, "name": "消防设施监控操作", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 44, "status": 1},
    {"legacy_id": 47, "name": "消防设施维保", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 44, "status": 1},
    {"legacy_id": 48, "name": "监控操作", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 46, "status": 1},
    {"legacy_id": 49, "name": "监控操作", "short_name": None, "work_type_legacy_id": 29, "work_level_legacy_id": 47, "status": 1},
    {"legacy_id": 53, "name": "应急救援", "short_name": None, "work_type_legacy_id": 31, "work_level_legacy_id": 48, "status": 1},
    {"legacy_id": 54, "name": "消防安全管理员", "short_name": None, "work_type_legacy_id": 33, "work_level_legacy_id": 49, "status": 1},
    {"legacy_id": 55, "name": "消防安全管理员", "short_name": None, "work_type_legacy_id": 33, "work_level_legacy_id": 50, "status": 1},
    {"legacy_id": 56, "name": "消防安全管理费", "short_name": None, "work_type_legacy_id": 33, "work_level_legacy_id": 51, "status": 1},
    {"legacy_id": 57, "name": "保安", "short_name": None, "work_type_legacy_id": 34, "work_level_legacy_id": 52, "status": 1},
    {"legacy_id": 58, "name": "其他安全", "short_name": None, "work_type_legacy_id": 35, "work_level_legacy_id": 53, "status": 1},
    {"legacy_id": 61, "name": "其他安全", "short_name": None, "work_type_legacy_id": 35, "work_level_legacy_id": 57, "status": 1},
    {"legacy_id": 59, "name": "低压电工", "short_name": "低压", "work_type_legacy_id": 36, "work_level_legacy_id": 54, "status": 1},
    {"legacy_id": 64, "name": "高压电工", "short_name": "高压", "work_type_legacy_id": 36, "work_level_legacy_id": 54, "status": 1},
    {"legacy_id": 60, "name": "高处作业和高处安装维护拆除", "short_name": None, "work_type_legacy_id": 37, "work_level_legacy_id": 56, "status": 1},
    {"legacy_id": 63, "name": "注册消防工程师", "short_name": None, "work_type_legacy_id": 39, "work_level_legacy_id": 59, "status": 1},
    {"legacy_id": 65, "name": "焊接与热切割", "short_name": None, "work_type_legacy_id": 40, "work_level_legacy_id": 60, "status": 1},
    {"legacy_id": 66, "name": "特种设备安全管理", "short_name": None, "work_type_legacy_id": 41, "work_level_legacy_id": 61, "status": 1},
    {"legacy_id": 67, "name": "电梯维修维保", "short_name": None, "work_type_legacy_id": 41, "work_level_legacy_id": 62, "status": 1},
]


def _status_from_int(value: int | None) -> str:
    return "ACTIVE" if value == 1 else "DISABLED"


def _find_existing_id(connection: Connection, table_name: str, legacy_id: int) -> int | None:
    return connection.execute(
        text(f"SELECT id FROM {table_name} WHERE legacy_id = :legacy_id AND is_deleted = FALSE"),
        {"legacy_id": legacy_id},
    ).scalar_one_or_none()


def _normalize_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _business_code(prefix: str, item_id: int) -> str:
    """Build a readable fixed-width business code from one primary key."""
    return f"{prefix}{int(item_id) % (10**CODE_DIGITS):0{CODE_DIGITS}d}"


def _work_type_code(item_id: int) -> str:
    """Build the readable work type code."""
    return _business_code("GZ", item_id)


def _work_level_code(item_id: int) -> str:
    """Build the readable work level code."""
    return _business_code("DJ", item_id)


def _work_direction_code(item_id: int) -> str:
    """Build the readable work direction code."""
    return _business_code("FX", item_id)


def sync_certificate_dimensions() -> None:
    settings = get_settings()
    target_engine = create_engine(settings.target_postgres_url, future=True)

    with target_engine.begin() as target:
        work_type_map: dict[int, int] = {}
        for index, raw_item in enumerate(LEGACY_WORK_TYPES, start=1):
            existing_id = _find_existing_id(target, "work_types", raw_item["legacy_id"])
            payload = {
                "legacy_id": raw_item["legacy_id"],
                "legacy_code": f"LEGACY_TYPE_{raw_item['legacy_id']}",
                "name": raw_item["name"],
                "sort": index,
                "status": _status_from_int(raw_item["status"]),
            }
            if existing_id is None:
                work_type_id = int(target.execute(text("SELECT nextval('work_types_id_seq')")).scalar_one())
                payload["id"] = work_type_id
                payload["code"] = _work_type_code(work_type_id)
                target.execute(
                    text(
                        """
                        INSERT INTO work_types (
                            id, legacy_id, code, name, sort, status, is_deleted, created_by, updated_by
                        )
                        VALUES (
                            :id, :legacy_id, :code, :name, :sort, :status, FALSE, 1, 1
                        """
                    ),
                    payload,
                )
            else:
                payload["id"] = int(existing_id)
                payload["code"] = _work_type_code(int(existing_id))
                target.execute(
                    text(
                        """
                        UPDATE work_types
                        SET code = :code,
                            name = :name,
                            sort = :sort,
                            status = :status,
                            is_deleted = FALSE,
                            updated_by = 1
                        WHERE id = :id
                        """
                    ),
                    payload,
                )
                work_type_id = existing_id
            work_type_map[raw_item["legacy_id"]] = work_type_id

        work_level_map: dict[int, int] = {}
        for raw_item in LEGACY_WORK_LEVELS:
            work_type_id = work_type_map.get(raw_item["work_type_legacy_id"])
            if work_type_id is None:
                continue
            existing_id = _find_existing_id(target, "work_levels", raw_item["legacy_id"])
            payload = {
                "legacy_id": raw_item["legacy_id"],
                "work_type_id": work_type_id,
                "legacy_code": f"LEGACY_LEVEL_{raw_item['legacy_id']}",
                "name": raw_item["name"],
                "sort": raw_item["sort"],
                "status": _status_from_int(raw_item["status"]),
            }
            if existing_id is None:
                work_level_id = int(target.execute(text("SELECT nextval('work_levels_id_seq')")).scalar_one())
                payload["id"] = work_level_id
                payload["code"] = _work_level_code(work_level_id)
                target.execute(
                    text(
                        """
                        INSERT INTO work_levels (
                            id, legacy_id, work_type_id, code, name, sort, status, is_deleted, created_by, updated_by
                        )
                        VALUES (
                            :id, :legacy_id, :work_type_id, :code, :name, :sort, :status, FALSE, 1, 1
                        """
                    ),
                    payload,
                )
            else:
                payload["id"] = int(existing_id)
                payload["code"] = _work_level_code(int(existing_id))
                target.execute(
                    text(
                        """
                        UPDATE work_levels
                        SET work_type_id = :work_type_id,
                            code = :code,
                            name = :name,
                            sort = :sort,
                            status = :status,
                            is_deleted = FALSE,
                            updated_by = 1
                        WHERE id = :id
                        """
                    ),
                    payload,
                )
                work_level_id = existing_id
            work_level_map[raw_item["legacy_id"]] = work_level_id

        for index, raw_item in enumerate(LEGACY_WORK_DIRECTIONS, start=1):
            work_type_id = work_type_map.get(raw_item["work_type_legacy_id"])
            if work_type_id is None:
                continue
            existing_id = _find_existing_id(target, "work_directions", raw_item["legacy_id"])
            payload = {
                "legacy_id": raw_item["legacy_id"],
                "work_type_id": work_type_id,
                "work_level_id": work_level_map.get(raw_item["work_level_legacy_id"]),
                "legacy_code": f"LEGACY_DIRECTION_{raw_item['legacy_id']}",
                "name": raw_item["name"],
                "short_name": _normalize_text(raw_item["short_name"]),
                "sort": index,
                "status": _status_from_int(raw_item["status"]),
            }
            if existing_id is None:
                direction_id = int(target.execute(text("SELECT nextval('work_directions_id_seq')")).scalar_one())
                payload["id"] = direction_id
                payload["code"] = _work_direction_code(direction_id)
                target.execute(
                    text(
                        """
                        INSERT INTO work_directions (
                            id, legacy_id, work_type_id, work_level_id, code, name, short_name, sort, status, is_deleted, created_by, updated_by
                        )
                        VALUES (
                            :id, :legacy_id, :work_type_id, :work_level_id, :code, :name, :short_name, :sort, :status, FALSE, 1, 1
                        )
                        """
                    ),
                    payload,
                )
            else:
                payload["id"] = int(existing_id)
                payload["code"] = _work_direction_code(int(existing_id))
                target.execute(
                    text(
                        """
                        UPDATE work_directions
                        SET work_type_id = :work_type_id,
                            work_level_id = :work_level_id,
                            code = :code,
                            name = :name,
                            short_name = :short_name,
                            sort = :sort,
                            status = :status,
                            is_deleted = FALSE,
                            updated_by = 1
                        WHERE id = :id
                        """
                    ),
                    payload,
                )
