from urllib.parse import quote

import pytest
from sqlalchemy import func, select

from app.models import Buyer, DiscoveryCandidate, Job, RawRecord
from app.providers.discovery import BingHTML, DuckDuckGoHTML
from app.providers.web import CollectionError, Page
from app.services.jobs import claim, execute


def start(signed_in, product_payload, countries=None, limit=2):
    product = signed_in.post("/api/v1/products", json=product_payload).json()
    return signed_in.post("/api/v1/discovery/runs", json={
        "product_id": product["id"], "countries": countries or ["IN", "GB"],
        "max_candidates_per_country": limit, "policy_acknowledged": True})


def search_html(url="https://synthetic.example/products"):
    return f'<div class="result"><a class="result__a" href="https://duckduckgo.com/l/?uddg={quote(url, safe="")}">Synthetic Stone</a><div class="result__snippet">Granite slabs distributor</div></div>'


def test_product_only_creates_both_country_searches(signed_in, product_payload):
    response = start(signed_in, product_payload)
    assert response.status_code == 202
    run = response.json()
    assert run["countries"] == ["IN", "GB"]
    assert run["counts"]["searches_total"] == 4
    assert all(job["url"] is None and job["kind"] == "search_product" for job in run["jobs"])
    assert any("India" in query["query"] for query in run["queries"])
    assert any("United Kingdom" in query["query"] for query in run["queries"])
    again = signed_in.post("/api/v1/discovery/runs", json={"product_id": run["product_id"],
        "countries": ["GB", "IN"], "policy_acknowledged": True})
    assert again.json()["id"] == run["id"]
    assert signed_in.get("/api/v1/discovery/provider").json()["requires_key"] is False


def test_rejects_unconfigured_product_and_invalid_countries(signed_in, product_payload):
    product_payload["status"] = "draft"
    assert start(signed_in, product_payload).status_code == 422
    product_payload["status"], product_payload["search_keywords"] = "active", []
    assert start(signed_in, product_payload).status_code == 422
    product_payload["search_keywords"], product_payload["target_countries"] = ["granite slabs"], ["GB"]
    assert start(signed_in, product_payload, ["IN"]).status_code == 422
    assert start(signed_in, product_payload, ["GB", "GB"]).status_code == 422


def test_discovery_auth_and_policy(signed_in, client, product_payload):
    product = signed_in.post("/api/v1/products", json=product_payload).json()
    body = {"product_id": product["id"], "countries": ["IN"], "policy_acknowledged": False}
    assert signed_in.post("/api/v1/discovery/runs", json=body).status_code == 422
    signed_in.post("/api/v1/auth/logout")
    assert client.get("/api/v1/discovery/runs").status_code == 401


def test_readonly_cannot_start_discovery(client, product_payload):
    from tests.conftest import TEST_PASSWORD
    session = client.post("/api/v1/auth/login", json={"email": "viewer@example.com", "password": TEST_PASSWORD}).json()
    client.headers["X-CSRF-Token"] = session["csrf_token"]
    assert client.get("/api/v1/discovery/runs").status_code == 200
    assert client.post("/api/v1/discovery/runs", json={"product_id": "unknown", "countries": ["IN"],
        "policy_acknowledged": True}).status_code == 403


async def test_http_202_is_visible_search_unavailability(monkeypatch):
    async def unavailable(url):
        raise CollectionError("Source returned HTTP 202; collection stopped.")
    monkeypatch.setattr("app.providers.discovery.collect", unavailable)
    with pytest.raises(CollectionError, match="unavailable search coverage"):
        await DuckDuckGoHTML().search("granite slabs India", "IN")


def test_real_result_parser_unwraps_urls_and_rejects_internal():
    provider = DuckDuckGoHTML()
    page = Page("https://html.duckduckgo.com/html/?q=test", search_html(), 200)
    assert provider.parse(page)[0].url == "https://synthetic.example/products"
    with pytest.raises(CollectionError):
        provider.parse(Page(page.url, search_html("http://127.0.0.1"), 200))
    with pytest.raises(CollectionError):
        provider.parse(Page(page.url, '<form id="challenge-form">Challenge</form>', 200))
    assert provider.parse(Page(page.url, '<div class="no-results">Nothing found</div>', 200)) == []


async def test_product_search_to_evidence_both_countries(signed_in, app, product_payload, monkeypatch):
    async def fake_search(self, query, country):
        return Page("https://html.duckduckgo.com/html/?q=test", search_html(f"https://synthetic-{country.lower()}.example/products"), 200)

    async def fake_collect(url):
        return Page(url, "<h1>Synthetic Stone</h1><p>We distribute granite slabs. contact@example.com</p>", 200)

    monkeypatch.setattr(DuckDuckGoHTML, "search", fake_search)
    monkeypatch.setattr("app.services.jobs.collect", fake_collect)
    run = start(signed_in, product_payload).json()
    for _ in range(10):
        claimed = claim(app.state.sessions)
        if not claimed:
            break
        await execute(app.state.sessions, *claimed, settings=app.state.settings)
    result = signed_in.get(f'/api/v1/discovery/runs/{run["id"]}').json()
    assert result["status"] == "completed"
    assert result["counts"]["collected"] == 2
    assert {c["country"] for c in result["candidates"]} == {"IN", "GB"}
    for candidate in result["candidates"]:
        buyer = signed_in.get(f'/api/v1/buyers/{candidate["buyer_id"]}').json()
        assert buyer["verification_state"] == "NOT_VERIFIED"
        assert buyer["activity_status"] == "Unknown"
        assert any(e["field"] == "discovery_provenance" for e in buyer["evidence"])
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Buyer)) == 2
        assert db.scalar(select(func.count()).select_from(RawRecord).where(RawRecord.method == "public_search")) == 4


async def test_irrelevant_page_not_promoted(signed_in, app, product_payload, monkeypatch):
    async def fake_search(self, query, country):
        return Page("https://html.duckduckgo.com/html/", search_html(), 200)

    async def unrelated(url):
        return Page(url, "<h1>Synthetic furniture shop</h1><p>We sell upholstered chairs and wooden tables.</p>", 200)

    monkeypatch.setattr(DuckDuckGoHTML, "search", fake_search)
    monkeypatch.setattr("app.services.jobs.collect", unrelated)
    run = start(signed_in, product_payload, ["IN"]).json()
    for _ in range(5):
        claimed = claim(app.state.sessions)
        if claimed:
            await execute(app.state.sessions, *claimed, settings=app.state.settings)
    result = signed_in.get(f'/api/v1/discovery/runs/{run["id"]}').json()
    assert result["counts"]["rejected"] == 1
    assert result["candidates"][0]["buyer_id"] is None
    assert signed_in.get("/api/v1/buyers").json() == []


async def test_provider_blocked_visible_not_empty_success(signed_in, app, product_payload, monkeypatch):
    async def blocked(self, query, country):
        raise CollectionError("Search provider presented an access challenge. No bypass attempted.")
    # Every provider in the fallback chain must fail before a search job is reported failed.
    monkeypatch.setattr(DuckDuckGoHTML, "search", blocked)
    monkeypatch.setattr(BingHTML, "search", blocked)
    run = start(signed_in, product_payload, ["GB"]).json()
    for _ in range(2):
        await execute(app.state.sessions, *claim(app.state.sessions), settings=app.state.settings)
    result = signed_in.get(f'/api/v1/discovery/runs/{run["id"]}').json()
    assert result["status"] == "failed"
    assert result["counts"]["candidates"] == 0
    assert all("challenge" in j["error"] for j in result["jobs"])


async def test_marketplace_exclusion_candidate_caps_and_replay(signed_in, app, product_payload, monkeypatch):
    async def fake_search(self, query, country):
        html = search_html("https://indiamart.com/stone") + search_html("https://one.example") + search_html("https://two.example")
        return Page("https://html.duckduckgo.com/html/", html, 200)
    monkeypatch.setattr(DuckDuckGoHTML, "search", fake_search)
    run = start(signed_in, product_payload, ["IN"], 1).json()
    claimed = claim(app.state.sessions)
    await execute(app.state.sessions, *claimed, settings=app.state.settings)
    await execute(app.state.sessions, *claimed, settings=app.state.settings)
    with app.state.sessions() as db:
        candidates = list(db.scalars(select(DiscoveryCandidate)))
        assert len(candidates) == 2
        assert sum(c.status == "queued" for c in candidates) == 1
        assert db.scalar(select(func.count()).select_from(Job).where(Job.kind == "collect_website")) == 1
    assert signed_in.get(f'/api/v1/discovery/runs/{run["id"]}').json()["counts"]["rejected"] == 1