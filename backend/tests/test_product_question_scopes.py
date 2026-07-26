import pytest
from unittest.mock import Mock

from app.core.exceptions import AppError
from app.schemas.product import CourseSkuCreateRequest
from app.services.product_skus import validate_sku_payload


def _payload(**overrides):
    values = {
        "skuName": "基础题库权限",
        "category": "QUESTION_BANK",
        "certificateIds": [1],
        "deliveryTemplate": "IMMEDIATE_OPEN",
        "saleMode": "BUNDLE_ONLY",
        "status": "DRAFT",
        "questionScopeType": "NORMAL",
    }
    values.update(overrides)
    return CourseSkuCreateRequest.model_validate(values)


def test_question_bank_sku_requires_structured_question_scope_type():
    """题库SKU必须明确声明普通题、冲刺题或混合题范围。"""
    payload = _payload(questionScopeType=None)
    with pytest.raises(AppError, match="题库SKU必须配置题目范围类型"):
        validate_sku_payload(Mock(), payload)


def test_question_bank_sku_accepts_normal_question_scope_type():
    """普通题库SKU可以通过题目范围基础校验。"""
    validate_sku_payload(Mock(), _payload(questionScopeType="NORMAL"))
