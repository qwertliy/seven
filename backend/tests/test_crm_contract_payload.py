from app.schemas.crm import ContractCreateRequest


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

