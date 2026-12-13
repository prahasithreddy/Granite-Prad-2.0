from unittest.mock import MagicMock
import httpx
import pytest
from app.ai.prompts import (
    SYSTEM_SUMMARY_PROMPT,
    assemble_buyer_context,
    clean_reasoning_tokens,
    redact_pii,
)
from app.ai.vector import (
    VectorService,
    cosine_similarity,
    local_lexical_vector,
)
from app.ai.gateway import (
    AIConfigError,
    AIGatewayError,
    AIRateLimitError,
    AITimeoutError,
    LLMGateway,
    LLMResponse,
)
from app.core.config import Settings


def test_senior_analyst_prompt_integrity():
    assert "Senior B2B Architectural Stone & Natural Granite Intelligence Analyst" in SYSTEM_SUMMARY_PROMPT
    assert "Strict Truth & Grounding" in SYSTEM_SUMMARY_PROMPT
    assert "Never fabricate" in SYSTEM_SUMMARY_PROMPT
    assert "Commercial Profile" in SYSTEM_SUMMARY_PROMPT
    assert "Material & Specification Scope" in SYSTEM_SUMMARY_PROMPT
    assert "Uncertainty & Data Disclaimers" in SYSTEM_SUMMARY_PROMPT


def test_pii_redaction():
    text = "Contact procurement at john.doe@granite-source.co.uk or +44 20 7946 0958 for quotes."
    sanitized = redact_pii(text)
    assert "john.doe@granite-source.co.uk" not in sanitized
    assert "[email redacted]" in sanitized
    assert "+44 20 7946 0958" not in sanitized
    assert "[number redacted]" in sanitized


def test_clean_reasoning_tokens():
    raw_with_think = "<think>The user wants an analysis of buyer Acme Stone. Let's see...</think>Acme Stone imports polished granite slabs."
    assert clean_reasoning_tokens(raw_with_think) == "Acme Stone imports polished granite slabs."

    raw_with_fences = "```markdown\nAcme Stone operates in UK.\n```"
    assert clean_reasoning_tokens(raw_with_fences) == "Acme Stone operates in UK."


def test_cosine_similarity_computation():
    v1 = [1.0, 0.0, 0.0]
    v2 = [1.0, 0.0, 0.0]
    assert pytest.approx(cosine_similarity(v1, v2), 0.001) == 1.0

    v3 = [0.0, 1.0, 0.0]
    assert pytest.approx(cosine_similarity(v1, v3), 0.001) == 0.0

    assert cosine_similarity([], [1.0]) == 0.0
    assert cosine_similarity([1.0], [1.0, 2.0]) == 0.0


def test_local_lexical_fallback_ranking():
    vocab = ["black", "galaxy", "granite", "importer", "marble", "slabs"]
    v_query = local_lexical_vector("black galaxy granite importer", vocab)
    v_match = local_lexical_vector("we import black galaxy granite slabs", vocab)
    v_diff = local_lexical_vector("only white marble tiles", vocab)

    score_match = cosine_similarity(v_query, v_match)
    score_diff = cosine_similarity(v_query, v_diff)
    assert score_match > score_diff


def test_gateway_openrouter_success():
    settings = Settings(
        openrouter_api_key="mock-openrouter-key",
        openrouter_model="nvidia/nemotron-3-ultra-550b-a55b:free",
        nvidia_api_key="mock-nvidia-key",
        nvidia_chat_model="nvidia/nemotron-3-super-120b-a12b",
        _env_file=None,
    )
    gateway = LLMGateway(settings)

    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "choices": [{"message": {"content": "Grounded commercial summary of stone importer."}}]
    }
    mock_client.post.return_value = mock_response

    result = gateway.generate([{"role": "user", "content": "test"}], client=mock_client)
    assert result.provider == "openrouter"
    assert result.content == "Grounded commercial summary of stone importer."
    assert result.model == "nvidia/nemotron-3-ultra-550b-a55b:free"


def test_gateway_failover_to_nvidia():
    settings = Settings(
        openrouter_api_key="mock-openrouter-key",
        openrouter_model="nvidia/nemotron-3-ultra-550b-a55b:free",
        nvidia_api_key="mock-nvidia-key",
        nvidia_chat_model="nvidia/nemotron-3-super-120b-a12b",
        _env_file=None,
    )
    gateway = LLMGateway(settings)

    mock_client = MagicMock()

    # First call (OpenRouter) fails with 500 error
    mock_openrouter_fail = MagicMock()
    mock_openrouter_fail.status_code = 500
    mock_openrouter_fail.raise_for_status.side_effect = httpx.HTTPStatusError(
        "500 Server Error",
        request=MagicMock(),
        response=MagicMock(status_code=500, text="Internal Server Error"),
    )

    # Second call (NVIDIA Build) succeeds
    mock_nvidia_success = MagicMock()
    mock_nvidia_success.status_code = 200
    mock_nvidia_success.json.return_value = {
        "choices": [{"message": {"content": "NVIDIA Build fallback intelligence note."}}]
    }

    mock_client.post.side_effect = [
        mock_openrouter_fail,
        mock_nvidia_success,
    ]


    result = gateway.generate([{"role": "user", "content": "test"}], client=mock_client)
    assert result.provider == "nvidia"
    assert result.content == "NVIDIA Build fallback intelligence note."
    assert result.model == "nvidia/nemotron-3-super-120b-a12b"
