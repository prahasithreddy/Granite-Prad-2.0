import asyncio
import ipaddress
import socket
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import aiohttp
import certifi
from aiohttp.abc import AbstractResolver
from aiohttp.helpers import is_ip_address
from aiohttp.resolver import ThreadedResolver

MAX_BYTES = 1_000_000
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)



class CollectionError(Exception):
    """Safe, operator-readable failure, without HTTP headers or credentials."""


class RetryableCollectionError(CollectionError):
    def __init__(self, message: str, retry_after: float = 0):
        super().__init__(message)
        self.retry_after = retry_after


def retry_delay(value: str | None) -> float:
    if not value:
        return 0
    try:
        delay = float(value) if value.isdigit() else (
            parsedate_to_datetime(value) - datetime.now(UTC)
        ).total_seconds()
    except (ValueError, TypeError, OverflowError):
        return 0
    if delay > 604800:
        raise CollectionError("Source requests a delay longer than seven days; manual rescheduling required.")
    return max(0, delay)


def public_ip(host: str) -> None:
    try:
        address = ipaddress.ip_address(host)
    except ValueError as exc:
        raise CollectionError("Noncanonical IP address rejected.") from exc
    if not address.is_global or (isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped
                                  and not address.ipv4_mapped.is_global):
        raise CollectionError("Only public internet addresses may be collected.")


def validate_url(url: str) -> str:
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if (parsed.scheme not in {"http", "https"} or not host or parsed.username
                or parsed.password or parsed.port not in {None, 80, 443}):
            raise CollectionError("Only public HTTP(S) URLs on standard ports are allowed.")
        if any(character in url for character in ("\\", "\r", "\n", "\x00")):
            raise CollectionError("Invalid URL characters.")
        if "%" in host or host.endswith("."):
            raise CollectionError("Ambiguous host representation rejected.")
        try:
            ipaddress.ip_address(host)
        except ValueError:
            if is_ip_address(host):
                raise CollectionError("Noncanonical numeric host rejected.") from None
            # libc also accepts integer, short, octal and hexadecimal IPv4 forms.
            try:
                socket.inet_aton(host)
            except OSError:
                pass
            else:
                raise CollectionError("Noncanonical numeric host rejected.")
            lowered = host.lower()
            if lowered == "localhost" or lowered.endswith((".localhost", ".local", ".internal")):
                raise CollectionError("Local hosts are not allowed.") from None
        else:
            public_ip(host)
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/", parsed.query, ""))
    except ValueError as exc:
        raise CollectionError("Malformed URL.") from exc


class PublicResolver(AbstractResolver):
    def __init__(self, delegate: AbstractResolver | None = None):
        self.delegate = delegate or ThreadedResolver()

    async def resolve(self, host: str, port: int = 0, family: int = socket.AF_INET):
        records = await self.delegate.resolve(host, port, family)
        if not records:
            raise CollectionError("Host did not resolve.")
        # Reject all answers if any answer is non-public. No separate preflight lookup.
        for record in records:
            public_ip(record["host"])
        return records

    async def close(self):
        await self.delegate.close()


@dataclass(frozen=True)
class Page:
    url: str
    text: str
    status: int


async def request_page(session: aiohttp.ClientSession, url: str, *, robots: bool = False) -> Page:
    current = url
    for _ in range(5):
        current = validate_url(current)
        async with session.get(current, allow_redirects=False) as response:
            if response.status in {301, 302, 303, 307, 308}:
                location = response.headers.get("Location")
                if not location:
                    raise CollectionError("Redirect has no destination.")
                current = urljoin(current, location)
                continue
            if robots and response.status == 404:
                return Page(current, "", 404)
            if response.status == 429 or response.status >= 500:
                raise RetryableCollectionError("Source temporarily unavailable or rate-limited.",
                                               retry_delay(response.headers.get("Retry-After")))
            if response.status != 200:
                raise CollectionError(f"Source returned HTTP {response.status}; collection stopped.")
            media = response.content_type.lower()
            if media not in ({"text/plain"} if robots else {"text/html", "application/xhtml+xml"}):
                raise CollectionError("Source is not a supported text/HTML page.")
            chunks, size = [], 0
            async for chunk in response.content.iter_chunked(16384):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise CollectionError("Page exceeds the 1 MB decompressed limit.")
                chunks.append(chunk)
            try:
                text = b"".join(chunks).decode(response.charset or "utf-8", errors="replace")
            except LookupError:
                text = b"".join(chunks).decode("utf-8", errors="replace")
            return Page(current, text, response.status)
    raise CollectionError("Too many redirects.")


async def collect(url: str) -> Page:
    url = validate_url(url)
    tls = ssl.create_default_context()
    tls.load_verify_locations(cafile=certifi.where())
    connector = aiohttp.TCPConnector(resolver=PublicResolver(), use_dns_cache=False, limit=2, ssl=tls)
    timeout = aiohttp.ClientTimeout(total=20, connect=8)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout, trust_env=False,
                                     headers={"User-Agent": USER_AGENT}) as session:
        async def check_robots(target: str):
            parts = urlsplit(target)
            robots_url = urlunsplit((parts.scheme, parts.netloc, "/robots.txt", "", ""))
            policy = await request_page(session, robots_url, robots=True)
            parser = RobotFileParser()
            parser.parse(policy.text.splitlines())
            if policy.status != 404 and not parser.can_fetch(USER_AGENT, target):
                raise CollectionError("robots.txt does not permit this collection.")
            delay = parser.crawl_delay(USER_AGENT) or parser.crawl_delay("*") or 0
            rate = parser.request_rate(USER_AGENT) or parser.request_rate("*")
            if rate:
                delay = max(delay, rate.seconds / rate.requests)
            if delay > 10:
                raise CollectionError("Source crawl-delay exceeds the local collector policy; manual acquisition required.")
            await asyncio.sleep(max(1, delay))

        await check_robots(url)
        return await collect_content(session, url, check_robots)


async def collect_content(session, url, check_robots):
    """GET redirect chain with policy checks before fetching each destination."""
    current = url
    for _ in range(5):
        current = validate_url(current)
        async with session.get(current, allow_redirects=False) as response:
            if response.status in {301, 302, 303, 307, 308}:
                location = response.headers.get("Location")
                if not location:
                    raise CollectionError("Redirect has no destination.")
                current = validate_url(urljoin(current, location))
                await check_robots(current)
                continue
            if response.status == 429 or response.status >= 500:
                raise RetryableCollectionError("Source temporarily unavailable or rate-limited.",
                                               retry_delay(response.headers.get("Retry-After")))
            if response.status != 200:
                raise CollectionError(f"Source returned HTTP {response.status}; collection stopped.")
            if response.content_type not in {"text/html", "application/xhtml+xml"}:
                raise CollectionError("Source is not HTML.")
            data = bytearray()
            async for chunk in response.content.iter_chunked(16384):
                data.extend(chunk)
                if len(data) > MAX_BYTES:
                    raise CollectionError("Page exceeds the 1 MB decompressed limit.")
            return Page(current, data.decode("utf-8", errors="replace"), response.status)
    raise CollectionError("Too many content redirects.")