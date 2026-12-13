from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy import select

from app.models import Buyer, Evidence


def test_intake_match_contact_and_idempotency(signed_in, buyer_payload, product_payload):
    product = signed_in.post("/api/v1/products", json=product_payload)
    assert product.status_code == 201
    first = signed_in.post("/api/v1/buyers", json=buyer_payload)
    assert first.status_code == 201
    buyer = first.json()
    assert buyer["priority"] == "C"
    assert buyer["verification_state"] == "NOT_VERIFIED"
    assert buyer["activity_status"] == "Unknown"
    assert buyer["matches"][0]["level"] == "Medium"
    assert buyer["assessment"]["outreach_ready"] is False
    assert buyer["evidence"][0]["source_url"] == buyer_payload["source_url"]
    assert signed_in.post("/api/v1/buyers", json=buyer_payload).json()["id"] == buyer["id"]
    contact = {"email": "test@example.com", "source_url": buyer_payload["source_url"]}
    result = signed_in.post(f'/api/v1/buyers/{buyer["id"]}/contacts', json=contact)
    assert result.status_code == 201
    assert result.json()["email_status"] == "Unknown"
    assert signed_in.post(f'/api/v1/buyers/{buyer["id"]}/contacts', json=contact).status_code == 409
    assert len(signed_in.get("/api/v1/buyers").json()) == 1


def test_no_matching_without_source_keyword(signed_in, buyer_payload, product_payload):
    signed_in.post("/api/v1/products", json=product_payload)
    buyer_payload["description"] = "granite slabs"
    buyer_payload["source_excerpt"] = "No product-specific information available in this fixture."
    buyer = signed_in.post("/api/v1/buyers", json=buyer_payload).json()
    assert buyer["matches"] == []
    assert buyer["priority"] == "D"


def test_similar_names_and_shared_domains_do_not_merge(signed_in, buyer_payload, product_payload):
    signed_in.post("/api/v1/products", json=product_payload)
    one = signed_in.post("/api/v1/buyers", json=buyer_payload).json()
    buyer_payload["name"] = "Synthetic Test Stones Ltd"
    two = signed_in.post("/api/v1/buyers", json=buyer_payload).json()
    assert one["id"] != two["id"]
    assert two["priority"] == "D"
    assert "duplicate review" in two["assessment"]["missing_fields"]


def test_missing_source_and_forged_verification_rejected(signed_in, buyer_payload):
    buyer_payload["source_excerpt"] = ""
    assert signed_in.post("/api/v1/buyers", json=buyer_payload).status_code == 422
    buyer_payload["source_excerpt"] = "Enough text for source evidence"
    buyer_payload["verification_state"] = "VERIFIED"
    assert signed_in.post("/api/v1/buyers", json=buyer_payload).status_code == 422


def test_stale_evidence_blocks_qualification(signed_in, app, buyer_payload, product_payload):
    signed_in.post("/api/v1/products", json=product_payload)
    buyer = signed_in.post("/api/v1/buyers", json=buyer_payload).json()
    with app.state.sessions() as db:
        for evidence in db.scalars(select(Evidence)):
            evidence.collected_at = "2000-01-01T00:00:00+00:00"
        db.commit()
    result = signed_in.post(f'/api/v1/buyers/{buyer["id"]}/assess').json()
    assert result["priority"] == "D"
    assert "fresh source evidence" in result["assessment"]["missing_fields"]


def test_rules_are_versioned_and_groq_is_optional(signed_in, buyer_payload):
    old = signed_in.get("/api/v1/settings/rules").json()["version"]
    result = signed_in.put("/api/v1/settings/rules", json={"stale_days": 30})
    assert result.status_code == 200
    assert result.json()["version"] != old
    buyer = signed_in.post("/api/v1/buyers", json=buyer_payload).json()
    assert signed_in.post(f'/api/v1/buyers/{buyer["id"]}/ai-summary').status_code == 503


def test_export_thirteen_sheets_and_formula_injection(signed_in, buyer_payload):
    buyer_payload["name"] = '=HYPERLINK("https://evil.example")'
    signed_in.post("/api/v1/buyers", json=buyer_payload)
    response = signed_in.get("/api/v1/exports/workbook")
    assert response.status_code == 200
    book = load_workbook(BytesIO(response.content))
    assert len(book.sheetnames) == 13
    cell = book["02_Buyer_Master"]["B2"]
    assert cell.data_type == "s"
    assert cell.value.startswith("'=")
    assert book["06_Capacity_Analysis"].max_row == 1
    assert book["10_Email_Queue"].max_row == 1


def test_filters_and_audit(signed_in, buyer_payload, app):
    signed_in.post("/api/v1/buyers", json=buyer_payload)
    assert len(signed_in.get("/api/v1/buyers?country=IN").json()) == 0
    assert len(signed_in.get("/api/v1/buyers?q=Synthetic").json()) == 1
    assert signed_in.get("/api/v1/dashboard").json()["countries"]["GB"] == 1
    assert "buyer.intake" in [a["action"] for a in signed_in.get("/api/v1/audit").json()]
    with app.state.sessions() as db:
        assert db.scalar(select(Buyer)).source_record_id


def test_new_contact_does_not_revive_stale_product_evidence(signed_in, app, buyer_payload, product_payload):
    signed_in.post("/api/v1/products", json=product_payload)
    buyer = signed_in.post("/api/v1/buyers", json=buyer_payload).json()
    with app.state.sessions() as db:
        for evidence in db.scalars(select(Evidence)):
            evidence.collected_at = "2000-01-01T00:00:00+00:00"
        db.commit()
    signed_in.post(f'/api/v1/buyers/{buyer["id"]}/contacts', json={
        "email": "new@example.com", "source_url": "https://example.com/contact"})
    result = signed_in.get(f'/api/v1/buyers/{buyer["id"]}').json()
    assert result["priority"] == "D"
    assert result["matches"] == []


def test_product_changes_flag_old_assessment(signed_in, buyer_payload, product_payload):
    product = signed_in.post("/api/v1/products", json=product_payload).json()
    buyer = signed_in.post("/api/v1/buyers", json=buyer_payload).json()
    product_payload["status"] = "archived"
    signed_in.patch(f'/api/v1/products/{product["id"]}', json=product_payload)
    stale = signed_in.get(f'/api/v1/buyers/{buyer["id"]}').json()
    assert stale["assessment"]["assessment_stale"] is True
    fresh = signed_in.post(f'/api/v1/buyers/{buyer["id"]}/assess').json()
    assert fresh["matches"] == []


def test_create_contact_with_phone_and_evidence(signed_in, buyer_payload):
    buyer = signed_in.post("/api/v1/buyers", json=buyer_payload).json()
    b_id = buyer["id"]

    res = signed_in.post(f"/api/v1/buyers/{b_id}/contacts", json={
        "name": "Shweta Patel",
        "role": "Manager",
        "phone": "+91-8047633011",
        "source_url": "https://example.com/contact"
    })
    assert res.status_code == 201
    contact = res.json()
    assert contact["name"] == "Shweta Patel"
    assert contact["role"] == "Manager"
    assert contact["phone"] == "+91-8047633011"
    assert contact["email"] is None

    detail = signed_in.get(f"/api/v1/buyers/{b_id}").json()
    assert len(detail["contacts"]) == 1
    assert any(e["field"] == "contact_phone" and e["value"] == "+91-8047633011" for e in detail["evidence"])

    bad = signed_in.post(f"/api/v1/buyers/{b_id}/contacts", json={
        "name": "Unknown Person",
        "source_url": "https://example.com/contact"
    })
    assert bad.status_code == 422


def test_global_countries_support(signed_in, buyer_payload, product_payload):
    # Valid global country codes (US, AE, DE) are accepted
    buyer_payload["country"] = "US"
    buyer_payload["name"] = "Pacific Natural Stone LLC"
    buyer_payload["source_url"] = "https://pacificnaturalstone.example.com/about"
    res = signed_in.post("/api/v1/buyers", json=buyer_payload)
    assert res.status_code == 201
    buyer = res.json()
    assert buyer["country"] == "US"

    # Invalid country codes are rejected
    buyer_payload["country"] = "INVALID"
    bad_res = signed_in.post("/api/v1/buyers", json=buyer_payload)
    assert bad_res.status_code == 422

    # Products can target global markets
    product_payload["target_countries"] = ["US", "AE", "IN"]
    prod_res = signed_in.post("/api/v1/products", json=product_payload)
    assert prod_res.status_code == 201
    product = prod_res.json()
    assert "US" in product["target_countries"]
    assert "AE" in product["target_countries"]

    # Dashboard aggregates country counts dynamically
    dash = signed_in.get("/api/v1/dashboard").json()
    assert dash["countries"].get("US", 0) >= 1