"""Package fetch: client HTTP e renderer browser."""

from __future__ import annotations

from .http_client import HttpClient, polite_sleep

__all__ = ["HttpClient", "polite_sleep", "get_browser_client"]


def get_browser_client(**kwargs):
    """Import lazy del BrowserClient (Playwright opzionale)."""
    from .browser_client import BrowserClient

    return BrowserClient(**kwargs)
