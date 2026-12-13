"""Project-closure features: demand identification, buyer identification, email outreach.

All business data here is synthetic; no network or SMTP server is contacted.
"""
from unittest.mock import patch
from urllib.parse import quote

from sqlalchemy import select

from app.core.config import Settings
from app.models import Buyer, Contact, Job
from app.providers.discovery import DuckDuckGoHTML, bing_market, ddg_region
from app.providers.extraction import contact_page_links
from app.providers.web import Page
from app.services.email import OutgoingEmail, _build_message, render_placeholders, send_batch
from app.services.jobs import claim, execute


def search_html(*urls):
    return "".join(
        f'<div class="result"><a class="result__a" href="https://duckduckgo.com/l/?uddg={quote(u, safe="")}">'
        f'Synthetic Marble Co</a><div class="result__snippet">Leading importer and distributor of marble tiles</div></div>'
        for u in urls)


def make_product(client, **overrides):
    payload = {"name": "Marble tiles", "category": "Tiles", "search_keywords": ["marble tiles"],
               "target_countries": [], "status": "active", **overrides}
    return client.post("/api/v1/products", json=payload).json()


async def drain(app, limit=20):
    for _ in range(limit):
        claimed = claim(app.state.sessions)
        if not claimed:
            return
        await execute(app.state.sessions, *claimed, settings=app.state.settings)


# ---------------------------------------------------------------- 1. demand identification

def test_search_locale_covers_any_country():
    assert ddg_region("US") == "us-en"
    assert ddg_region("GB") == "uk-en"
    assert ddg_region("AE") == "xa-en"
    assert ddg_region("KE") == "wt-wt"  # no dedicated region: worldwide + country in query
    assert bing_market("GB") == "gb"


async def test_duckduckgo_uses_country_region(monkeypatch):
    seen = []

    async def capture(url):
        seen.append(url)
        return Page(url, "", 200)
    monkeypatch.setattr("app.providers.discovery.collect", capture)
    await DuckDuckGoHTML().search("marble tiles importer Germany", "DE")
    assert "kl=de-de" in seen[0]


def test_run_searches_every_country_industry_pair(signed_in):
    product = make_product(signed_in)
    run = signed_in.post("/api/v1/discovery/runs", json={
        "product_id": product["id"], "countries": ["US", "DE"],
        "industries": ["Hotel  Chains", "construction contractor", "hotel chains"],
        "policy_acknowledged": True}).json()
    assert run["industries"] == ["hotel chains", "construction contractor"]
    assert run["counts"]["searches_total"] == 4
    pairs = {(q["country"], q["industry"]) for q in run["queries"]}
    assert pairs == {(c, i) for c in ["US", "DE"] for i in ["hotel chains", "construction contractor"]}
    assert all(job["payload"]["industry"] for job in run["jobs"])
    assert any("Germany" in q["query"] and "hotel chains" in q["query"] for q in run["queries"])


def test_run_size_is_bounded(signed_in):
    product = make_product(signed_in)
    countries = ["US", "DE", "FR", "IT", "ES", "NL", "PL", "AE", "SA", "QA", "AU", "CA"]
    response = signed_in.post("/api/v1/discovery/runs", json={
        "product_id": product["id"], "countries": countries,
        "industries": [f"segment {n}" for n in range(6)], "policy_acknowledged": True})
    assert response.status_code == 422
    assert "at most 60" in response.json()["detail"]


async def test_demand_report_ranks_markets_and_industries(signed_in, app, monkeypatch):
    product = make_product(signed_in)

    async def fake_search(self, query, country):
        if country == "US":
            urls = [f"https://us-{n}.example/marble" for n in range(3)]
        else:
            urls = ["https://de-0.example/marble"]
        return Page("https://html.duckduckgo.com/html/?q=t", search_html(*urls), 200)

    async def fake_collect(url):
        if url.startswith("https://de-"):
            return Page(url, "<h1>Synthetic Furniture GmbH</h1><p>We make wooden chairs and dining tables.</p>", 200)
        return Page(url, "<h1>Synthetic Marble Co</h1><p>We import and distribute marble tiles. "
                         "Email sales@us.example for a quotation.</p>", 200)

    monkeypatch.setattr(DuckDuckGoHTML, "search", fake_search)
    monkeypatch.setattr("app.services.jobs.collect", fake_collect)
    signed_in.post("/api/v1/discovery/runs", json={
        "product_id": product["id"], "countries": ["US", "DE"], "industries": ["importer"],
        "max_candidates_per_country": 5, "policy_acknowledged": True})
    await drain(app)

    report = signed_in.get(f"/api/v1/demand/{product['id']}").json()
    by_country = {row["country"]: row for row in report["by_country"]}
    assert by_country["US"]["relevant_companies"] == 3
    assert by_country["US"]["buyers_with_email"] == 3
    assert by_country["DE"]["relevant_companies"] == 0
    assert by_country["US"]["score"] > by_country["DE"]["score"]
    assert report["top_market"]["country"] == "US"
    assert report["by_country"][0]["country"] == "US"
    assert report["by_industry"][0]["industry"] == "importer"
    assert report["summary"]["demand_signals"] == 4  # every snippet says "importer"/"distributor"
    assert report["signal_examples"] and "not a market-size" in report["method"]

    overview = signed_in.get("/api/v1/demand").json()
    row = next(r for r in overview if r["product_id"] == product["id"])
    assert row["top_market"] == "United States" and row["relevant_companies"] == 3
    assert signed_in.get("/api/v1/demand/unknown").status_code == 404


def test_unscanned_product_reports_no_data(signed_in):
    product = make_product(signed_in)
    report = signed_in.get(f"/api/v1/demand/{product['id']}").json()
    assert report["summary"]["level"] == "Not scanned"
    assert report["summary"]["score"] is None and report["top_market"] is None


# ---------------------------------------------------------------- 2. buyer identification

def test_contact_page_links_same_site_only():
    html = ('<a href="/about-us">About</a><a href="https://www.co.example/contact">Contact us</a>'
            '<a href="https://other.example/contact">Contact</a><a href="/files/contact.pdf">PDF</a>'
            '<a href="/contact#form">Contact</a><a href="/kontakt">Kontakt</a>')
    links = contact_page_links(html, "https://co.example/products", limit=3)
    assert links == ["https://www.co.example/contact", "https://co.example/kontakt", "https://co.example/about-us"]


async def test_contact_page_enrichment_finds_email_and_phone(signed_in, app, monkeypatch):
    product = make_product(signed_in)

    async def fake_search(self, query, country):
        return Page("https://html.duckduckgo.com/html/?q=t", search_html("https://acme.example/marble"), 200)

    async def fake_collect(url):
        if url.endswith("/contact-us"):
            return Page(url, "<title>Contact Acme</title><h1>Contact Acme</h1>"
                             "<p>Write to sales@acme.example or call us.</p>"
                             '<a href="tel:+1 415 555 0134">+1 415 555 0134</a>', 200)
        return Page(url, "<h1>Acme Marble Importers</h1><p>Importer of marble tiles for hotels.</p>"
                         '<a href="/contact-us">Contact us</a>', 200)

    monkeypatch.setattr(DuckDuckGoHTML, "search", fake_search)
    monkeypatch.setattr("app.services.jobs.collect", fake_collect)
    signed_in.post("/api/v1/discovery/runs", json={
        "product_id": product["id"], "countries": ["US"], "industries": ["hotel supplier"],
        "max_candidates_per_country": 1, "policy_acknowledged": True})
    await drain(app)

    with app.state.sessions() as db:
        enrich = list(db.scalars(select(Job).where(Job.kind == "enrich_contacts")))
        assert [j.url for j in enrich] == ["https://acme.example/contact-us"]
        assert enrich[0].status == "succeeded"
        buyer = db.scalar(select(Buyer))
        assert buyer.buyer_category == "Hotel Supplier"
        contacts = list(db.scalars(select(Contact).where(Contact.buyer_id == buyer.id)))
        assert any(c.email == "sales@acme.example" for c in contacts)
        assert any(c.phone for c in contacts)

    listed = signed_in.get("/api/v1/buyers").json()[0]
    assert listed["primary_email"] == "sales@acme.example"
    assert listed["primary_phone"]
    assert signed_in.get("/api/v1/buyers?category=Hotel%20Supplier").json()[0]["id"] == listed["id"]
    assert signed_in.get("/api/v1/buyers?category=Other").json() == []
    assert "Hotel Supplier" in signed_in.get("/api/v1/buyers/categories").json()
    detail = signed_in.get(f"/api/v1/buyers/{listed['id']}").json()
    assert any(e["field"] == "contact_email" and e["source_url"].endswith("/contact-us") for e in detail["evidence"])


async def test_no_contact_pages_queued_when_details_present(signed_in, app, monkeypatch):
    product = make_product(signed_in)

    async def fake_search(self, query, country):
        return Page("https://html.duckduckgo.com/html/?q=t", search_html("https://full.example/"), 200)

    async def fake_collect(url):
        return Page(url, "<h1>Full Marble Ltd</h1><p>Marble tiles. info@full.example</p>"
                         '<a href="tel:+44 20 7946 0958">call</a><a href="/contact">Contact</a>', 200)

    monkeypatch.setattr(DuckDuckGoHTML, "search", fake_search)
    monkeypatch.setattr("app.services.jobs.collect", fake_collect)
    signed_in.post("/api/v1/discovery/runs", json={
        "product_id": product["id"], "countries": ["GB"], "industries": ["importer"],
        "max_candidates_per_country": 1, "policy_acknowledged": True})
    await drain(app)
    with app.state.sessions() as db:
        assert not list(db.scalars(select(Job).where(Job.kind == "enrich_contacts")))


# ---------------------------------------------------------------- 3. email integration

def add_buyer(client, name, email=None):
    buyer = client.post("/api/v1/buyers", json={
        "name": name, "country": "US", "website": "https://buyer.example",
        "source_url": "https://buyer.example", "source_excerpt": "Synthetic importer of marble tiles."}).json()
    if email:
        client.post(f"/api/v1/buyers/{buyer['id']}/contacts", json={
            "name": "Pat Lee", "email": email, "role": "Purchasing", "source_url": "https://buyer.example"})
    return buyer


def test_bulk_email_personalises_skips_and_logs(signed_in):
    product = make_product(signed_in)
    with_email = add_buyer(signed_in, "Synthetic Alpha Imports", "pat@alpha.example")
    without_email = add_buyer(signed_in, "Synthetic Beta Traders")
    template = signed_in.get(f"/api/v1/emails/bulk-template?product_id={product['id']}").json()
    assert "{{company}}" in template["subject"] and "{{greeting_name}}" in template["body"]

    sent_items = []

    def fake_batch(items, settings):
        sent_items.extend(items)
        return [(True, "Email sent successfully.") for _ in items]

    body = {"buyer_ids": [with_email["id"], without_email["id"]], "product_id": product["id"],
            "subject": template["subject"], "body": template["body"]}
    with patch("app.api.emails.send_batch", side_effect=fake_batch):
        result = signed_in.post("/api/v1/emails/bulk", json=body).json()
        assert (result["sent"], result["skipped"], result["failed"]) == (1, 1, 0)
        assert sent_items[0].to_email == "pat@alpha.example"
        assert sent_items[0].subject == "Supply of Marble tiles for Synthetic Alpha Imports"
        assert sent_items[0].body.startswith("Dear Pat Lee,")
        assert "{{" not in sent_items[0].body
        skipped = next(r for r in result["results"] if r["buyer_id"] == without_email["id"])
        assert "No email address" in skipped["message"]

        again = signed_in.post("/api/v1/emails/bulk", json=body).json()
        assert again["sent"] == 0 and "Already emailed" in again["results"][0]["message"]

    logs = signed_in.get(f"/api/v1/emails/logs?buyer_id={with_email['id']}").json()
    assert len(logs) == 1 and logs[0]["status"] == "sent"
    detail = signed_in.get(f"/api/v1/buyers/{with_email['id']}").json()
    assert any(e["field"] == "outreach_email" for e in detail["evidence"])


def test_bulk_email_requires_editor(client):
    from tests.conftest import TEST_PASSWORD
    session = client.post("/api/v1/auth/login", json={"email": "viewer@example.com", "password": TEST_PASSWORD}).json()
    client.headers["X-CSRF-Token"] = session["csrf_token"]
    response = client.post("/api/v1/emails/bulk", json={"buyer_ids": ["x"], "subject": "s", "body": "b"})
    assert response.status_code == 403


def test_product_template_and_outreach_status(signed_in):
    product = make_product(signed_in, variety="Carrara White", finish="Polished")
    buyer = add_buyer(signed_in, "Synthetic Gamma Hotels", "buyer@gamma.example")
    data = signed_in.get(f"/api/v1/emails/template?buyer_id={buyer['id']}&product_id={product['id']}").json()
    assert data["subject"] == "Supply of Marble tiles for Synthetic Gamma Hotels"
    assert "Carrara White" in data["body"] and "Polished" in data["body"]
    assert data["product_name"] == "Marble tiles"
    # Test settings have no SMTP password: outreach must not be advertised as enabled.
    assert signed_in.get("/api/v1/settings").json()["outreach_enabled"] is False


def test_unconfigured_smtp_fails_without_network():
    settings = Settings(smtp_password="", _env_file=None)
    results = send_batch([OutgoingEmail("a@example.com", "s", "b"), OutgoingEmail("bad", "s", "b")], settings)
    assert results[0][0] is False and "SMTP_PASSWORD" in results[0][1]
    assert results[1] == (False, "Recipient email address is invalid.")


def test_message_html_is_escaped_and_placeholders_filled():
    settings = Settings(_env_file=None)
    message = _build_message(OutgoingEmail("a@example.com", "Hi", "Hello <b>x</b> & co"), settings)
    html_part = message.get_payload()[1].get_payload(decode=True).decode()
    assert "&lt;b&gt;x&lt;/b&gt; &amp; co" in html_part
    assert render_placeholders("{{ company }} / {{unknown}}", {"company": "Acme"}) == "Acme / {{unknown}}"
