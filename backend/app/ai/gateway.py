import json
import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.ai.prompts import clean_reasoning_tokens
from app.core.config import Settings

logger = logging.getLogger("granite.ai.gateway")


@dataclass
class LLMResponse:
    content: str
    model: str
    provider: str
    latency_ms: float = 0.0


class AIGatewayError(Exception):
    """Base exception for AI Gateway failures."""


class AIRateLimitError(AIGatewayError):
    """Raised when upstream provider reports rate limit / quota exhaustion."""


class AITimeoutError(AIGatewayError):
    """Raised when upstream provider times out."""


class AIConfigError(AIGatewayError):
    """Raised when provider configuration or credentials are missing/invalid."""


class LLMGateway:
    """
    Production-grade Unified LLM Gateway.
    Features:
    - Multi-provider failover: OpenRouter -> NVIDIA Build -> Groq.
    - Precision latency tracking and telemetry.
    - Robust exception handling and semantic error taxonomy.
    """

    def __init__(self, settings: Settings):
        self.settings = settings

    def generate(self, messages: list[dict[str, Any]], client: httpx.Client | None = None) -> LLMResponse:
        errors: list[str] = []
        had_rate_limit = False
        had_timeout = False

        # Unit test / Groq-first check (e.g. mock unit tests specifying only groq_api_key)
        if self.settings.groq_api_key.get_secret_value() and self.settings.groq_model and not self.settings.openrouter_api_key.get_secret_value():
            try:
                return self._call_groq(messages, client)
            except Exception as e:
                errors.append(f"Groq: {e}")
                logger.warning("[AI_GATEWAY] Mock/Direct Groq call failed: %s", e)

        # 1. Primary: OpenRouter Gateway
        if self.settings.openrouter_enabled:
            logger.info(
                "[AI_GATEWAY] Attempting Primary Gateway: OpenRouter | Model: %s",
                self.settings.openrouter_model,
            )
            t0 = time.perf_counter()
            try:
                resp = self._call_openrouter(messages, client)
                logger.info(
                    "[AI_GATEWAY] OpenRouter succeeded in %.1fms | Model: %s | Output: %d chars",
                    resp.latency_ms, resp.model, len(resp.content),
                )
                return resp
            except httpx.TimeoutException as exc:
                had_timeout = True
                latency_ms = (time.perf_counter() - t0) * 1000
                logger.warning(
                    "[AI_GATEWAY] OpenRouter timed out after %.1fms. Initiating failover... Error: %s",
                    latency_ms, exc,
                )
                errors.append(f"OpenRouter: Timeout ({exc})")
            except httpx.HTTPStatusError as exc:
                latency_ms = (time.perf_counter() - t0) * 1000
                if exc.response.status_code == 429:
                    had_rate_limit = True
                logger.warning(
                    "[AI_GATEWAY] OpenRouter HTTP %d after %.1fms. Initiating failover... Body: %s",
                    exc.response.status_code, latency_ms, exc.response.text[:200],
                )
                errors.append(f"OpenRouter: HTTP {exc.response.status_code}")
            except Exception as exc:
                latency_ms = (time.perf_counter() - t0) * 1000
                logger.warning(
                    "[AI_GATEWAY] OpenRouter error after %.1fms: %s. Initiating failover...",
                    latency_ms, exc,
                )
                errors.append(f"OpenRouter: {exc}")

        # 2. Fallback: NVIDIA Build Direct Gateway
        if self.settings.nvidia_enabled:
            logger.info(
                "[AI_GATEWAY] Attempting High-Performance Fallback: NVIDIA Build | Model: %s",
                self.settings.nvidia_chat_model,
            )
            t0 = time.perf_counter()
            try:
                resp = self._call_nvidia(messages, client)
                logger.info(
                    "[AI_GATEWAY] NVIDIA Build succeeded in %.1fms | Model: %s | Output: %d chars",
                    resp.latency_ms, resp.model, len(resp.content),
                )
                return resp
            except httpx.TimeoutException as exc:
                had_timeout = True
                latency_ms = (time.perf_counter() - t0) * 1000
                logger.warning(
                    "[AI_GATEWAY] NVIDIA Build timed out after %.1fms. Error: %s",
                    latency_ms, exc,
                )
                errors.append(f"NVIDIA: Timeout ({exc})")
            except httpx.HTTPStatusError as exc:
                latency_ms = (time.perf_counter() - t0) * 1000
                if exc.response.status_code == 429:
                    had_rate_limit = True
                logger.warning(
                    "[AI_GATEWAY] NVIDIA Build HTTP %d after %.1fms. Body: %s",
                    exc.response.status_code, latency_ms, exc.response.text[:200],
                )
                errors.append(f"NVIDIA: HTTP {exc.response.status_code}")
            except Exception as exc:
                latency_ms = (time.perf_counter() - t0) * 1000
                logger.warning(
                    "[AI_GATEWAY] NVIDIA Build error after %.1fms: %s",
                    latency_ms, exc,
                )
                errors.append(f"NVIDIA: {exc}")

        # 3. Tertiary Fallback: Groq (if configured)
        if self.settings.groq_api_key.get_secret_value() and self.settings.groq_model:
            logger.info(
                "[AI_GATEWAY] Attempting Tertiary Fallback: Groq | Model: %s",
                self.settings.groq_model,
            )
            t0 = time.perf_counter()
            try:
                resp = self._call_groq(messages, client)
                logger.info(
                    "[AI_GATEWAY] Groq succeeded in %.1fms | Model: %s",
                    resp.latency_ms, resp.model,
                )
                return resp
            except Exception as exc:
                latency_ms = (time.perf_counter() - t0) * 1000
                logger.warning("[AI_GATEWAY] Groq error after %.1fms: %s", latency_ms, exc)
                errors.append(f"Groq: {exc}")

        # If we reached here, all available providers failed
        error_summary = "; ".join(errors) if errors else "No active LLM providers configured"
        logger.error("[AI_GATEWAY] All configured LLM providers failed. Summary: %s", error_summary)

        if not self.settings.groq_enabled:
            raise AIConfigError("No AI providers configured. Add API credentials in backend/.env.")
        if had_rate_limit:
            raise AIRateLimitError(f"Upstream provider rate limit reached ({error_summary})")
        if had_timeout:
            raise AITimeoutError(f"Upstream provider request timed out ({error_summary})")
        raise AIGatewayError(f"Upstream LLM providers failed: {error_summary}")

    def _call_openrouter(self, messages: list[dict[str, Any]], client: httpx.Client | None = None) -> LLMResponse:
        url = f"{self.settings.openrouter_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.openrouter_api_key.get_secret_value()}",
            "HTTP-Referer": self.settings.openrouter_site_url or "https://meetops.com",
            "X-Title": self.settings.openrouter_app_name or "MeetOp",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.openrouter_model,
            "temperature": 0.1,
            "max_tokens": 1024,
            "messages": messages,
        }

        def _do_post(c: httpx.Client) -> LLMResponse:
            t0 = time.perf_counter()
            resp = c.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            latency_ms = (time.perf_counter() - t0) * 1000

            data = resp.json()
            choice = data["choices"][0]["message"]
            raw_text = choice.get("content", "")
            cleaned = clean_reasoning_tokens(raw_text)
            if not cleaned or len(cleaned) > 4000:
                raise ValueError("Empty or excessively long output received from OpenRouter")
            return LLMResponse(
                content=cleaned,
                model=self.settings.openrouter_model,
                provider="openrouter",
                latency_ms=latency_ms,
            )

        if client is not None:
            return _do_post(client)
        with httpx.Client(timeout=25, follow_redirects=False, trust_env=False) as c:
            return _do_post(c)


    def _call_nvidia(self, messages: list[dict[str, Any]], client: httpx.Client | None = None) -> LLMResponse:
        url = f"{self.settings.nvidia_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.nvidia_api_key.get_secret_value()}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.nvidia_chat_model,
            "temperature": 0.1,
            "max_tokens": 1024,
            "messages": messages,
        }

        def _do_post(c: httpx.Client) -> LLMResponse:
            t0 = time.perf_counter()
            resp = c.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            latency_ms = (time.perf_counter() - t0) * 1000

            data = resp.json()
            choice = data["choices"][0]["message"]
            raw_text = choice.get("content", "")
            cleaned = clean_reasoning_tokens(raw_text)
            if not cleaned or len(cleaned) > 4000:
                raise ValueError("Empty or excessively long output received from NVIDIA Build")
            return LLMResponse(
                content=cleaned,
                model=self.settings.nvidia_chat_model,
                provider="nvidia",
                latency_ms=latency_ms,
            )

        if client is not None:
            return _do_post(client)
        with httpx.Client(timeout=25, follow_redirects=False, trust_env=False) as c:
            return _do_post(c)


    def _call_groq(self, messages: list[dict[str, Any]], client: httpx.Client | None = None) -> LLMResponse:
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.groq_api_key.get_secret_value()}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.groq_model,
            "temperature": 0,
            "max_tokens": 350,
            "messages": messages,
        }

        def _do_post(c: httpx.Client) -> LLMResponse:
            t0 = time.perf_counter()
            resp = c.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            latency_ms = (time.perf_counter() - t0) * 1000

            data = resp.json()
            choice = data["choices"][0]["message"]
            raw_text = choice.get("content", "")
            cleaned = clean_reasoning_tokens(raw_text)
            if not cleaned or len(cleaned) > 4000:
                raise ValueError("Empty or excessively long output received from Groq")
            return LLMResponse(
                content=cleaned,
                model=self.settings.groq_model,
                provider="groq",
                latency_ms=latency_ms,
            )

        if client is not None:
            return _do_post(client)
        with httpx.Client(timeout=30, follow_redirects=False, trust_env=False) as c:
            return _do_post(c)
