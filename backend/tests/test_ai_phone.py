import base64

from app.services import ai_phone


def test_encrypt_password_builds_cryptojs_payload() -> None:
    """Verify AI phone login encryption builds the expected CryptoJS-style payload."""
    payload = ai_phone._encrypt_password(
        "secret",
        "重庆瀚联教育科技有限公司",
        "13629767687",
    )

    assert set(payload) == {"encrypted", "timestamp", "nonce", "signature"}
    decoded = base64.b64decode(str(payload["encrypted"]))
    assert decoded.startswith(b"Salted__")
    assert isinstance(payload["timestamp"], int)
    assert len(str(payload["nonce"])) == 32
    assert len(str(payload["signature"])) == 32


def test_build_ai_user_payload_extracts_required_fields() -> None:
    """Verify AI phone employee fields are normalized for the frontend detail modal."""
    item = {
        "name": "张三",
        "userId": 1001,
        "status": 1,
        "appUsers": [
            {
                "userName": "zhangsan@corp",
                "nickName": "张三账号",
                "mobile": "13629767687",
            }
        ],
        "adminUsers": [{"roleName": "主管", "roleId": "supervisor"}],
        "departments": [{"departmentName": "销售部"}],
    }

    payload = ai_phone._build_ai_user_payload(item)

    assert payload["employeeName"] == "张三"
    assert payload["employeeId"] == 1001
    assert payload["appAccount"] == "zhangsan@corp"
    assert payload["mobile"] == "13629767687"
    assert payload["position"] == "主管、supervisor"
    assert payload["department"] == "销售部"
    assert payload["statusText"] == "正常"


def test_extract_list_items_accepts_empty_list() -> None:
    """Verify an empty AI phone employee page is treated as a valid list response."""
    response = {
        "err": None,
        "data": {
            "list": [],
            "pagination": {
                "pageNo": 1,
                "pageSize": 20,
                "total": 0,
            },
        },
    }

    assert ai_phone._extract_list_items(response) == []
