import json
import logging
import time

import httpx
from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.ai.gateway import (
    AIConfigError,
    AIGatewayError,
    AIRateLimitError,
    AITimeoutError,
    LLMGateway,
)
from app.ai.prompts import (
    SYSTEM_SUMMARY_PROMPT,
    assemble_buyer_context,
    redact_pii,
)
from app.ai.vector import VectorService
from app.core.config import Settings
from app.core.database import now
from app.models import AIInterpretation, Buyer, Evidence, Product

logger = logging.getLogger("granite.ai.service")


def generate_buyer_ai_note(
    db: Session,
    buyer: Buyer,
    settings: Settings,
    client: httpx.Client | None = None,
) -> AIInterpretation:
    """
    Generates a commercial intelligence note for a buyer using:
    - Vector semantic evidence ranking & catalogue product matching.
    - Strict PII redaction and factual grounding.
    - Multi-provider gateway failover (OpenRouter -> NVIDIA Build -> Groq).
    - Precision latency tracking and telemetry.
    """
    t_start = time.perf_counter()

    if not settings.groq_enabled:
        logger.warning("[AI_SERVICE] AI note requested, but no LLM provider is enabled.")
        raise HTTPException(
            503,
            "AI note generation is disabled. Configure an LLM provider key (OpenRouter, NVIDIA, or Groq) in backend/.env.",
        )

    # 1. Atomic reservation of daily quota
    db.commit()
    db.execute(text("BEGIN IMMEDIATE"))
    used = (
        db.scalar(
            select(func.count())
            .select_from(AIInterpretation)
            .where(AIInterpretation.created_at >= now()[:10])
        )
        or 0
    )
    if used >= settings.groq_daily_limit:
        db.rollback()
        logger.warning(
            "[AI_SERVICE] Daily quota exhausted: %d/%d used today.",
            used, settings.groq_daily_limit,
        )
        raise HTTPException(
            429,
            f"Daily AI note generation limit ({settings.groq_daily_limit}) reached. Quota resets tomorrow at 00:00 UTC.",
        )

    logger.info(
        "[AI_SERVICE] Generating commercial AI note for buyer '%s' (%s) [quota: %d/%d]",
        buyer.name, buyer.id, used + 1, settings.groq_daily_limit,
    )

    # 2. Gather candidate evidence items
    candidate_evidence = list(
        db.scalars(
            select(Evidence).where(
                Evidence.buyer_id == buyer.id,
                Evidence.field.in_([
                    "source_observation",
                    "refreshed_observation",
                    "product",
                    "business_type",
                    "country",
                    "address",
                ]),
            ).limit(30)
        )
    )

    # 3. Vector-based Semantic Ranking and Product Affinity
    vector_service = VectorService(settings)
    buyer_query = f"{buyer.name} {buyer.country} {buyer.buyer_category} {buyer.description or ''}"

    ranked_items = vector_service.rank_evidence(
        query=buyer_query,
        evidence_items=candidate_evidence,
        top_k=6,
        client=client,
    )
    ranked_excerpts = [
        item.excerpt or item.value
        for item, _score in ranked_items
        if (item.excerpt or item.value)
    ]

    # Catalogue product affinity
    active_products = list(
        db.scalars(select(Product).where(Product.status == "active")).all()
    )
    matched_products = vector_service.match_products(
        buyer_text=buyer_query,
        products=active_products,
        top_k=3,
        client=client,
    )
    matched_names = [p["name"] for p in matched_products]

    # 4. Context compilation and PII sanitization
    compiled_context = assemble_buyer_context(
        buyer=buyer,
        ranked_excerpts=ranked_excerpts,
        matched_products=matched_names,
    )
    clean_context = redact_pii(compiled_context)

    initial_model = settings.active_model or settings.groq_model or "ai-model"
    record = AIInterpretation(
        buyer_id=buyer.id,
        text="",
        model=initial_model,
        status="pending",
    )
    db.add(record)
    db.commit()

    messages = [
        {"role": "system", "content": SYSTEM_SUMMARY_PROMPT},
        {"role": "user", "content": json.dumps({"source_claims": clean_context})},
    ]

    # 5. LLM Gateway execution with automatic failover
    gateway = LLMGateway(settings)
    try:
        response = gateway.generate(messages, client=client)
        total_latency_ms = (time.perf_counter() - t_start) * 1000

        record.text = response.content
        record.model = f"{response.model} (via {response.provider.capitalize()} in {response.latency_ms / 1000:.1f}s)"
        record.status = "succeeded"
        db.commit()

        logger.info(
            "[AI_SERVICE] Successfully generated AI note for buyer '%s' (%s) in %.1fms (LLM: %.1fms) | Model: %s",
            buyer.name, buyer.id, total_latency_ms, response.latency_ms, record.model,
        )
        return record

    except AIRateLimitError as exc:
        record.status = "failed"
        db.commit()
        logger.warning("[AI_SERVICE] Upstream rate limit error: %s", exc)
        raise HTTPException(
            429,
            "Upstream AI model rate limit reached. Please wait a moment and try again.",
        ) from None

    except AITimeoutError as exc:
        record.status = "failed"
        db.commit()
        logger.warning("[AI_SERVICE] Upstream timeout error: %s", exc)
        raise HTTPException(
            504,
            "The AI service timed out while generating the note. Please try again.",
        ) from None

    except AIConfigError as exc:
        record.status = "failed"
        db.commit()
        logger.error("[AI_SERVICE] AI configuration error: %s", exc)
        raise HTTPException(
            503,
            "AI note service is not configured. Check backend API keys.",
        ) from None

    except HTTPException:
        record.status = "failed"
        db.commit()
        raise

    except Exception as exc:
        record.status = "failed"
        db.commit()
        logger.error(
            "[AI_SERVICE] AI note generation failed for buyer '%s': %s",
            buyer.id, exc, exc_info=True,
        )
        raise HTTPException(
            502,
            f"AI note service returned an error ({exc}). No business facts were changed.",
        ) from None
