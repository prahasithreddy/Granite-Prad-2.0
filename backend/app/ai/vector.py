import collections
import logging
import math
import re
import time
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger("granite.ai.vector")


def cosine_similarity(v1: list[float], v2: list[float]) -> float:
    """
    Computes standard cosine similarity between two float vectors.
    Returns value in [-1.0, 1.0], or 0.0 if vectors are empty or orthogonal.
    """
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    norm1 = math.sqrt(sum(a * a for a in v1))
    norm2 = math.sqrt(sum(b * b for b in v2))
    if norm1 == 0.0 or norm2 == 0.0:
        return 0.0
    return dot / (norm1 * norm2)


def local_lexical_vector(text: str, vocabulary: list[str]) -> list[float]:
    """
    Fallback token-frequency vector for offline execution or resilient local fallback.
    Computes term frequencies across the extracted vocabulary.
    """
    tokens = re.findall(r"\b\w{3,}\b", text.lower())
    counts = collections.Counter(tokens)
    return [float(counts[w]) for w in vocabulary]


class VectorService:
    """
    Production-grade Vector Embedding and Semantic Matching Service.
    - Remote dense embeddings via NVIDIA Build or OpenRouter.
    - Automatic local sparse/lexical vector fallback ensuring 100% operational uptime.
    - Semantic evidence ranking and catalogue product affinity matching.
    """

    def __init__(self, settings: Settings):
        self.settings = settings

    def get_embeddings(self, texts: list[str], client: httpx.Client | None = None) -> list[list[float]] | None:
        """
        Fetches dense vector embeddings from NVIDIA Build or OpenRouter.
        Returns None if remote providers fail or are unconfigured.
        """
        if not texts:
            return []

        # 1. Primary: NVIDIA Build Embedding endpoint (nemotron-3-embed-1b)
        if self.settings.nvidia_api_key.get_secret_value():
            t0 = time.perf_counter()
            model_name = self.settings.nvidia_embed_model or "nvidia/nemotron-3-embed-1b"
            url = f"{self.settings.nvidia_base_url.rstrip('/')}/embeddings"
            headers = {
                "Authorization": f"Bearer {self.settings.nvidia_api_key.get_secret_value()}",
                "Content-Type": "application/json",
            }
            body = {
                "model": model_name,
                "input": texts,
            }
            try:
                resp = (
                    client.post(url, headers=headers, json=body)
                    if client
                    else httpx.post(url, headers=headers, json=body, timeout=20)
                )
                if resp.status_code == 200:
                    data = resp.json()
                    embs = [item["embedding"] for item in data.get("data", [])]
                    latency_ms = (time.perf_counter() - t0) * 1000
                    dim = len(embs[0]) if embs else 0
                    logger.info(
                        "[AI_VECTOR] NVIDIA Build generated %d embeddings (%d dims) in %.1fms | Model: %s",
                        len(embs), dim, latency_ms, model_name,
                    )
                    return embs
                logger.warning(
                    "[AI_VECTOR] NVIDIA embedding API returned HTTP %d: %s",
                    resp.status_code, resp.text[:150],
                )
            except Exception as e:
                logger.warning("[AI_VECTOR] NVIDIA embedding failed (%s), attempting secondary...", e)

        # 2. Secondary: OpenRouter Embedding endpoint
        if self.settings.openrouter_api_key.get_secret_value():
            t0 = time.perf_counter()
            model_name = self.settings.openrouter_embed_model or "nvidia/llama-nemotron-embed-vl-1b-v2:free"
            url = f"{self.settings.openrouter_base_url.rstrip('/')}/embeddings"
            headers = {
                "Authorization": f"Bearer {self.settings.openrouter_api_key.get_secret_value()}",
                "HTTP-Referer": self.settings.openrouter_site_url or "https://meetops.com",
                "X-Title": self.settings.openrouter_app_name or "MeetOp",
                "Content-Type": "application/json",
            }
            body = {
                "model": model_name,
                "input": texts,
            }
            try:
                resp = (
                    client.post(url, headers=headers, json=body)
                    if client
                    else httpx.post(url, headers=headers, json=body, timeout=20)
                )
                if resp.status_code == 200:
                    data = resp.json()
                    embs = [item["embedding"] for item in data.get("data", [])]
                    latency_ms = (time.perf_counter() - t0) * 1000
                    dim = len(embs[0]) if embs else 0
                    logger.info(
                        "[AI_VECTOR] OpenRouter generated %d embeddings (%d dims) in %.1fms | Model: %s",
                        len(embs), dim, latency_ms, model_name,
                    )
                    return embs
                logger.warning(
                    "[AI_VECTOR] OpenRouter embedding API returned HTTP %d: %s",
                    resp.status_code, resp.text[:150],
                )
            except Exception as e:
                logger.warning("[AI_VECTOR] OpenRouter embedding failed: %s", e)

        logger.info("[AI_VECTOR] Switched seamlessly to local lexical vector engine.")
        return None

    def rank_evidence(
        self,
        query: str,
        evidence_items: list[Any],
        top_k: int = 6,
        client: httpx.Client | None = None,
    ) -> list[tuple[Any, float]]:
        """
        Ranks candidate evidence items by semantic similarity against the target buyer query.
        Uses neural embeddings when available, with fast local lexical vector fallback.
        """
        if not evidence_items:
            return []

        if len(evidence_items) <= top_k:
            return [(item, 1.0) for item in evidence_items]

        logger.info(
            "[AI_VECTOR] Ranking %d evidence items against buyer query '%s...'",
            len(evidence_items), query[:50],
        )

        texts_to_embed = [query] + [
            f"{item.field}: {item.excerpt or item.value}" for item in evidence_items
        ]

        embeddings = self.get_embeddings(texts_to_embed, client=client)

        if embeddings and len(embeddings) == len(texts_to_embed):
            query_vec = embeddings[0]
            scored = []
            for item, item_vec in zip(evidence_items, embeddings[1:]):
                score = cosine_similarity(query_vec, item_vec)
                scored.append((item, score))
            scored.sort(key=lambda x: x[1], reverse=True)
            selected = scored[:top_k]
            logger.info(
                "[AI_VECTOR] Dense semantic ranking selected %d records. Top score: %.3f",
                len(selected), selected[0][1] if selected else 0.0,
            )
            return selected

        # Local Lexical Fallback
        all_words = set(re.findall(r"\b\w{3,}\b", " ".join(texts_to_embed).lower()))
        vocab = sorted(all_words)
        query_vec = local_lexical_vector(query, vocab)
        scored = []
        for item, text in zip(evidence_items, texts_to_embed[1:]):
            item_vec = local_lexical_vector(text, vocab)
            score = cosine_similarity(query_vec, item_vec)
            scored.append((item, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        selected = scored[:top_k]
        logger.info(
            "[AI_VECTOR] Lexical vector ranking selected %d records. Top score: %.3f",
            len(selected), selected[0][1] if selected else 0.0,
        )
        return selected

    def match_products(
        self,
        buyer_text: str,
        products: list[Any],
        top_k: int = 3,
        client: httpx.Client | None = None,
    ) -> list[dict[str, Any]]:
        """
        Computes semantic affinity scores between a buyer's profile claims and the product catalogue.
        """
        if not products or not buyer_text:
            return []

        prod_descriptions = [
            f"{p.name} {p.category} {p.variety} {p.description}" for p in products
        ]
        all_texts = [buyer_text] + prod_descriptions

        embeddings = self.get_embeddings(all_texts, client=client)
        results = []

        if embeddings and len(embeddings) == len(all_texts):
            buyer_vec = embeddings[0]
            for p, p_vec in zip(products, embeddings[1:]):
                sim = cosine_similarity(buyer_vec, p_vec)
                results.append({"product_id": p.id, "name": p.name, "score": round(sim, 3)})
        else:
            vocab = sorted(set(re.findall(r"\b\w{3,}\b", " ".join(all_texts).lower())))
            buyer_vec = local_lexical_vector(buyer_text, vocab)
            for p, p_text in zip(products, prod_descriptions):
                p_vec = local_lexical_vector(p_text, vocab)
                sim = cosine_similarity(buyer_vec, p_vec)
                results.append({"product_id": p.id, "name": p.name, "score": round(sim, 3)})

        results.sort(key=lambda x: x["score"], reverse=True)
        matched = results[:top_k]
        if matched:
            logger.info(
                "[AI_VECTOR] Catalogue affinity matched: %s",
                ", ".join(f"{m['name']} ({m['score']})" for m in matched),
            )
        return matched
