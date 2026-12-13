from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, now, uid


class EmailLog(Base):
    __tablename__ = "email_logs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    buyer_id: Mapped[str | None] = mapped_column(ForeignKey("buyers.id"), nullable=True, index=True)
    contact_id: Mapped[str | None] = mapped_column(ForeignKey("contacts.id"), nullable=True, index=True)
    recipient_email: Mapped[str] = mapped_column(String, index=True)
    recipient_name: Mapped[str] = mapped_column(String, default="")
    subject: Mapped[str] = mapped_column(String)
    body: Mapped[str] = mapped_column(String)
    sender_email: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="sent")  # sent, failed
    error_message: Mapped[str | None] = mapped_column(String, nullable=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[str] = mapped_column(String, default=now, index=True)
