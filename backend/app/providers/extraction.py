import json
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, unquote, urljoin, urlparse

from email_validator import EmailNotValidError, validate_email
from scrapling.parser import Selector

from app.providers.web import CollectionError

PHONE_RE = re.compile(r"\+?\d[\d\s().-]{7,17}\d")
EMAIL_RE = re.compile(r"[\w.+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CHALLENGE_TERMS = (
    "verify you are human", "complete the captcha", "access denied",
    "checking your browser", "enable javascript and cookies to continue",
)

ROLE_KEYWORDS = r"(?:Manager|Director|Owner|Proprietor|Partner|Founder|President|CEO|Buyer|Purchasing|Procurement|Sales|Marketing|Executive|Head|General Manager|Managing Director)"
PERSON_ROLE_RE = re.compile(
    r"\b([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){1,3})\s*(?:\(([^()]{3,40})\)|(?:[-–—|:]\s*|\b(?:as|is)\s+)([A-Za-z\s]{3,40}\b))",
    re.UNICODE,
)
STOP_WORDS = re.compile(
    r"\b(?:Tiles|Granite|Marble|Stone|Ceramic|Floor|Wall|India|Street|Road|Export|Limited|Pvt|Ltd|Pvt Ltd|LLC|Inc|Company|Services|Solutions|Products)\b",
    re.I,
)
PREFIX_CLEAN_RE = re.compile(
    r"^(?:Reach Us|Contact Us|Contact Person|About Us|Key Personnel|Management|Director)[:\s-]*",
    re.I,
)


@dataclass(frozen=True)
class ExtractedContact:
    name: str = ""
    role: str = ""
    email: str = ""
    phone: str = ""
    social_url: str = ""
    social_platform: str = ""
    address: str = ""


@dataclass(frozen=True)
class Extracted:
    name: str
    text: str
    emails: list[str]
    description: str = ""
    phone: str = ""
    contacts: list[ExtractedContact] = field(default_factory=list)
    social_links: dict[str, str] = field(default_factory=dict)
    address: str = ""


def _clean(value: str | None) -> str:
    return " ".join((value or "").split())


def clean_phone(p: str | None) -> str:
    if not p:
        return ""
    cleaned = _clean(p)
    cleaned = re.sub(r"^(?:Call|Tel|Phone|Mobile|Toll Free|WhatsApp)[:\s-]*", "", cleaned, flags=re.I).strip()
    if re.match(r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}$", cleaned):
        return ""
    digits = [c for c in cleaned if c.isdigit()]
    if len(digits) < 8 or len(digits) > 16:
        return ""
    return cleaned[:50]


def clean_name(n: str | None) -> str:
    if not n:
        return ""
    return PREFIX_CLEAN_RE.sub("", _clean(n)).strip()[:160]


def clean_social_url(url: str | None) -> tuple[str, str] | None:
    if not url:
        return None
    url = url.strip()
    if any(b in url.lower() for b in [
        "sharer.php", "/share?", "/share/", "intent/tweet", "pin/create",
        "cws/share", "addthis.com", "sharethis.com", "dialog/share",
    ]):
        return None
    try:
        p = urlparse(url)
    except Exception:
        return None
    domain = p.netloc.lower().replace("www.", "")
    platform = None
    if "linkedin.com" in domain:
        if any(x in p.path for x in ["/company/", "/in/", "/school/"]):
            platform = "linkedin"
    elif "facebook.com" in domain:
        if len(p.path.strip("/")) > 1 and not any(x in p.path for x in ["dialog", "policies", "help", "privacy"]):
            platform = "facebook"
    elif "instagram.com" in domain:
        if len(p.path.strip("/")) > 1 and not any(x in p.path for x in ["explore", "developer", "about", "accounts"]):
            platform = "instagram"
    elif "twitter.com" in domain or "x.com" in domain:
        if len(p.path.strip("/")) > 1 and not any(x in p.path for x in ["search", "hashtag", "home", "privacy", "tos", "intent"]):
            platform = "twitter"
    elif "youtube.com" in domain or "youtu.be" in domain:
        if any(x in p.path for x in ["/channel/", "/@", "/c/", "/user/"]):
            platform = "youtube"
    elif "wa.me" in domain or "whatsapp.com" in domain:
        platform = "whatsapp"
    elif "pinterest.com" in domain or "pinterest.co" in domain:
        if len(p.path.strip("/")) > 1:
            platform = "pinterest"

    if not platform:
        return None

    scheme = p.scheme or "https"
    if platform == "facebook" and "profile.php" in p.path:
        qs = parse_qs(p.query)
        fid = qs.get("id", [""])[0]
        clean_url = f"{scheme}://{p.netloc}{p.path}?id={fid}" if fid else f"{scheme}://{p.netloc}{p.path}"
    elif platform == "whatsapp":
        clean_url = f"{scheme}://{p.netloc}{p.path}".rstrip("/")
    else:
        clean_url = f"{scheme}://{p.netloc}{p.path}".rstrip("/")
    return platform, clean_url


def extract_phone_from_whatsapp(wa_url: str) -> str:
    p = urlparse(wa_url)
    digits = ""
    if "wa.me" in p.netloc:
        digits = re.sub(r"\D", "", p.path)
    elif "whatsapp.com" in p.netloc:
        qs = parse_qs(p.query)
        raw = qs.get("phone", [""])[0] or p.path
        digits = re.sub(r"\D", "", raw)
    if len(digits) >= 10:
        return f"+{digits}"
    return ""


def _extract_address_from_jsonld(item) -> str:
    if not isinstance(item, dict):
        return ""
    addr = item.get("address")
    if not addr:
        return ""
    if isinstance(addr, str):
        return " ".join(addr.split())
    if isinstance(addr, dict):
        parts = []
        street = addr.get("streetAddress")
        if street and isinstance(street, str):
            parts.append(street.strip())
        locality = addr.get("addressLocality")
        if locality and isinstance(locality, str):
            parts.append(locality.strip())
        region = addr.get("addressRegion")
        if region and isinstance(region, str):
            r_str = region.strip()
            if r_str and r_str not in parts and locality not in r_str:
                parts.append(r_str)
            elif locality and locality in r_str and not street:
                parts.append(r_str)
        postal = addr.get("postalCode")
        if postal and isinstance(postal, (str, int)):
            parts.append(str(postal).strip())
        country = addr.get("addressCountry")
        if isinstance(country, dict):
            country = country.get("name", "")
        if country and isinstance(country, str) and country.strip() not in parts:
            parts.append(country.strip())
        full = ", ".join(p for p in parts if p)
        return " ".join(full.split())
    return ""


def extract_address(page: Selector) -> str:
    # 1. JSON-LD structured address
    for node in page.css('script[type="application/ld+json"]::text').getall():
        try:
            d = json.loads(node)
        except (json.JSONDecodeError, TypeError):
            continue
        items = d if isinstance(d, list) else [d]
        for it in items:
            addr = _extract_address_from_jsonld(it)
            if addr and len(addr) >= 15:
                return addr

    # 2. HTML5 <address> tag
    addr_text = " ".join(page.css("address::text").getall()).strip()
    if 15 <= len(addr_text) <= 300:
        return " ".join(addr_text.split())

    # 3. Microdata itemprop="address"
    for node in page.css('[itemprop="address"]::text').getall():
        cleaned = " ".join(node.split())
        if 15 <= len(cleaned) <= 300:
            return cleaned

    # 4. Search visible text containers for labeled address or street/area patterns
    for el_text in page.css("p::text, div::text, li::text, span::text").getall():
        cleaned = " ".join(el_text.split())
        if 20 <= len(cleaned) <= 250:
            m = re.search(r"^(?:Address|Registered Office|Head Office|Works|Showroom|Plant)[:\s-]+(.+)", cleaned, re.I)
            if m:
                cand = m.group(1).strip()
                if len(cand) >= 15:
                    return cand
            if re.search(r"\b(?:Industrial Area|Sukher|Morbi|Ambawadi|Circular Road|Westend Marg|Plot No|Road No)\b", cleaned, re.I) and any(c.isdigit() for c in cleaned):
                if not any(bad in cleaned.lower() for bad in ["function()", "var ", "const ", "review_", '{"', ";}"]):
                    return cleaned

    return ""


def _org_name_from_jsonld(page: Selector) -> str:
    for node in page.css('script[type="application/ld+json"]::text').getall():
        try:
            data = json.loads(node)
        except (json.JSONDecodeError, TypeError):
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") in (
                "Organization", "Corporation", "LocalBusiness"
            ):
                name = _clean(item.get("name") if isinstance(item.get("name"), str) else "")
                if name:
                    return name[:200]
    return ""


def _company_name(page: Selector) -> str:
    strategies = (
        lambda: _org_name_from_jsonld(page),
        lambda: page.css('meta[property="og:site_name"]::attr(content)').get(),
        lambda: page.css('meta[property="og:title"]::attr(content)').get(),
        lambda: page.css("h1::text").get(),
        lambda: page.css("h2::text").get(),
        lambda: page.css("title::text").get(),
    )
    for strategy in strategies:
        value = _clean(strategy())
        if value:
            return value[:200]
    return ""


def _description(page: Selector, text: str) -> str:
    for selector in ('meta[name="description"]::attr(content)', 'meta[property="og:description"]::attr(content)'):
        value = _clean(page.css(selector).get())
        if value:
            return value[:500]
    return text[:300]


def extract(html: str) -> Extracted:
    page = Selector(html)
    text = " ".join(page.get_all_text(ignore_tags=("script", "style", "noscript", "svg", "iframe")).split())
    name = _company_name(page)

    if not name or len(text) < 30:
        raise CollectionError("Insufficient source text/title. Add this candidate manually after review.")
    if any(term in text.lower() for term in CHALLENGE_TERMS):
        raise CollectionError("Source presents an access restriction. No bypass attempted.")

    extracted_persons: list[dict] = []
    seen_persons: set[tuple[str, str]] = set()
    raw_phones: list[str] = []
    raw_emails: list[str] = []
    social_links: dict[str, str] = {}

    # 1. Parse JSON-LD metadata for telephone, email, sameAs (social), contact points, and personnel
    for node in page.css('script[type="application/ld+json"]::text').getall():
        try:
            data = json.loads(node)
        except (json.JSONDecodeError, TypeError):
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            p = clean_phone(str(item.get("telephone", "")))
            if p and p not in raw_phones:
                raw_phones.append(p)
            e = _clean(str(item.get("email", ""))).lower()
            if e and e not in raw_emails:
                raw_emails.append(e)

            # Social links in sameAs
            if "sameAs" in item:
                sa = item["sameAs"] if isinstance(item["sameAs"], list) else [item["sameAs"]]
                for s in sa:
                    s_clean = clean_social_url(str(s))
                    if s_clean:
                        plat, surl = s_clean
                        if plat not in social_links:
                            social_links[plat] = surl

            # Contact points
            if "contactPoint" in item:
                cps = item["contactPoint"] if isinstance(item["contactPoint"], list) else [item["contactPoint"]]
                for cp in cps:
                    if isinstance(cp, dict):
                        cp_p = clean_phone(str(cp.get("telephone", "")))
                        cp_e = _clean(str(cp.get("email", ""))).lower()
                        cp_n = clean_name(str(cp.get("name", "")))
                        cp_r = _clean(str(cp.get("contactType", "")))
                        if cp_p and cp_p not in raw_phones:
                            raw_phones.append(cp_p)
                        if cp_e and cp_e not in raw_emails:
                            raw_emails.append(cp_e)
                        if cp_n:
                            extracted_persons.append({
                                "name": cp_n, "role": cp_r, "phone": cp_p, "email": cp_e
                            })

            # Person entities
            for p_key in ["employee", "founder", "alumni", "member"]:
                if p_key in item:
                    peeps = item[p_key] if isinstance(item[p_key], list) else [item[p_key]]
                    for person in peeps:
                        if isinstance(person, dict):
                            p_n = clean_name(str(person.get("name", "")))
                            p_r = _clean(str(person.get("jobTitle", p_key)))
                            p_p = clean_phone(str(person.get("telephone", "")))
                            p_e = _clean(str(person.get("email", ""))).lower()
                            if p_p and p_p not in raw_phones:
                                raw_phones.append(p_p)
                            if p_e and p_e not in raw_emails:
                                raw_emails.append(p_e)
                            if p_n:
                                extracted_persons.append({
                                    "name": p_n, "role": p_r, "phone": p_p, "email": p_e
                                })

    # 2. Extract links: tel:, mailto:, and social media links
    for a in page.css("a"):
        href = a.css("::attr(href)").get() or ""
        if href.startswith("tel:"):
            tel_val = clean_phone(unquote(href[4:].split("?")[0]))
            if tel_val and tel_val not in raw_phones:
                raw_phones.append(tel_val)
        elif href.startswith("mailto:"):
            em_val = unquote(href[7:].split("?")[0]).strip().lower()
            if em_val and em_val not in raw_emails:
                raw_emails.append(em_val)
        else:
            s_clean = clean_social_url(href)
            if s_clean:
                plat, surl = s_clean
                if plat not in social_links:
                    social_links[plat] = surl
                if plat == "whatsapp":
                    wa_ph = extract_phone_from_whatsapp(surl)
                    if wa_ph and wa_ph not in raw_phones:
                        raw_phones.append(wa_ph)

    # 3. Known phone element identifiers
    for p_id in ("#pns_details", "#tollfree", "#tollfree1"):
        el_txt = page.css(f"{p_id}::text").get()
        if el_txt:
            p_val = clean_phone(el_txt)
            if p_val and p_val not in raw_phones:
                raw_phones.append(p_val)

    # 4. Search for person with executive/buyer/manager role in text blocks
    for element_text in page.css("p::text, div::text, li::text, h2::text, h3::text, h4::text").getall():
        cleaned_block = _clean(element_text)
        if 5 <= len(cleaned_block) <= 250:
            m = PERSON_ROLE_RE.search(cleaned_block)
            if m:
                cand_name = clean_name(m.group(1))
                cand_role = (m.group(2) or m.group(3) or "").strip()
                if re.search(ROLE_KEYWORDS, cand_role, re.I) and not STOP_WORDS.search(cand_name):
                    key = (cand_name.lower(), cand_role.lower())
                    if key not in seen_persons:
                        seen_persons.add(key)
                        extracted_persons.append({
                            "name": cand_name, "role": cand_role, "phone": "", "email": ""
                        })

    # 5. Extract general candidate emails from page text and validate them
    for candidate in EMAIL_RE.findall(text):
        if candidate.lower() not in raw_emails and not candidate.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
            raw_emails.append(candidate.lower())

    emails_validated: list[str] = []
    for email in raw_emails[:200]:
        try:
            normalized = validate_email(email, check_deliverability=False).normalized
            if normalized not in emails_validated:
                emails_validated.append(normalized)
        except EmailNotValidError:
            continue

    # 6. Extract phone numbers from page text near contact keywords if no phone found yet
    if not raw_phones:
        for match in PHONE_RE.finditer(text):
            start = max(0, match.start() - 30)
            end = min(len(text), match.end() + 30)
            context = text[start:end].lower()
            if any(k in context for k in ("call", "tel", "phone", "mobile", "contact", "+")):
                p_cand = clean_phone(match.group(0))
                if p_cand and p_cand not in raw_phones:
                    raw_phones.append(p_cand)
                    if len(raw_phones) >= 3:
                        break

    # 7. Deduplicate phone numbers by the last 10 digits
    deduped_phones: list[str] = []
    seen_digit_keys: set[str] = set()
    for p in raw_phones:
        digits_key = "".join(c for c in p if c.isdigit())[-10:]
        if digits_key and digits_key not in seen_digit_keys:
            seen_digit_keys.add(digits_key)
            deduped_phones.append(p)

    primary_phone = deduped_phones[0] if deduped_phones else ""
    primary_email = emails_validated[0] if emails_validated else ""

    # 8. Extract physical address
    extracted_address = extract_address(page)

    # 9. Assemble structured ExtractedContact list
    structured_contacts: list[ExtractedContact] = []
    used_emails: set[str] = set()
    used_phones: set[str] = set()

    # 9a. Named persons
    for person in extracted_persons:
        p_phone = person.get("phone") or primary_phone
        p_email = person.get("email") or primary_email
        if p_phone:
            used_phones.add("".join(c for c in p_phone if c.isdigit())[-10:])
        if p_email:
            used_emails.add(p_email.lower())
        structured_contacts.append(ExtractedContact(
            name=person.get("name", ""),
            role=person.get("role", ""),
            email=p_email,
            phone=p_phone,
        ))

    # 9b. Primary company phone & email if no persons were detected
    if not structured_contacts:
        if primary_email or primary_phone:
            structured_contacts.append(ExtractedContact(
                name="",
                role="General Contact",
                email=primary_email,
                phone=primary_phone,
            ))
            if primary_email:
                used_emails.add(primary_email.lower())
            if primary_phone:
                used_phones.add("".join(c for c in primary_phone if c.isdigit())[-10:])

    # 9c. Remaining distinct emails
    for em in emails_validated:
        if em.lower() not in used_emails and len(structured_contacts) < 15:
            used_emails.add(em.lower())
            structured_contacts.append(ExtractedContact(
                name="", role="Email Contact", email=em, phone=""
            ))

    # 9d. Remaining distinct phones
    for ph in deduped_phones:
        dk = "".join(c for c in ph if c.isdigit())[-10:]
        if dk not in used_phones and len(structured_contacts) < 15:
            used_phones.add(dk)
            structured_contacts.append(ExtractedContact(
                name="", role="Phone Contact", email="", phone=ph
            ))

    # 9e. Social media profiles & messaging channels
    platform_role_names = {
        "linkedin": "LinkedIn Profile",
        "whatsapp": "WhatsApp Chat",
        "facebook": "Facebook Page",
        "instagram": "Instagram Profile",
        "twitter": "Twitter / X Profile",
        "youtube": "YouTube Channel",
        "pinterest": "Pinterest Profile",
    }
    for platform, surl in social_links.items():
        role_label = platform_role_names.get(platform, f"{platform.title()} Account")
        wa_phone = extract_phone_from_whatsapp(surl) if platform == "whatsapp" else ""
        structured_contacts.append(ExtractedContact(
            name="",
            role=role_label,
            phone=wa_phone,
            social_url=surl,
            social_platform=platform,
        ))

    # 9f. Physical Address contact
    if extracted_address:
        structured_contacts.append(ExtractedContact(
            name="",
            role="Head Office",
            address=extracted_address,
        ))

    description = _description(page, text)
    return Extracted(
        name=name,
        text=text[:8000],
        emails=sorted(emails_validated)[:30],
        description=description,
        phone=primary_phone,
        contacts=structured_contacts,
        social_links=social_links,
        address=extracted_address,
    )

# Pages that usually publish a company's email, phone and address. Ordered by how
# likely they are to contain direct contact details. Multilingual so non-English
# markets work too (kontakt, contacto, contatti, impressum, ...).
CONTACT_LINK_RE = re.compile(
    r"contact|kontakt|contacto|contato|contatti|impressum|enquir|inquir|reach[-_ ]?us|"
    r"get[-_ ]?in[-_ ]?touch|about|ueber-uns|uber-uns|qui-sommes|chi-siamo|quienes-somos",
    re.I,
)
SKIP_LINK_RE = re.compile(r"\.(?:pdf|jpe?g|png|gif|webp|svg|zip|docx?|xlsx?)(?:$|\?)", re.I)


def _site(host: str) -> str:
    return host.lower().removeprefix("www.")


def contact_page_links(html: str, base_url: str, limit: int = 2) -> list[str]:
    """Same-site links to contact/about pages, most promising first.

    Only http(s) links on the page's own host are returned; the collector still applies
    robots.txt, public-IP and size checks when it fetches them.
    """
    base = urlparse(base_url)
    if not base.hostname:
        return []
    site = _site(base.hostname)
    page = Selector(html)
    scored: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for index, anchor in enumerate(page.css("a")):
        href = (anchor.css("::attr(href)").get() or "").strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        label = _clean(" ".join(anchor.css("::text").getall()))
        target = urljoin(base_url, href).split("#")[0]
        parts = urlparse(target)
        if parts.scheme not in {"http", "https"} or not parts.hostname or _site(parts.hostname) != site:
            continue
        if SKIP_LINK_RE.search(parts.path) or target.rstrip("/") == base_url.split("#")[0].rstrip("/"):
            continue
        haystack = f"{parts.path} {label}"
        key = f"{site}{parts.path.rstrip('/')}?{parts.query}"
        if not CONTACT_LINK_RE.search(haystack) or key in seen:
            continue
        seen.add(key)
        rank = 0 if re.search(r"contact|kontakt|contacto|contato|contatti|enquir|inquir|reach|touch", haystack, re.I) else 1
        scored.append((rank, index, target))
    return [url for _rank, _index, url in sorted(scored)[:limit]]
