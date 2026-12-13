import re
from typing import Any

SYSTEM_SUMMARY_PROMPT = (
    "You are a Senior B2B Architectural Stone & Natural Granite Intelligence Analyst.\n"
    "Your objective is to produce a high-precision, executive-grade commercial intelligence briefing "
    "for a stone buyer, grounded STRICTLY in the provided source records.\n\n"
    "CORE ANALYTICAL PRINCIPLES:\n"
    "1. Strict Truth & Grounding: Synthesize ONLY claims explicitly present in the source context. "
    "Never fabricate trading history, container volumes, turnover figures, payment terms, or contact names.\n"
    "2. Commercial Profile: Clearly categorize the company's operating role (e.g. natural stone importer, "
    "countertop fabricator, monument wholesaler, architectural facade contractor).\n"
    "3. Material & Specification Scope: Highlight specific stone types mentioned (e.g. granite, marble, quartz), "
    "varieties/colors (e.g. Absolute Black, Tan Brown, Kashmir White), and processing formats (gangsaw slabs, tiles, "
    "curbstones, monument blanks, cut-to-size).\n"
    "4. Sourcing & Market Footprint: Note their operational geography and import/distribution corridors.\n"
    "5. Uncertainty & Data Disclaimers: Explicitly state that findings reflect unverified public claims, "
    "and identify critical missing details (such as unconfirmed annual volume or unverified import credentials).\n"
    "6. Format & Brevity: Deliver crisp, authoritative, objective intelligence in 100 to 140 words. "
    "No pleasantries, greetings, or meta-commentary.\n"
    "7. Direct Output Only: Output ONLY the final analytical briefing prose directly. "
    "DO NOT output any internal monologue, reasoning scratchpad, planning steps, or meta-phrases "
    "such as 'The user wants...', 'Let me analyze...', or 'I need to...'. "
    "Begin immediately with the executive briefing prose."
)


def redact_pii(text: str) -> str:
    """Redacts email addresses and telephone numbers from raw text before transmission to hosted AI."""
    if not text:
        return ""
    # Redact email addresses
    text = re.sub(r"[\w.+%-]+@[\w.-]+\.[A-Za-z]{2,}", "[email redacted]", text)
    # Redact international and local phone numbers
    text = re.sub(r"\+?\d[\d\s().-]{7,}\d", "[number redacted]", text)
    return text


def clean_reasoning_tokens(text: str) -> str:
    """Strips internal model reasoning traces, think tags, meta-preambles, and leading/trailing whitespace."""
    if not text:
        return ""
    # Remove <think>...</think> blocks from reasoning models
    if "<think>" in text and "</think>" in text:
        text = re.sub(r"<think>[\s\S]*?</think>", "", text).strip()

    # Strip common unformatted reasoning preamble if present
    patterns = [
        r"^(?:The user wants|Let me analyze|I need to follow|Thinking Process:?|Analysis:?)[\s\S]*?\n\n(?=[A-Z])",
    ]
    for pat in patterns:
        match = re.search(pat, text)
        if match and match.end() < len(text) - 50:
            text = text[match.end():].strip()

    # Remove markdown code block fences if the model wrapped plain text in ```
    text = re.sub(r"^```(?:markdown|text)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()



def assemble_buyer_context(
    buyer: Any,
    ranked_excerpts: list[str],
    matched_products: list[str] | None = None,
) -> str:
    """
    Assembles a structured, information-dense context payload for the LLM.
    """
    lines = [
        f"Company Name: {buyer.name}",
        f"Target Country: {buyer.country}",
        f"Trade Category: {buyer.buyer_category or 'Unknown'}",
    ]
    if buyer.description:
        lines.append(f"Recorded Description: {buyer.description}")
    if buyer.website:
        lines.append(f"Official Website: {buyer.website}")
    if matched_products:
        lines.append(f"Catalogue Products Under Observation: {', '.join(matched_products)}")

    if ranked_excerpts:
        lines.append("Source Observations & Claims:")
        for idx, excerpt in enumerate(ranked_excerpts, 1):
            clean_excerpt = excerpt.strip()
            if clean_excerpt:
                lines.append(f"  [{idx}] {clean_excerpt}")
    else:
        lines.append("Source Observations: No external observations collected yet; initial intake profile.")

    return redact_pii("\n".join(lines))
