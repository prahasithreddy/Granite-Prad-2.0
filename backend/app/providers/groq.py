import httpx
from sqlalchemy.orm import Session

from app.ai.service import generate_buyer_ai_note
from app.core.config import Settings
from app.models import AIInterpretation, Buyer


def summarize(db: Session, buyer: Buyer, settings: Settings) -> AIInterpretation:
    """
    Backward-compatible entry point delegating to the unified app.ai service.
    Preserves httpx.Client instantiation for unit test monkeypatching.
    """
    with httpx.Client(timeout=35, follow_redirects=False, trust_env=False) as client:
        return generate_buyer_ai_note(db, buyer, settings, client=client)