from types import SimpleNamespace
from datetime import date

from app.services.crm_c import (
    _add_contract_validity_years,
    _format_contract_amount,
    _format_contract_date_cn,
    _money_to_chinese_upper,
    _render_c_contract_content,
    list_c_contract_template_variable_fields,
)


def test_money_to_chinese_upper_formats_common_contract_amounts():
    assert _money_to_chinese_upper("0") == "零元整"
    assert _money_to_chinese_upper("0.05") == "零元伍分"
    assert _money_to_chinese_upper("1.10") == "壹元壹角"
    assert _money_to_chinese_upper("1001") == "壹仟零壹元整"
    assert _money_to_chinese_upper("1234.56") == "壹仟贰佰叁拾肆元伍角陆分"
    assert _money_to_chinese_upper("100010001.01") == "壹亿零壹万零壹元零壹分"


def test_format_contract_amount_rounds_to_two_decimal_places():
    assert _format_contract_amount("12.345") == "12.35"


def test_contract_validity_end_date_is_inclusive():
    assert _add_contract_validity_years(date(2026, 6, 2), 1) == date(2027, 6, 1)
    assert _add_contract_validity_years(date(2024, 2, 29), 1) == date(2025, 2, 27)
    assert _format_contract_date_cn(date(2026, 6, 2)) == "2026年6月2日"


def test_render_c_contract_content_replaces_amount_upper():
    template = SimpleNamespace(
        content=(
            "费用：{{amount}} 元（大写：{{amountUpper}}）。"
            "有效期：{{contractValidityYears}}年，"
            "{{contractStartYear}}年{{contractStartMonth}}月{{contractStartDay}}日至"
            "{{contractEndYear}}年{{contractEndMonth}}月{{contractEndDay}}日。"
        )
    )
    payload = SimpleNamespace(
        special_terms=None,
        customer_name="张三",
        id_card_no="",
        sex="1",
        student_region_type="MAIN_CITY",
        is_employed=True,
        phone="13800000000",
        wechat="",
        address="",
        education="",
        amount=1234.56,
    )
    product = SimpleNamespace(product_name="消防培训", sale_price=2000)

    content = _render_c_contract_content(
        template,
        payload,
        product,
        "消防设施操作员",
        contract_no="CCT202606020001",
    )

    assert "费用：1234.56 元（大写：壹仟贰佰叁拾肆元伍角陆分）。" in content
    assert "有效期：1年，" in content


def test_template_variable_fields_include_amount_upper():
    groups = list_c_contract_template_variable_fields()
    contract_fields = next(group["fields"] for group in groups if group["group"] == "合同信息")

    assert any(field["code"] == "amountUpper" and field["name"] == "合同金额大写" for field in contract_fields)
    assert any(field["code"] == "contractStartDateCn" and field["name"] == "协议开始日期" for field in contract_fields)
    assert any(field["code"] == "contractEndDateCn" and field["name"] == "协议结束日期" for field in contract_fields)
