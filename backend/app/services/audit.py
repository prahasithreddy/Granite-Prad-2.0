from sqlalchemy.orm import Session

from app.models import Audit


def audit(db: Session, actor_id: str | None, action: str, entity_type: str, entity_id: str):
    db.add(Audit(actor_id=actor_id, action=action, entity_type=entity_type, entity_id=entity_id))