"""
GEO System - Competitor discovery
---------------------------------
Finds real top-ranking pages for a topic using a SearXNG JSON endpoint.
Nothing is fabricated: when every configured instance is unreachable the
result is marked ``unavailable`` with the provider errors, and callers decide
whether to surface that or let the user compare pages manually.

Configuration (optional):
    SEARXNG_INSTANCES=https://searxng.world,https://another.instance
    SEARXNG_URL=https://searxng.world          # single-instance shorthand
"""

from __future__ import annotations

import ipaddress
import os
import socket
from urllib.parse import urlparse, urlunparse

import requests

DEFAULT_SEARXNG_INSTANCES = ["https://searxng.world"]
DEFAULT_LIMIT = 5
MAX_LIMIT = 10
REQUEST_TIMEOUT = 8

# Social networks, video sites and search engines are usually poor page-to-page
# comparisons and are frequently blocked when fetched, so they are filtered out.
EXCLUDED_HOSTS = {
    "youtube.com", "youtu.be", "facebook.com", "instagram.com", "tiktok.com",
    "pinterest.com", "x.com", "twitter.com", "linkedin.com", "snapchat.com",
    "threads.net", "google.com", "bing.com", "duckduckgo.com", "yahoo.com",
    "yandex.com", "baidu.com", "searx.be", "searxng.world",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125 Safari/537.36"
    ),
    "Accept": "application/json,text/html;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def get_searxng_instances() -> list[str]:
    """Ordered SearXNG base URLs from the environment, or the default."""
    raw = os.getenv("SEARXNG_INSTANCES") or os.getenv("SEARXNG_URL") or ""
    configured = [part.strip().rstrip("/") for part in raw.split(",") if part.strip()]
    instances = configured or list(DEFAULT_SEARXNG_INSTANCES)
    # Keep order, drop duplicates and anything that is not an http(s) URL.
    seen, clean = set(), []
    for base in instances:
        parsed = urlparse(base)
        if parsed.scheme in ("http", "https") and parsed.netloc and base not in seen:
            seen.add(base)
            clean.append(base)
    return clean


def discovery_info() -> dict:
    """Non-secret provider details for /health and the Settings page."""
    instances = get_searxng_instances()
    return {
        "configured": bool(instances),
        "provider": "SearXNG",
        "instances": len(instances),
    }


def _host_of(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower().removeprefix("www.")
    except Exception:
        return ""


def _host_matches(host: str, domain: str) -> bool:
    return bool(host and domain) and (host == domain or host.endswith("." + domain))


def _is_excluded_host(host: str) -> bool:
    return any(_host_matches(host, excluded) for excluded in EXCLUDED_HOSTS)


def _clean_url(raw: str) -> str | None:
    """Return a normalised public http(s) URL, or None when unusable."""
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    if not value:
        return None
    try:
        parsed = urlparse(value)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    if parsed.username or parsed.password:
        return None
    host = (parsed.hostname or "").lower().rstrip(".")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return None
    except ValueError:
        pass
    # Normalise: lowercase host, drop fragment and default ports.
    port = parsed.port
    netloc = host
    if port and not ((parsed.scheme == "http" and port == 80) or (parsed.scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"
    path = parsed.path or "/"
    return urlunparse((parsed.scheme, netloc, path, "", parsed.query, ""))


def _dedupe_key(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path.rstrip("/") or "/"
    return f"{parsed.netloc.lower()}{path}?{parsed.query}"


def _validate_candidate(url: str, own_host: str) -> bool:
    """Public-address check for a discovered candidate (rejects SSRF targets)."""
    host = _host_of(url)
    if not host or _host_matches(host, own_host) or _is_excluded_host(host):
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def normalize_candidates(raw_results: list, own_url: str = "", limit: int = DEFAULT_LIMIT,
                         host_filter=None) -> list[dict]:
    """
    Turn provider results into clean, unique competitor candidates.

    - only public http(s) URLs
    - own site and social/video/search hosts are skipped
    - one candidate per domain for a diverse comparison set
    - ``host_filter(url) -> bool`` can be injected (tests pass a no-DNS filter)
    """
    own_host = _host_of(own_url)
    limit = min(max(int(limit), 1), MAX_LIMIT)
    check = host_filter or (lambda url: _validate_candidate(url, own_host))
    seen_urls, seen_hosts, candidates = set(), set(), []

    for item in raw_results or []:
        if not isinstance(item, dict):
            continue
        url = _clean_url(item.get("url") or item.get("link") or "")
        if not url:
            continue
        host = _host_of(url)
        key = _dedupe_key(url)
        if key in seen_urls or host in seen_hosts:
            continue
        if _host_matches(host, own_host) or _is_excluded_host(host):
            continue
        if not check(url):
            continue
        title = str(item.get("title") or "").strip()
        snippet = str(item.get("content") or item.get("snippet") or item.get("description") or "").strip()
        if not title and not snippet:
            title = host
        seen_urls.add(key)
        seen_hosts.add(host)
        candidates.append({
            "url": url,
            "domain": host,
            "title": title[:240],
            "snippet": " ".join(snippet.split())[:400],
            "position": len(candidates) + 1,
        })
        if len(candidates) >= limit:
            break
    return candidates


def _query_searxng(base: str, topic: str, timeout: int) -> list[dict]:
    response = requests.get(
        f"{base}/search",
        params={"q": topic, "format": "json", "language": "en", "safesearch": 1},
        headers=HEADERS,
        timeout=timeout,
    )
    response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as exc:
        raise ValueError("Search instance did not return JSON") from exc
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list):
        raise ValueError("Search instance returned an unexpected payload")
    return results


def discover_competitors(topic: str, own_url: str = "", limit: int = DEFAULT_LIMIT,
                         timeout: int = REQUEST_TIMEOUT, instances: list[str] | None = None,
                         host_filter=None) -> dict:
    """
    Discover real top-ranking competitor pages for ``topic``.

    Returns a structured, honest result:
        status: "ok" | "empty" | "unavailable"
        candidates: [{ url, domain, title, snippet, position }]
        provider, instance, errors, message
    """
    topic = (topic or "").strip()
    result = {
        "status": "empty",
        "topic": topic,
        "provider": "searxng",
        "instance": None,
        "candidates": [],
        "errors": [],
        "message": "",
    }
    if not topic:
        result["message"] = "A topic is needed to search for competitors."
        return result

    bases = instances if instances is not None else get_searxng_instances()
    if not bases:
        result["status"] = "unavailable"
        result["message"] = "No search instance is configured for competitor discovery."
        return result

    got_results = False
    for base in bases:
        base = base.rstrip("/")
        try:
            raw_results = _query_searxng(base, topic, timeout)
        except Exception as exc:  # network, HTTP or payload problem: try the next instance
            result["errors"].append(f"{base}: {str(exc)[:180]}")
            continue
        got_results = True
        candidates = normalize_candidates(raw_results, own_url=own_url, limit=limit, host_filter=host_filter)
        if candidates:
            result.update({
                "status": "ok",
                "instance": base,
                "candidates": candidates,
                "message": f"Found {len(candidates)} top-ranking page{'s' if len(candidates) != 1 else ''} for this topic.",
            })
            return result

    if got_results:
        result["status"] = "empty"
        result["message"] = "Search returned no usable public competitor pages for this topic."
    else:
        result["status"] = "unavailable"
        result["message"] = "Competitor discovery is temporarily unavailable. You can still compare pages manually."
    return result
