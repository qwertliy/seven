from app.schemas.crm import ContractCreateRequest
from app.services.crm import serialize_contract_entity


class ContractEntityStub:
    """Minimal contract entity object for serializer regression coverage."""

    id = 1
    entity_code = "QDPEL000001"
    entity_type = "INDIVIDUAL"
    entity_name = "mzl"
    enterprise_id = None
    person_name = "mzl"
    person_phone = "19112306408"
    person_id_type = "ID_CARD"
    person_id_no = "110101199001010011"
    organization_name = None
    organization_credit_code = None
    contact_name = "mzl"
    contact_phone = "19112306408"
    source_type = "CRM_CONTRACT"
    source_id = None
    legacy_channel_id = None
    status = "ACTIVE"
    owner_id = 1
    remark = None
    created_at = None
    updated_at = None


def test_contract_create_allows_inline_individual_entity_without_entity_type():
    """Ensure contract creation can infer inline individual entity type from subjectType."""
    payload = ContractCreateRequest(
        contractName="mzl渠道",
        contractType="渠道合同",
        subjectType="INDIVIDUAL",
        validityYears=2,
        autoRenew=False,
        attachments=[
            {
                "name": "qqq.png",
                "key": "jhedu/crm/contract/2026/06/02/test.png",
                "size": 2758,
                "type": "image/png",
            }
        ],
        products=[
            {
                "productId": 21,
                "productPrice": 8800,
                "contractPrice": 8000,
            }
        ],
        entityPayload={
            "personName": "mzl",
            "personPhone": "19112306408",
        },
        currency="CNY",
        status="DRAFT",
    )

    assert payload.subject_type == "INDIVIDUAL"
    assert payload.entity_payload is not None
    assert payload.entity_payload.entity_type is None
    assert payload.entity_payload.person_name == "mzl"


def test_serialize_contract_entity_uses_contract_entity_fields_only():
    """Ensure contract entity serialization does not access invoice application fields."""
    result = serialize_contract_entity(ContractEntityStub())

    assert result is not None
    assert result["personIdNo"] == "110101199001010011"
    assert result["sourceId"] is None
    assert "invoiceTitle" not in result
