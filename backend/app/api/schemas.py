from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.countries import is_valid_country_code


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def validate_country_code(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Country code must be a string.")
    normalized = value.strip().upper()
    if not is_valid_country_code(normalized):
        raise ValueError(f"'{value}' is not a valid 2-letter ISO country code.")
    return normalized


def http_url(value: str) -> str:
    try:
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError("A complete http(s) URL is required.")
        if parts.username or parts.password:
            raise ValueError("URL credentials are not allowed.")
        if parts.port not in {None, 80, 443}:
            raise ValueError("Only standard web ports are allowed.")
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    return value


class LoginInput(BaseModel):
    # Passwords are opaque: never trim or normalize them.
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class ProductInput(Input):
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=4000)
    variety: str = Field(default="", max_length=100)
    finish: str = Field(default="", max_length=100)
    target_countries: list[str] = Field(default_factory=list, max_length=50)
    search_keywords: list[str] = Field(default_factory=list, max_length=30)
    status: Literal["draft", "active", "archived"] = "draft"

    @field_validator("target_countries")
    @classmethod
    def countries(cls, values: list[str]) -> list[str]:
        cleaned = []
        for v in values:
            c = validate_country_code(v)
            if c not in cleaned:
                cleaned.append(c)
        return cleaned

    @field_validator("search_keywords")
    @classmethod
    def keywords(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(v.strip().lower() for v in values if v.strip()))
        if any(len(value) > 80 for value in cleaned):
            raise ValueError("Keywords must be at most 80 characters.")
        return cleaned


class BuyerInput(Input):
    name: str = Field(min_length=2, max_length=200)
    country: str = Field(min_length=2, max_length=2)
    website: str | None = Field(default=None, max_length=2048)
    description: str = Field(default="", max_length=4000)
    address: str = Field(default="", max_length=500)
    buyer_category: str = Field(default="Unknown", min_length=1, max_length=100)
    source_url: str = Field(max_length=2048)
    source_excerpt: str = Field(min_length=10, max_length=8000)

    _country = field_validator("country")(validate_country_code)

    _source = field_validator("source_url")(http_url)

    @field_validator("website")
    @classmethod
    def website_url(cls, value: str | None) -> str | None:
        return http_url(value) if value else None


class ContactInput(Input):
    name: str = Field(default="", max_length=160)
    email: EmailStr | None = None
    phone: str = Field(default="", max_length=50)
    role: str = Field(default="", max_length=160)
    social_url: str = Field(default="", max_length=2048)
    social_platform: str = Field(default="", max_length=64)
    address: str = Field(default="", max_length=500)
    source_url: str = Field(max_length=2048)
    _source = field_validator("source_url")(http_url)

    @model_validator(mode="after")
    def validate_channel(self):
        if not self.email and not self.phone.strip() and not self.social_url.strip() and not self.address.strip():
            raise ValueError("Provide at least an email address, phone number, social link, or address.")
        return self


class JobInput(Input):
    url: str = Field(max_length=2048)
    country: str = Field(min_length=2, max_length=2)
    terms_confirmed: Literal[True]
    _url = field_validator("url")(http_url)
    _country = field_validator("country")(validate_country_code)


class RuleInput(Input):
    stale_days: int = Field(default=90, ge=1, le=730)
    evidence_weight: int = Field(default=30, ge=0, le=100)
    website_weight: int = Field(default=15, ge=0, le=100)
    contact_weight: int = Field(default=15, ge=0, le=100)
    match_weight: int = Field(default=25, ge=0, le=100)
    freshness_weight: int = Field(default=15, ge=0, le=100)


class DiscoveryInput(Input):
    product_id: str = Field(min_length=1, max_length=36)
    countries: list[str] = Field(min_length=1, max_length=25)
    max_candidates_per_country: int = Field(default=5, ge=1, le=50)
    # Industry / buyer segments to search (e.g. "importer distributor", "hotel").
    # Empty means the operator-configured default buyer-role terms.
    industries: list[str] = Field(default_factory=list, max_length=8)
    policy_acknowledged: Literal[True]

    @field_validator("industries")
    @classmethod
    def clean_industries(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(" ".join(v.split()).lower() for v in values if v.strip()))
        if any(len(value) < 2 or len(value) > 80 for value in cleaned):
            raise ValueError("Each industry must be 2 to 80 characters.")
        return cleaned

    @field_validator("countries")
    @classmethod
    def unique_countries(cls, values: list[str]) -> list[str]:
        cleaned = []
        for v in values:
            c = validate_country_code(v)
            if c in cleaned:
                raise ValueError("Select each country once.")
            cleaned.append(c)
        return cleaned


class SendEmailInput(Input):
    recipient_email: EmailStr
    recipient_name: str = Field(default="", max_length=160)
    subject: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1, max_length=20000)
    buyer_id: str | None = Field(default=None, max_length=64)
    contact_id: str | None = Field(default=None, max_length=64)

class BulkEmailInput(Input):
    """One personalised email per selected buyer. Subject/body may use {{placeholders}}."""
    buyer_ids: list[str] = Field(min_length=1, max_length=25)
    subject: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1, max_length=20000)
    product_id: str | None = Field(default=None, max_length=64)
    # Skip a recipient already emailed successfully within this many days (0 = never skip).
    skip_recent_days: int = Field(default=7, ge=0, le=365)

    @field_validator("buyer_ids")
    @classmethod
    def unique_buyers(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(v for v in values if v))
