import socket

import aiohttp
import pytest
from aiohttp.abc import AbstractResolver
from sqlalchemy import func, select

from app.core.security import future
from app.models import Buyer, Job, RawRecord
from app.providers.extraction import extract
from app.providers.web import (
    CollectionError,
    Page,
    PublicResolver,
    RetryableCollectionError,
    retry_delay,
    validate_url,
)
from app.services.jobs import claim, execute


@pytest.mark.parametrize("url", [
    "http://127.0.0.1", "http://127.1", "http://2130706433", "http://0177.0.0.1",
    "http://0x7f000001", "http://[::1]", "http://[::ffff:127.0.0.1]", "http://10.0.0.1",
    "http://169.254.169.254", "http://localhost", "http://host.local", "file:///etc/passwd",
    "https://example.com:8443", "https://user:pass@example.com", "http://127.0.0.1.",
])
def test_blocks_unsafe_hosts(url):
    with pytest.raises(CollectionError):
        validate_url(url)


class FakeResolver(AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_INET):
        return [{"hostname": host, "host": address, "port": port,
                 "family": socket.AF_INET, "proto": 0, "flags": 0}
                for address in ["93.184.216.34", "127.0.0.1"]]

    async def close(self):
        pass


async def test_actual_connector_rejects_mixed_public_private_dns():
    connector = aiohttp.TCPConnector(resolver=PublicResolver(FakeResolver()), use_dns_cache=False)
    try:
        with pytest.raises(CollectionError):
            await connector._resolve_host("synthetic.example", 443)
    finally:
        await connector.close()


def test_extract_missing_malformed_and_published_contacts():
    with pytest.raises(CollectionError):
        extract("<html></html>")
    result = extract('<h1>Synthetic Stone</h1><p>Granite slabs and natural stone surfaces<p>test@example.com<script>bad@evil.com</script>')
    assert result.name == "Synthetic Stone"
    assert result.emails == ["test@example.com"]
    assert "bad@evil.com" not in result.text


def test_queue_permission_and_idempotency(signed_in):
    request = {"url": "https://example.com", "country": "GB", "terms_confirmed": True}
    first = signed_in.post("/api/v1/jobs", json=request)
    assert first.status_code == 202
    assert signed_in.post("/api/v1/jobs", json=request).json()["id"] == first.json()["id"]
    request["terms_confirmed"] = False
    assert signed_in.post("/api/v1/jobs", json=request).status_code == 422
    request["terms_confirmed"], request["url"] = True, "http://127.0.0.1"
    assert signed_in.post("/api/v1/jobs", json=request).status_code == 422


async def test_job_pipeline_retains_raw_and_no_duplicate_on_replay(signed_in, app, monkeypatch):
    async def fake_collect(url):
        return Page(url, "<h1>Synthetic Stone</h1><p>We offer granite slabs. Contact test@example.com</p>", 200)
    monkeypatch.setattr("app.services.jobs.collect", fake_collect)
    signed_in.post("/api/v1/jobs", json={"url": "https://example.com", "country": "GB", "terms_confirmed": True})
    claimed = claim(app.state.sessions)
    assert claim(app.state.sessions) is None
    await execute(app.state.sessions, *claimed)
    with app.state.sessions() as db:
        job = db.get(Job, claimed[0])
        assert job.status == "succeeded"
        assert job.records_successful == 1
        assert db.get(RawRecord, job.raw_record_id).status == "promoted"
        assert db.scalar(select(func.count()).select_from(Buyer)) == 1
    await execute(app.state.sessions, *claimed)
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Buyer)) == 1


async def test_refresh_updates_existing_buyer_without_duplicating(signed_in, app, buyer_payload, monkeypatch):
    no_website = {**buyer_payload, "website": None}
    no_website_id = signed_in.post("/api/v1/buyers", json=no_website).json()["id"]
    assert signed_in.post(f"/api/v1/buyers/{no_website_id}/refresh").status_code == 422

    buyer_id = signed_in.post("/api/v1/buyers", json=buyer_payload).json()["id"]

    async def fake_collect(_url):
        return Page("https://example.com", "<h1>Synthetic Test Stone</h1>"
                    "<p>Updated granite slabs range. New contact: sales@example.com</p>", 200)
    monkeypatch.setattr("app.services.jobs.collect", fake_collect)
    response = signed_in.post(f"/api/v1/buyers/{buyer_id}/refresh")
    assert response.status_code == 202
    same_job = signed_in.post(f"/api/v1/buyers/{buyer_id}/refresh").json()
    assert same_job["id"] == response.json()["id"]  # duplicate refresh requests reuse the pending job
    claimed = claim(app.state.sessions)
    await execute(app.state.sessions, *claimed)
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Buyer)) == 2
        job = db.get(Job, claimed[0])
        assert job.status == "succeeded"
        assert job.buyer_id == buyer_id
    detail = signed_in.get(f"/api/v1/buyers/{buyer_id}").json()
    assert any(c["email"] == "sales@example.com" for c in detail["contacts"])
    assert any(e["field"] == "refreshed_observation" for e in detail["evidence"])


async def test_source_failure_does_not_cancel_other_jobs(signed_in, app, monkeypatch):
    async def blocked(_url):
        raise CollectionError("robots.txt does not permit this collection.")
    monkeypatch.setattr("app.services.jobs.collect", blocked)
    for url in ["https://example.com", "https://example.org"]:
        signed_in.post("/api/v1/jobs", json={"url": url, "country": "IN", "terms_confirmed": True})
    claimed = claim(app.state.sessions)
    await execute(app.state.sessions, *claimed)
    with app.state.sessions() as db:
        assert db.get(Job, claimed[0]).status == "failed"
    assert claim(app.state.sessions) is not None


async def test_stale_lease_never_fetches(signed_in, app, monkeypatch):
    async def unexpected(_url):
        pytest.fail("Stale worker must not issue a network request")
    monkeypatch.setattr("app.services.jobs.collect", unexpected)
    signed_in.post("/api/v1/jobs", json={"url": "https://example.com", "country": "IN", "terms_confirmed": True})
    job_id, _token = claim(app.state.sessions)
    await execute(app.state.sessions, job_id, "stale-token")


async def test_retry_after_and_expired_lease_recovery(signed_in, app, monkeypatch):
    async def limited(_url):
        raise RetryableCollectionError("Rate limited", retry_after=3600)
    monkeypatch.setattr("app.services.jobs.collect", limited)
    signed_in.post("/api/v1/jobs", json={"url": "https://example.com", "country": "IN", "terms_confirmed": True})
    job_id, token = claim(app.state.sessions)
    await execute(app.state.sessions, job_id, token)
    with app.state.sessions() as db:
        job = db.get(Job, job_id)
        assert job.status == "queued"
        assert job.available_at > future(minutes=59)
        job.status, job.lease_until, job.available_at = "running", future(seconds=-1), future(seconds=-1)
        db.commit()
    reclaimed = claim(app.state.sessions)
    assert reclaimed[0] == job_id
    assert reclaimed[1] != token


def test_retry_delay_parsing():
    assert retry_delay("120") == 120
    assert retry_delay("invalid") == 0
    assert retry_delay(None) == 0
    with pytest.raises(CollectionError):
        retry_delay("999999999")


async def test_dns_rebinding_is_checked_on_every_connector_resolution():
    class RebindingResolver(FakeResolver):
        calls = 0

        async def resolve(self, host, port=0, family=socket.AF_INET):
            self.calls += 1
            records = await super().resolve(host, port, family)
            return records[:1] if self.calls == 1 else records[1:]

    connector = aiohttp.TCPConnector(resolver=PublicResolver(RebindingResolver()), use_dns_cache=False)
    try:
        assert (await connector._resolve_host("synthetic.example", 443))[0]["host"] == "93.184.216.34"
        with pytest.raises(CollectionError):
            await connector._resolve_host("synthetic.example", 443)
    finally:
        await connector.close()


def test_extract_person_role_and_phone():
    html = """
    <html>
      <head><title>Stone Works Ltd</title></head>
      <body>
        <h1>Stone Works Ltd</h1>
        <p>Premium granite and marble surfaces.</p>
        <div class="reach-us">
          <p>Shweta Patel (Manager)</p>
          <span id="pns_details">Call 08047633011</span>
        </div>
      </body>
    </html>
    """
    res = extract(html)
    assert res.name == "Stone Works Ltd"
    assert res.phone == "08047633011"
    assert len(res.contacts) == 1
    assert res.contacts[0].name == "Shweta Patel"
    assert res.contacts[0].role == "Manager"
    assert res.contacts[0].phone == "08047633011"


def test_extract_jsonld_contacts():
    html = """
    <html>
      <head>
        <title>Granite World</title>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "LocalBusiness",
          "name": "Granite World",
          "telephone": "+91-8047522475",
          "email": "contact@graniteworld.example"
        }
        </script>
      </head>
      <body>
        <h1>Granite World</h1>
        <p>Natural stone suppliers and wholesalers across India.</p>
      </body>
    </html>
    """
    res = extract(html)
    assert res.name == "Granite World"
    assert res.phone == "+91-8047522475"
    assert len(res.contacts) == 1
    assert res.contacts[0].email == "contact@graniteworld.example"
    assert res.contacts[0].phone == "+91-8047522475"


def test_extract_social_links_and_address():
    html = """
    <!doctype html>
    <html>
      <head>
        <title>Imperial Stone Group</title>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "Organization",
          "name": "Imperial Stone Group",
          "address": {
            "@type": "PostalAddress",
            "streetAddress": "Unit 10, 715 North Circular Road",
            "addressLocality": "London",
            "postalCode": "NW2 7AH",
            "addressCountry": "GB"
          },
          "sameAs": [
            "https://www.linkedin.com/company/imperial-stone-group",
            "https://www.instagram.com/imperialstonegroupltd",
            "https://www.facebook.com/imperialstonegroup",
            "https://www.facebook.com/sharer.php?u=https://example.com"
          ]
        }
        </script>
      </head>
      <body>
        <h1>Imperial Stone Group</h1>
        <p>Suppliers of fine granite slabs, marble, and quartz.</p>
        <a href="https://x.com/ImperialStone">Twitter Profile</a>
        <a href="https://wa.me/+447538258122">WhatsApp Us</a>
        <a href="https://twitter.com/share?url=https://example.com">Share on Twitter</a>
      </body>
    </html>
    """
    res = extract(html)
    assert res.name == "Imperial Stone Group"
    assert "Unit 10, 715 North Circular Road, London, NW2 7AH, GB" in res.address
    assert "linkedin" in res.social_links
    assert res.social_links["linkedin"] == "https://www.linkedin.com/company/imperial-stone-group"
    assert "instagram" in res.social_links
    assert "facebook" in res.social_links
    assert "sharer.php" not in res.social_links["facebook"]
    assert "whatsapp" in res.social_links
    assert res.social_links["whatsapp"] == "https://wa.me/+447538258122"
    assert "+447538258122" in res.phone or any(c.phone == "+447538258122" for c in res.contacts)
    # Check that share link was excluded
    assert "share?" not in res.social_links.get("twitter", "")
    assert res.social_links["twitter"] == "https://x.com/ImperialStone"
    # Check that contact items include the social links and address
    platforms = [c.social_platform for c in res.contacts if c.social_platform]
    assert "linkedin" in platforms
    assert "whatsapp" in platforms
    assert any(c.address for c in res.contacts)