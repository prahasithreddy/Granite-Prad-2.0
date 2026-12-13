from unittest.mock import MagicMock

from app.core.config import Settings


def test_groq_interpretation_does_not_change_facts(signed_in, app, buyer_payload, monkeypatch):
    buyer_payload["source_excerpt"] += " Reach fixture@example.com or +44 1234 567890."
    buyer = signed_in.post("/api/v1/buyers", json=buyer_payload).json()
    app.state.settings = Settings(database_path=app.state.settings.db_path,
        groq_api_key="nonfunctional-test-key", groq_model="test-model", groq_daily_limit=1, _env_file=None)
    response = MagicMock()
    response.json.return_value = {"choices": [{"message": {"content": "Unverified source describes stone products."}}]}
    client = MagicMock()
    client.__enter__.return_value.post.return_value = response
    monkeypatch.setattr("app.providers.groq.httpx.Client", lambda **_kwargs: client)
    result = signed_in.post(f'/api/v1/buyers/{buyer["id"]}/ai-summary')
    assert result.status_code == 200
    assert result.json()["kind"] == "AI_INTERPRETATION"
    posted = client.__enter__.return_value.post.call_args.kwargs["json"]
    assert "fixture@example.com" not in str(posted)
    assert "+44 1234 567890" not in str(posted)
    after = signed_in.get(f'/api/v1/buyers/{buyer["id"]}').json()
    assert after["evidence"] == buyer["evidence"]
    assert after["description"] == buyer["description"]
    assert after["ai_summary"]["kind"] == "AI_INTERPRETATION"
    assert signed_in.post(f'/api/v1/buyers/{buyer["id"]}/ai-summary').status_code == 429