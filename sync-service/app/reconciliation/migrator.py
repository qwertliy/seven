from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings


@dataclass
class LegacyRowCount:
    companies: int
    departments: int
    posts: int
    roles: int
    permissions: int
    users: int
    data_rules: int


def _status_from_int(value: int | None) -> str:
    return "ACTIVE" if value == 1 else "DISABLED"


def _permission_type_from_int(value: int | None) -> str:
    if value == 1:
        return "CATALOG"
    if value == 2:
        return "MENU"
    return "BUTTON"


def _scope_type_from_legacy(value: str | None) -> str:
    mapping = {
        "ALL": "ALL",
        "DEPT": "DEPT",
        "DEPT_AND_CHILD": "DEPT_AND_CHILD",
        "DEPT_WITH_SUB": "DEPT_AND_CHILD",
        "SELF": "SELF",
    }
    return mapping.get((value or "").upper(), "ALL")


def _generate_code(prefix: str, legacy_id: int) -> str:
    return f"{prefix}_{legacy_id}"


def _fetchall(connection: Connection, query: str) -> list[dict]:
    return [dict(row) for row in connection.execute(text(query)).mappings().all()]


def _find_existing_id(
    connection: Connection,
    table_name: str,
    legacy_id: int,
) -> int | None:
    return connection.execute(
        text(f"SELECT id FROM {table_name} WHERE legacy_id = :legacy_id"),
        {"legacy_id": legacy_id},
    ).scalar_one_or_none()


def _upsert_companies(source: Connection, target: Connection) -> None:
    rows = _fetchall(
        source,
        """
        SELECT id, name, short_name, credit_code, legal_person, contact_phone, address, logo_url, status
        FROM company
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    for row in rows:
        payload = {
            "legacy_id": row["id"],
            "code": _generate_code("COMPANY", row["id"]),
            "name": row["name"],
            "short_name": row["short_name"],
            "credit_code": row["credit_code"],
            "legal_person": row["legal_person"],
            "contact_phone": row["contact_phone"],
            "address": row["address"],
            "logo_url": row["logo_url"],
            "status": _status_from_int(row["status"]),
        }
        existing_id = _find_existing_id(target, "unified_companies", row["id"])
        if existing_id is None:
            target.execute(
                text(
                    """
                    INSERT INTO unified_companies (
                        legacy_id, code, name, short_name, credit_code, legal_person,
                        contact_phone, address, logo_url, status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :legacy_id, :code, :name, :short_name, :credit_code, :legal_person,
                        :contact_phone, :address, :logo_url, :status, FALSE, 1, 1
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = existing_id
            target.execute(
                text(
                    """
                    UPDATE unified_companies
                    SET code = :code,
                        name = :name,
                        short_name = :short_name,
                        credit_code = :credit_code,
                        legal_person = :legal_person,
                        contact_phone = :contact_phone,
                        address = :address,
                        logo_url = :logo_url,
                        status = :status,
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )


def _legacy_company_id_map(target: Connection) -> dict[int, int]:
    return {
        row["legacy_id"]: row["id"]
        for row in target.execute(
            text(
                """
                SELECT id, legacy_id
                FROM unified_companies
                WHERE legacy_id IS NOT NULL AND is_deleted = FALSE
                """
            )
        ).mappings()
    }


def _legacy_department_id_map(target: Connection) -> dict[int, int]:
    return {
        row["legacy_id"]: row["id"]
        for row in target.execute(
            text(
                """
                SELECT id, legacy_id
                FROM unified_departments
                WHERE legacy_id IS NOT NULL AND is_deleted = FALSE
                """
            )
        ).mappings()
    }


def _legacy_post_id_map(target: Connection) -> dict[int, int]:
    return {
        row["legacy_id"]: row["id"]
        for row in target.execute(
            text(
                """
                SELECT id, legacy_id
                FROM unified_posts
                WHERE legacy_id IS NOT NULL AND is_deleted = FALSE
                """
            )
        ).mappings()
    }


def _legacy_role_id_map(target: Connection) -> dict[int, int]:
    return {
        row["legacy_id"]: row["id"]
        for row in target.execute(
            text(
                """
                SELECT id, legacy_id
                FROM unified_roles
                WHERE legacy_id IS NOT NULL AND is_deleted = FALSE
                """
            )
        ).mappings()
    }


def _legacy_permission_id_map(target: Connection) -> dict[int, int]:
    return {
        row["legacy_id"]: row["id"]
        for row in target.execute(
            text(
                """
                SELECT id, legacy_id
                FROM unified_permissions
                WHERE legacy_id IS NOT NULL AND is_deleted = FALSE
                """
            )
        ).mappings()
    }


def _upsert_departments(source: Connection, target: Connection) -> None:
    company_map = _legacy_company_id_map(target)
    rows = _fetchall(
        source,
        """
        SELECT id, company_id, name, status
        FROM department
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    for row in rows:
        company_id = company_map.get(row["company_id"])
        if company_id is None:
            continue
        payload = {
            "legacy_id": row["id"],
            "company_id": company_id,
            "code": _generate_code("DEPT", row["id"]),
            "name": row["name"],
            "status": _status_from_int(row["status"]),
        }
        existing_id = _find_existing_id(target, "unified_departments", row["id"])
        if existing_id is None:
            target.execute(
                text(
                    """
                    INSERT INTO unified_departments (
                        legacy_id, company_id, parent_id, code, name, sort, status,
                        is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :legacy_id, :company_id, NULL, :code, :name, 0, :status,
                        FALSE, 1, 1
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = existing_id
            target.execute(
                text(
                    """
                    UPDATE unified_departments
                    SET company_id = :company_id,
                        parent_id = NULL,
                        code = :code,
                        name = :name,
                        sort = 0,
                        status = :status,
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )


def _upsert_posts(source: Connection, target: Connection) -> None:
    rows = _fetchall(
        source,
        """
        SELECT id, name, status
        FROM post
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    for row in rows:
        payload = {
            "legacy_id": row["id"],
            "code": _generate_code("POST", row["id"]),
            "name": row["name"],
            "status": _status_from_int(row["status"]),
        }
        existing_id = _find_existing_id(target, "unified_posts", row["id"])
        if existing_id is None:
            target.execute(
                text(
                    """
                    INSERT INTO unified_posts (
                        legacy_id, code, name, sort, status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :legacy_id, :code, :name, 0, :status, FALSE, 1, 1
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = existing_id
            target.execute(
                text(
                    """
                    UPDATE unified_posts
                    SET code = :code,
                        name = :name,
                        sort = 0,
                        status = :status,
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )


def _upsert_roles(source: Connection, target: Connection) -> None:
    rows = _fetchall(
        source,
        """
        SELECT id, name, status
        FROM role
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    for row in rows:
        payload = {
            "legacy_id": row["id"],
            "code": _generate_code("ROLE", row["id"]),
            "name": row["name"],
            "status": _status_from_int(1 if row["status"] == 1 else 0),
        }
        existing_id = _find_existing_id(target, "unified_roles", row["id"])
        if existing_id is None:
            target.execute(
                text(
                    """
                    INSERT INTO unified_roles (
                        legacy_id, code, name, data_scope, status, is_system, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :legacy_id, :code, :name, 'ALL', :status, FALSE, FALSE, 1, 1
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = existing_id
            target.execute(
                text(
                    """
                    UPDATE unified_roles
                    SET code = :code,
                        name = :name,
                        status = :status,
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )


def _upsert_permissions(source: Connection, target: Connection) -> None:
    rows = _fetchall(
        source,
        """
        SELECT id, parent_id, type, name, show_name, code, route, status
        FROM permission
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    parent_map = _legacy_permission_id_map(target)
    for row in rows:
        parent_id = parent_map.get(row["parent_id"]) if row["parent_id"] else None
        payload = {
            "legacy_id": row["id"],
            "parent_id": parent_id,
            "type": _permission_type_from_int(row["type"]),
            "code": row["code"] or _generate_code("PERMISSION", row["id"]),
            "name": row["show_name"] or row["name"],
            "path": row["route"],
            "route_name": row["name"],
            "status": _status_from_int(row["status"]),
        }
        existing_id = _find_existing_id(target, "unified_permissions", row["id"])
        if existing_id is None:
            target.execute(
                text(
                    """
                    INSERT INTO unified_permissions (
                        legacy_id, parent_id, type, code, name, path, route_name, sort,
                        status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :legacy_id, :parent_id, :type, :code, :name, :path, :route_name, 0,
                        :status, FALSE, 1, 1
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = existing_id
            target.execute(
                text(
                    """
                    UPDATE unified_permissions
                    SET parent_id = :parent_id,
                        type = :type,
                        code = :code,
                        name = :name,
                        path = :path,
                        route_name = :route_name,
                        status = :status,
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )
        parent_map = _legacy_permission_id_map(target)


def _upsert_users(source: Connection, target: Connection) -> None:
    department_map = _legacy_department_id_map(target)
    post_map = _legacy_post_id_map(target)
    rows = _fetchall(
        source,
        """
        SELECT id, name, zh_name, tel, password, avatar, dept_id, post_id, status
        FROM system_user
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    for row in rows:
        payload = {
            "legacy_id": row["id"],
            "username": row["name"],
            "password_hash": row["password"],
            "real_name": row["zh_name"] or row["name"],
            "avatar": row["avatar"],
            "phone": row["tel"],
            "department_id": department_map.get(row["dept_id"]),
            "post_id": post_map.get(row["post_id"]),
            "status": _status_from_int(row["status"]),
        }
        existing_id = _find_existing_id(target, "unified_users", row["id"])
        if existing_id is None:
            target.execute(
                text(
                    """
                    INSERT INTO unified_users (
                        legacy_id, username, password_hash, real_name, avatar, phone, department_id,
                        post_id, status, token_version, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :legacy_id, :username, :password_hash, :real_name, :avatar, :phone, :department_id,
                        :post_id, :status, 0, FALSE, 1, 1
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = existing_id
            target.execute(
                text(
                    """
                    UPDATE unified_users
                    SET username = :username,
                        password_hash = :password_hash,
                        real_name = :real_name,
                        avatar = :avatar,
                        phone = :phone,
                        department_id = :department_id,
                        post_id = :post_id,
                        status = :status,
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )


def _replace_relations(
    target: Connection,
    table_name: str,
    rows: Iterable[dict],
    sql: str,
) -> None:
    target.execute(text(f"DELETE FROM {table_name}"))
    for row in rows:
        target.execute(text(sql), row)


def _sync_user_roles(source: Connection, target: Connection) -> None:
    user_map = {
        row["legacy_id"]: row["id"]
        for row in target.execute(
            text(
                """
                SELECT id, legacy_id
                FROM unified_users
                WHERE legacy_id IS NOT NULL AND is_deleted = FALSE
                """
            )
        ).mappings()
    }
    role_map = _legacy_role_id_map(target)
    rows = _fetchall(
        source,
        """
        SELECT user_id, role_id
        FROM user_collect_role
        WHERE deleted = 0
        GROUP BY user_id, role_id
        ORDER BY user_id, role_id
        """,
    )
    payload = [
        {"user_id": user_map[row["user_id"]], "role_id": role_map[row["role_id"]]}
        for row in rows
        if row["user_id"] in user_map and row["role_id"] in role_map
    ]
    _replace_relations(
        target,
        "unified_user_roles",
        payload,
        """
        INSERT INTO unified_user_roles (user_id, role_id, created_by)
        VALUES (:user_id, :role_id, 1)
        """,
    )


def _sync_role_permissions(source: Connection, target: Connection) -> None:
    role_map = _legacy_role_id_map(target)
    permission_map = _legacy_permission_id_map(target)
    rows = _fetchall(
        source,
        """
        SELECT role_id, permission_id
        FROM role_collect_permission
        WHERE deleted = 0
        GROUP BY role_id, permission_id
        ORDER BY role_id, permission_id
        """,
    )
    payload = [
        {
            "role_id": role_map[row["role_id"]],
            "permission_id": permission_map[row["permission_id"]],
        }
        for row in rows
        if row["role_id"] in role_map and row["permission_id"] in permission_map
    ]
    _replace_relations(
        target,
        "unified_role_permissions",
        payload,
        """
        INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
        VALUES (:role_id, :permission_id, 1)
        """,
    )


def _sync_data_permission_rules(source: Connection, target: Connection) -> None:
    role_map = _legacy_role_id_map(target)
    rows = _fetchall(
        source,
        """
        SELECT role_id, resource_type, condition_type, condition_value, remark
        FROM data_permission_rule
        WHERE deleted = 0
        ORDER BY id
        """,
    )
    target.execute(text("DELETE FROM data_permission_rules"))
    for row in rows:
        role_id = role_map.get(row["role_id"])
        if role_id is None:
            continue
        target.execute(
            text(
                """
                INSERT INTO data_permission_rules (
                    role_id, module, scope_type, scope_value, status, remark, created_by, updated_by
                )
                VALUES (
                    :role_id, :module, :scope_type, :scope_value, 'ACTIVE', :remark, 1, 1
                )
                ON CONFLICT (role_id, module) DO UPDATE SET
                    scope_type = EXCLUDED.scope_type,
                    scope_value = EXCLUDED.scope_value,
                    status = 'ACTIVE',
                    remark = EXCLUDED.remark,
                    updated_by = 1
                """
            ),
            {
                "role_id": role_id,
                "module": row["resource_type"] or "*",
                "scope_type": _scope_type_from_legacy(row["condition_type"]),
                "scope_value": row["condition_value"],
                "remark": row["remark"],
            },
        )


def get_source_counts() -> LegacyRowCount:
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    with source_engine.connect() as source:
        return LegacyRowCount(
            companies=source.execute(text("SELECT COUNT(*) FROM company WHERE deleted = 0")).scalar_one(),
            departments=source.execute(text("SELECT COUNT(*) FROM department WHERE deleted = 0")).scalar_one(),
            posts=source.execute(text("SELECT COUNT(*) FROM post WHERE deleted = 0")).scalar_one(),
            roles=source.execute(text("SELECT COUNT(*) FROM role WHERE deleted = 0")).scalar_one(),
            permissions=source.execute(text("SELECT COUNT(*) FROM permission WHERE deleted = 0")).scalar_one(),
            users=source.execute(text("SELECT COUNT(*) FROM system_user WHERE deleted = 0")).scalar_one(),
            data_rules=source.execute(
                text("SELECT COUNT(*) FROM data_permission_rule WHERE deleted = 0")
            ).scalar_one(),
        )


def run_auth_migration() -> None:
    settings = get_settings()
    source_engine = create_engine(settings.source_mysql_url, future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)

    with source_engine.connect() as source, target_engine.begin() as target:
        _upsert_companies(source, target)
        _upsert_departments(source, target)
        _upsert_posts(source, target)
        _upsert_users(source, target)
