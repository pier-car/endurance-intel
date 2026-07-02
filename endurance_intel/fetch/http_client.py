"""Client HTTP "polite" basato su requests: retry, backoff, User-Agent.

NB: per ``enduranceonline.it`` questo client NON basta perche' il sito e'
dietro un WAF che blocca le richieste non-browser (HTTP 999). Usalo per fonti
che espongono HTML statico o API; per EOL usa ``browser_client``.
"""

from __future__ import annotations

import logging
import random
import time
from typing import Optional

import requests

from ..config import (
    DEFAULT_BASE_BACKOFF,
    DEFAULT_DELAY_RANGE,
    DEFAULT_MAX_BACKOFF,
    DEFAULT_MAX_RETRIES,
    DEFAULT_TIMEOUT,
    RETRY_STATUS_CODES,
)

log = logging.getLogger("endurance.http")

_FALLBACK_USER_AGENTS: tuple[str, ...] = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) "
    "Gecko/20100101 Firefox/124.0",
)


def _random_user_agent() -> str:
    return random.choice(_FALLBACK_USER_AGENTS)


def polite_sleep(delay_range: tuple[float, float] = DEFAULT_DELAY_RANGE) -> None:
    low, high = delay_range
    time.sleep(random.uniform(low, high))


class HttpClient:
    """GET resiliente con retry/backoff esponenziale e jitter."""

    def __init__(
        self,
        delay_range: tuple[float, float] = DEFAULT_DELAY_RANGE,
        max_retries: int = DEFAULT_MAX_RETRIES,
        base_backoff: float = DEFAULT_BASE_BACKOFF,
        max_backoff: float = DEFAULT_MAX_BACKOFF,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.session = requests.Session()
        self.delay_range = delay_range
        self.max_retries = max_retries
        self.base_backoff = base_backoff
        self.max_backoff = max_backoff
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": _random_user_agent(),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }

    def _backoff(self, attempt: int, retry_after: Optional[float]) -> float:
        base = retry_after if (retry_after and retry_after > 0) \
            else self.base_backoff * (2 ** attempt)
        base = min(base, self.max_backoff)
        return random.uniform(base / 2.0, base * 1.5)

    @staticmethod
    def _parse_retry_after(value: Optional[str]) -> Optional[float]:
        if not value:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def get(self, url: str, *, polite: bool = True) -> requests.Response:
        if polite:
            polite_sleep(self.delay_range)
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                resp = self.session.get(
                    url, headers=self._headers(), timeout=self.timeout,
                    allow_redirects=True,
                )
            except requests.RequestException as exc:
                last_exc = exc
                wait = self._backoff(attempt, None)
                log.warning("Network error %s (%d/%d): %s — sleep %.1fs",
                            url, attempt + 1, self.max_retries, exc, wait)
                time.sleep(wait)
                continue
            if resp.status_code in RETRY_STATUS_CODES:
                wait = self._backoff(
                    attempt, self._parse_retry_after(resp.headers.get("Retry-After"))
                )
                log.warning("HTTP %d %s (%d/%d) — sleep %.1fs",
                            resp.status_code, url, attempt + 1, self.max_retries, wait)
                time.sleep(wait)
                continue
            if resp.encoding is None or resp.encoding.lower() in {"iso-8859-1", "latin-1"}:
                resp.encoding = "utf-8"
            return resp
        if last_exc is not None:
            raise last_exc
        raise requests.HTTPError(f"Too many retries on {url}")

    def get_text(self, url: str, *, polite: bool = True) -> str:
        resp = self.get(url, polite=polite)
        resp.raise_for_status()
        return resp.text
