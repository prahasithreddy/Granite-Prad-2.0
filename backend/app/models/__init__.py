"""Import models so Alembic sees the complete schema."""

from app.models.discovery import DiscoveryCandidate, DiscoveryRun
from app.models.email import EmailLog
from app.models.identity import Audit, LoginAttempt, SessionToken, User
from app.models.intelligence import AIInterpretation, Assessment, Buyer, Contact, Evidence, Product
from app.models.operations import Job, RawRecord, SystemConfig

__all__ = [
    "AIInterpretation", "Assessment", "Audit", "Buyer", "Contact", "EmailLog", "Evidence", "Job",
    "DiscoveryCandidate", "DiscoveryRun", "LoginAttempt", "Product", "RawRecord", "SessionToken", "SystemConfig", "User",
]