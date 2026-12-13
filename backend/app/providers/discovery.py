"""No-key search adapter. Access restrictions cause explicit failure, never evasion."""
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup

from app.providers.web import CollectionError, Page, collect, validate_url


@dataclass(frozen=True)
class SearchHit:
    url: str
    title: str
    snippet: str


class SearchProvider(Protocol):
    name: str

    async def search(self, query: str, country: str) -> Page: ...

    def parse(self, page: Page) -> list[SearchHit]: ...


# DuckDuckGo region codes. Countries without a dedicated region search worldwide
# ("wt-wt"); the country name is always part of the query text as well.
DDG_REGIONS = {
    "AR": "ar-es", "AU": "au-en", "AT": "at-de", "BE": "be-nl", "BR": "br-pt", "BG": "bg-bg",
    "CA": "ca-en", "CL": "cl-es", "CN": "cn-zh", "CO": "co-es", "HR": "hr-hr", "CZ": "cz-cs",
    "DK": "dk-da", "EE": "ee-et", "FI": "fi-fi", "FR": "fr-fr", "DE": "de-de", "GR": "gr-el",
    "HK": "hk-tzh", "HU": "hu-hu", "IN": "in-en", "ID": "id-en", "IE": "ie-en", "IL": "il-he",
    "IT": "it-it", "JP": "jp-jp", "KR": "kr-kr", "LV": "lv-lv", "LT": "lt-lt", "MY": "my-en",
    "MX": "mx-es", "NL": "nl-nl", "NZ": "nz-en", "NO": "no-no", "PE": "pe-es", "PH": "ph-en",
    "PL": "pl-pl", "PT": "pt-pt", "RO": "ro-ro", "RU": "ru-ru", "SG": "sg-en", "SK": "sk-sk",
    "SI": "sl-sl", "ZA": "za-en", "ES": "es-es", "SE": "se-sv", "CH": "ch-de", "TW": "tw-tzh",
    "TH": "th-th", "TR": "tr-tr", "UA": "ua-uk", "GB": "uk-en", "US": "us-en", "VN": "vn-vi",
    "AE": "xa-en", "SA": "xa-en", "QA": "xa-en", "KW": "xa-en", "OM": "xa-en", "BH": "xa-en",
}


def ddg_region(country: str) -> str:
    return DDG_REGIONS.get(country.upper(), "wt-wt")


def bing_market(country: str) -> str:
    # Bing's `cc` takes the ISO-3166 alpha-2 code; the UK is "gb".
    return country.lower()


class DuckDuckGoHTML:
    name = "DuckDuckGo HTML"
    terms_url = "https://duckduckgo.com/terms"

    async def search(self, query: str, country: str) -> Page:
        params = urlencode({"q": query, "kl": ddg_region(country)})
        try:
            return await collect(f"https://html.duckduckgo.com/html/?{params}")
        except CollectionError as exc:
            if "HTTP 202" in str(exc):
                raise CollectionError(
                    "Free search provider did not serve results (HTTP 202 / possible access challenge). "
                    "No bypass attempted. This is unavailable search coverage, not evidence that no buyers exist."
                ) from exc
            raise

    def parse(self, page: Page) -> list[SearchHit]:
        soup = BeautifulSoup(page.text, "html.parser")
        if soup.select_one('#challenge-form, .anomaly-modal, form[action*="anomaly"]'):
            raise CollectionError("Search provider presented an access challenge. No bypass attempted.")
        hits = []
        for result in soup.select(".result")[:30]:
            link = result.select_one("a.result__a")
            if not link or not link.get("href"):
                continue
            href = urljoin(page.url, link["href"])
            parts = urlsplit(href)
            host = parts.hostname or ""
            if host == "duckduckgo.com" or host.endswith(".duckduckgo.com"):
                href = parse_qs(parts.query).get("uddg", [""])[0]
            try:
                href = validate_url(href)
            except CollectionError:
                continue
            snippet = result.select_one(".result__snippet")
            hits.append(SearchHit(href, link.get_text(" ", strip=True)[:300],
                                  snippet.get_text(" ", strip=True)[:1500] if snippet else ""))
        if not hits and not soup.select_one(".no-results, .no-results__message"):
            raise CollectionError("Search layout unavailable, blocked or changed. No company URLs were invented.")
        return hits


class BingHTML:
    """Second no-key provider so a single blocked source does not stall every run."""

    name = "Bing HTML"
    terms_url = "https://www.bing.com/new/termsofuse"

    async def search(self, query: str, country: str) -> Page:
        params = urlencode({"q": query, "cc": bing_market(country), "setlang": "en"})
        try:
            return await collect(f"https://www.bing.com/search?{params}")
        except CollectionError as exc:
            if "HTTP 202" in str(exc):
                raise CollectionError(
                    "Free search provider did not serve results (HTTP 202 / possible access challenge). "
                    "No bypass attempted. This is unavailable search coverage, not evidence that no buyers exist."
                ) from exc
            raise

    def parse(self, page: Page) -> list[SearchHit]:
        soup = BeautifulSoup(page.text, "html.parser")
        if soup.select_one("#b_captchaimg, form#b_captchaForm"):
            raise CollectionError("Search provider presented an access challenge. No bypass attempted.")
        hits = []
        for result in soup.select("li.b_algo, #b_results > li")[:30]:
            link = result.select_one("h2 a")
            if not link or not link.get("href"):
                continue
            try:
                href = validate_url(urljoin(page.url, link["href"]))
            except CollectionError:
                continue
            snippet = result.select_one(".b_caption p, .b_snippet, p")
            hits.append(SearchHit(href, link.get_text(" ", strip=True)[:300],
                                  snippet.get_text(" ", strip=True)[:1500] if snippet else ""))
        if not hits and not soup.select_one("#b_results"):
            raise CollectionError("Search layout unavailable, blocked or changed. No company URLs were invented.")
        return hits


# Ordered fallback chain: a source going down (challenge, layout change, outage)
# no longer stalls discovery entirely. Each provider's own terms/robots rules
# still apply; there is no bypass of either provider's access controls.
PROVIDERS: list[SearchProvider] = [DuckDuckGoHTML(), BingHTML()]


def provider_by_name(name: str) -> SearchProvider:
    return next((provider for provider in PROVIDERS if provider.name == name), PROVIDERS[0])


def get_provider() -> SearchProvider:
    return PROVIDERS[0]


def get_providers() -> list[SearchProvider]:
    return PROVIDERS