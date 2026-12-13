import email.utils
import html
import logging
import re
import smtplib
import ssl
from dataclasses import dataclass
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.config import Settings
from app.core.countries import get_country_name
from app.models.intelligence import Buyer, Contact, Product

logger = logging.getLogger("granite.email")


def generate_buyer_contact_email(
    buyer: Buyer | None = None,
    contact: Contact | None = None,
    product_name: str | None = None,
) -> tuple[str, str]:
    """Generate default outreach subject and body tailored to the buyer and contact."""
    company_name = buyer.name if buyer and buyer.name else "your company"
    country_name = "your region"
    if buyer and buyer.country:
        name = get_country_name(buyer.country)
        country_name = f"the {name}" if buyer.country in {"US", "GB", "AE", "NL", "PH"} else name

    contact_name = ""
    if contact and contact.name:
        contact_name = contact.name.strip()

    salutation = f"Dear {contact_name}," if contact_name else f"Dear Procurement Team at {company_name},"

    product_mention = f" ({product_name})" if product_name else ""
    subject = f"Inquiry: Premium Granite & Natural Stone Supply for {company_name}"

    body = f"""{salutation}

I hope this message finds you well.

I am writing to you from Prad Pte Ltd (Goldline Granite), a premier Indian exporter and manufacturer of high-grade granite slabs, tiles, and natural architectural stone{product_mention}.

We noted {company_name}'s strong standing in stone distribution, fabrication, and import supply across {country_name}. We specialize in direct quarry sourcing and factory-direct exports with uncompromising quality:

• Popular Varieties: Absolute Black, Black Galaxy, Tan Brown, Steel Grey, River White, Viscon White, and Colonial Gold.
• Available Finishes: High-gloss Polished, Flamed, Honed, Leathered, and Bush Hammered.
• Export Standards: Precision gangsaw thickness calibration, zero-crack inspection, and fumigated international seaworthy bundle packaging.

We would be delighted to share our current product catalogue, slab dimensions, and export container pricing with your team.

Could we schedule a brief introductory call or send across our latest digital catalogue?

Thank you for your time and consideration.

Warm regards,

Export Sales & Supply Division
Prad Pte Ltd / Goldline Granite
Email: Business@pradpteltd.com
"""
    return subject, body


def generate_test_email(recipient_email: str = "") -> tuple[str, str]:
    """Generate standard test email subject and body."""
    subject = "Granite Intelligence Platform - Outbound SMTP Test Email"
    body = f"""Hello,

This is a test email sent from the Granite Buyer Intelligence & Outreach Platform.

System Diagnostics:
• Sender: Business@pradpteltd.com (Prad Pte Ltd)
• SMTP Gateway: smtp.office365.com:587
• Encryption: STARTTLS
• Destination: {recipient_email or "Target Recipient"}

If you are reading this email, the outbound Office 365 SMTP delivery service is functioning successfully.

Best regards,

Granite Intelligence Platform
Prad Pte Ltd
"""
    return subject, body


PLACEHOLDER_RE = re.compile(r"\{\{\s*(company|contact_name|greeting_name|country|product|sender_name|sender_email)\s*\}\}")


@dataclass(frozen=True)
class OutgoingEmail:
    to_email: str
    subject: str
    body: str
    to_name: str = ""


def smtp_configured(settings: Settings) -> bool:
    return bool(settings.smtp_host and settings.smtp_user and settings.smtp_password.get_secret_value())


def render_placeholders(text: str, values: dict[str, str]) -> str:
    """Fill {{company}}, {{contact_name}}, {{greeting_name}}, {{country}}, {{product}} etc."""
    return PLACEHOLDER_RE.sub(lambda m: values.get(m.group(1), ""), text)


def placeholder_values(buyer: Buyer | None, contact: Contact | None, product_name: str,
                       settings: Settings) -> dict[str, str]:
    company = buyer.name if buyer and buyer.name else "your company"
    contact_name = contact.name.strip() if contact and contact.name else ""
    return {
        "company": company,
        "contact_name": contact_name,
        "greeting_name": contact_name or f"Procurement Team at {company}",
        "country": get_country_name(buyer.country) if buyer and buyer.country else "your market",
        "product": product_name or "our products",
        "sender_name": settings.smtp_from_name or "Prad Pte Ltd",
        "sender_email": settings.smtp_from_email or settings.smtp_user,
    }


def generate_product_email(buyer: Buyer | None, contact: Contact | None, product: Product,
                           settings: Settings) -> tuple[str, str]:
    """Outreach for any catalogue product, built only from the product's recorded fields."""
    values = placeholder_values(buyer, contact, product.name, settings)
    subject, body = product_email_template(product)
    return render_placeholders(subject, values), render_placeholders(body, values)


def product_email_template(product: Product | None) -> tuple[str, str]:
    """Template with {{placeholders}}, used for bulk sends (filled per recipient)."""
    if product is None:
        subject = "Supply enquiry for {{company}}"
        intro = "We supply {{product}} and believe our range may be relevant to {{company}}'s business in {{country}}."
        details: list[str] = []
    else:
        subject = "Supply of {{product}} for {{company}}"
        category = f" ({product.category})" if product.category else ""
        intro = (f"We supply {{{{product}}}}{category} and believe it may be relevant to "
                 "{{company}}'s business in {{country}}.")
        details = [f"• Product: {product.name}"]
        if product.variety:
            details.append(f"• Variety: {product.variety}")
        if product.finish:
            details.append(f"• Finish / specification: {product.finish}")
        if product.description:
            details.append(f"• {product.description.strip()[:400]}")
    body = "\n".join([
        "Dear {{greeting_name}},", "",
        "I hope this message finds you well.", "",
        "I am writing from {{sender_name}}. " + intro,
        *([""] + details if details else []), "",
        "We would be glad to share our catalogue, specifications and pricing for your market.", "",
        "Would you be open to a brief call, or may we send our catalogue?", "",
        "Kind regards,", "",
        "{{sender_name}}",
        "Email: {{sender_email}}",
        "",
    ])
    return subject, body


def _build_message(item: OutgoingEmail, settings: Settings) -> MIMEMultipart:
    from_email = settings.smtp_from_email or settings.smtp_user
    from_name = settings.smtp_from_name or "Prad Pte Ltd"
    msg = MIMEMultipart("alternative")
    msg["Subject"] = Header(item.subject, "utf-8")
    msg["From"] = email.utils.formataddr((str(Header(from_name, "utf-8")), from_email))
    msg["To"] = (email.utils.formataddr((str(Header(item.to_name, "utf-8")), item.to_email))
                 if item.to_name else item.to_email)
    msg["Date"] = email.utils.formatdate(localtime=True)
    domain = from_email.rsplit("@", 1)[-1] if "@" in from_email else "localhost"
    msg["Message-ID"] = email.utils.make_msgid(domain=domain)
    msg.attach(MIMEText(item.body, "plain", "utf-8"))
    # Escape user-written text before wrapping it in HTML paragraphs.
    html_content = (
        "<div style=\"font-family: Arial, sans-serif; font-size: 14px; line-height: 1.6; color: #1e293b;\">"
        + "".join(f"<p>{html.escape(p.strip()).replace(chr(10), '<br>')}</p>"
                  for p in item.body.split("\n\n") if p.strip())
        + "</div>"
    )
    msg.attach(MIMEText(html_content, "html", "utf-8"))
    return msg


def _connection_error(exc: Exception, settings: Settings) -> str:
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        err_msg = str(exc)
        if "5.7.139" in err_msg or "SmtpClientAuthentication is disabled" in err_msg:
            return (
                f"Microsoft 365 Authentication Error (5.7.139): Authenticated SMTP is currently disabled for this tenant or mailbox ({settings.smtp_user}). "
                f"To resolve: In Microsoft 365 Admin Center, go to Active Users -> {settings.smtp_user} -> Mail tab -> Manage email apps -> Check 'Authenticated SMTP' and save."
            )
        detail = exc.smtp_error.decode("utf-8", errors="ignore") if isinstance(exc.smtp_error, bytes) else str(exc)
        return f"SMTP Authentication failed: {detail}"
    if isinstance(exc, smtplib.SMTPServerDisconnected):
        return "SMTP server disconnected unexpectedly. Please check your network and try again."
    if isinstance(exc, smtplib.SMTPException):
        return f"SMTP error: {exc}"
    return f"Failed to send email: {exc}"


def send_batch(items: list[OutgoingEmail], settings: Settings) -> list[tuple[bool, str]]:
    """Send several emails over one authenticated SMTP connection.

    Returns one (success, detail) per item, in order. A connection/authentication failure
    fails every item with the same explanation; a refused recipient fails only that item.
    """
    results: list[tuple[bool, str] | None] = [None] * len(items)
    pending = []
    for index, item in enumerate(items):
        if not item.to_email or "@" not in item.to_email:
            results[index] = (False, "Recipient email address is invalid.")
        else:
            pending.append(index)
    if pending and not settings.smtp_host:
        for index in pending:
            results[index] = (False, "Email is not configured: set SMTP_HOST in backend/.env.")
        pending = []
    if pending and settings.smtp_user and not settings.smtp_password.get_secret_value():
        for index in pending:
            results[index] = (False, "Email is not configured: set SMTP_PASSWORD for the sending mailbox in backend/.env.")
        pending = []
    if not pending:
        return [r for r in results if r is not None]

    server = None
    try:
        logger.info("Connecting to SMTP %s:%s for %d recipient(s)", settings.smtp_host, settings.smtp_port, len(pending))
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=25)
        server.ehlo()
        if settings.smtp_use_tls:
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
        password = settings.smtp_password.get_secret_value()
        if settings.smtp_user and password:
            server.login(settings.smtp_user, password)
        for position, index in enumerate(pending):
            item = items[index]
            try:
                server.send_message(_build_message(item, settings))
                results[index] = (True, "Email sent successfully.")
                logger.info("Email delivered successfully to %s", item.to_email)
            except smtplib.SMTPRecipientsRefused:
                logger.warning("SMTP recipient refused: %s", item.to_email)
                results[index] = (False, f"Recipient {item.to_email} was rejected by mail server.")
            except smtplib.SMTPServerDisconnected:
                message = "SMTP server disconnected during the batch; not sent. Please try again."
                for remaining in pending[position:]:
                    results[remaining] = (False, message)
                server = None
                break
            except smtplib.SMTPException as exc:
                logger.warning("SMTP error for %s: %s", item.to_email, exc)
                results[index] = (False, f"SMTP error: {exc}")
    except Exception as exc:
        logger.warning("SMTP connection failed: %s", exc)
        message = _connection_error(exc, settings)
        for index in pending:
            if results[index] is None:
                results[index] = (False, message)
    finally:
        if server is not None:
            try:
                server.quit()
            except Exception:
                pass
    return [r if r is not None else (False, "Not sent.") for r in results]


def send_smtp_email(
    to_email: str,
    subject: str,
    body: str,
    settings: Settings,
    to_name: str = "",
) -> tuple[bool, str]:
    """Send one email via the configured SMTP server. Returns (success, detail)."""
    return send_batch([OutgoingEmail(to_email, subject, body, to_name)], settings)[0]
