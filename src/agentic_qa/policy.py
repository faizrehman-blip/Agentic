"""Domain allow/blocklist enforcement for outbound tool calls."""
from __future__ import annotations
from urllib.parse import urlparse
from .config import settings


class PolicyError(Exception):
    """Raised when a URL violates the configured domain policy."""


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def check_url(url: str) -> None:
    """Raise PolicyError if URL violates allow/blocklist."""
    host = _host(url)
    if not host:
        raise PolicyError(f"URL has no host: {url}")

    for blocked in settings.blocklist:
        if host == blocked or host.endswith("." + blocked):
            raise PolicyError(f"Domain '{host}' is blocked by policy")

    allow = settings.allowlist
    if allow:
        if not any(host == a or host.endswith("." + a) for a in allow):
            raise PolicyError(f"Domain '{host}' not in allowlist")


def is_allowed(url: str) -> bool:
    try:
        check_url(url)
        return True
    except PolicyError:
        return False
