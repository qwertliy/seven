from app.api.admin.departments import _build_department_leader_id_fallbacks
from app.models.auth import UnifiedDepartment, UnifiedUser


def test_build_department_leader_id_fallbacks_uses_unique_active_name_match() -> None:
    department = UnifiedDepartment(
        id=1,
        code="SALES",
        name="销售部",
        leader="张三",
        sort=1,
        status="ACTIVE",
        is_deleted=False,
    )
    user = UnifiedUser(
        id=101,
        username="zhangsan",
        password_hash="hashed",
        real_name="张三",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )

    assert _build_department_leader_id_fallbacks([department], [user]) == {1: 101}


def test_build_department_leader_id_fallbacks_skips_ambiguous_name_match() -> None:
    department = UnifiedDepartment(
        id=2,
        code="OPS",
        name="运营部",
        leader="李四",
        sort=1,
        status="ACTIVE",
        is_deleted=False,
    )
    user_a = UnifiedUser(
        id=201,
        username="lisi-a",
        password_hash="hashed",
        real_name="李四",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    user_b = UnifiedUser(
        id=202,
        username="lisi-b",
        password_hash="hashed",
        real_name="李四",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )

    assert _build_department_leader_id_fallbacks([department], [user_a, user_b]) == {}
