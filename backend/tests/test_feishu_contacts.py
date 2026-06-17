import sys
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.modules.setdefault("pypinyin", SimpleNamespace(lazy_pinyin=lambda *args, **kwargs: []))
sys.modules.setdefault("app.core.security", SimpleNamespace(hash_password=lambda password: f"hashed::{password}"))
sys.modules.setdefault(
    "app.services.feishu_approval",
    SimpleNamespace(
        ensure_feishu_response_success=lambda *args, **kwargs: None,
        get_feishu_client=lambda: SimpleNamespace(),
        require_feishu_enabled=lambda: None,
    ),
)
sys.modules.setdefault("lark_oapi", SimpleNamespace())
sys.modules.setdefault("lark_oapi.api", SimpleNamespace())
sys.modules.setdefault("lark_oapi.api.contact", SimpleNamespace())
sys.modules.setdefault("lark_oapi.api.contact.v3", SimpleNamespace())
sys.modules.setdefault("lark_oapi.api.contact.v3.model", SimpleNamespace())
sys.modules.setdefault(
    "lark_oapi.api.contact.v3.model.children_department_request",
    SimpleNamespace(ChildrenDepartmentRequest=SimpleNamespace(builder=lambda: SimpleNamespace())),
)
sys.modules.setdefault(
    "lark_oapi.api.contact.v3.model.find_by_department_user_request",
    SimpleNamespace(FindByDepartmentUserRequest=SimpleNamespace(builder=lambda: SimpleNamespace())),
)

import app.models  # noqa: F401
from app.db.base import Base
from app.models.auth import UnifiedUser
from app.services import feishu_contacts


def _db_session():
    """Create an isolated in-memory database session for Feishu contact tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def test_sync_feishu_users_to_local_uses_default_password_for_new_users(monkeypatch) -> None:
    """Verify newly created Feishu users receive the expected default password."""
    db = _db_session()
    try:
        monkeypatch.setattr(feishu_contacts, "require_feishu_enabled", lambda: None)
        monkeypatch.setattr(feishu_contacts, "_collect_feishu_users", lambda: [
            {
                "open_id": "ou_001",
                "user_id": "u_001",
                "name": "飞书新人",
                "mobile": "13800000001",
                "email": "newuser@example.com",
                "avatar": None,
            }
        ])
        monkeypatch.setattr(feishu_contacts, "_collect_department_ids", lambda: ["0"])
        monkeypatch.setattr(feishu_contacts, "_paginate_department_children", lambda _department_id: [])
        monkeypatch.setattr(feishu_contacts, "_paginate_department_users", lambda _department_id: [])
        monkeypatch.setattr(feishu_contacts, "_get_default_password", lambda: "123456")

        result = feishu_contacts.sync_feishu_users_to_local(db, operator_id=1)
        user = db.query(UnifiedUser).filter(UnifiedUser.username == result["items"][0]["username"]).one()

        assert result["createdUsers"] == 1
        assert user.password_hash == "hashed::123456"
    finally:
        db.close()
