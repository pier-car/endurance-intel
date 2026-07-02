"""Renderer basato su Playwright per siti dietro WAF / con contenuto JS.

Import "lazy": Playwright e' una dipendenza opzionale (extra ``browser``).
Se non installato, l'istanziazione solleva un errore chiaro con le istruzioni.
"""

from __future__ import annotations

import logging
import random
import time
from typing import Optional

from ..config import DEFAULT_DELAY_RANGE

log = logging.getLogger("endurance.browser")

_INSTALL_HINT = (
    "Playwright non e' installato. Esegui:\n"
    '    pip install -e ".[browser]"\n'
    "    python -m playwright install chromium"
)


class BrowserClient:
    """Client headless che apre una pagina, attende il render e clicca i tab.

    Uso tipico::

        with BrowserClient() as bc:
            html = bc.get_rendered(url, wait_selector="text=RESULTS")
    """

    def __init__(
        self,
        headless: bool = True,
        delay_range: tuple[float, float] = DEFAULT_DELAY_RANGE,
        timeout_ms: int = 30_000,
        locale: str = "it-IT",
    ) -> None:
        self.headless = headless
        self.delay_range = delay_range
        self.timeout_ms = timeout_ms
        self.locale = locale
        self._pw = None
        self._browser = None
        self._context = None

    # -- context manager -- #
    def __enter__(self) -> "BrowserClient":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def start(self) -> None:
        try:
            from playwright.sync_api import sync_playwright  # type: ignore
        except ImportError as exc:  # pragma: no cover - dipende dall'ambiente
            raise RuntimeError(_INSTALL_HINT) from exc
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless)
        self._context = self._browser.new_context(
            locale=self.locale,
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
        )

    def close(self) -> None:
        for obj in (self._context, self._browser):
            try:
                if obj is not None:
                    obj.close()
            except Exception:  # pragma: no cover
                pass
        if self._pw is not None:
            try:
                self._pw.stop()
            except Exception:  # pragma: no cover
                pass
        self._context = self._browser = self._pw = None

    def _polite(self) -> None:
        time.sleep(random.uniform(*self.delay_range))

    def get_rendered(
        self,
        url: str,
        *,
        wait_selector: Optional[str] = None,
        click_selectors: Optional[list[str]] = None,
        polite: bool = True,
    ) -> str:
        """Apre ``url``, opzionalmente clicca dei tab, ritorna l'HTML renderizzato."""
        if self._context is None:
            raise RuntimeError("BrowserClient non avviato: usa 'with' o start().")
        if polite:
            self._polite()
        page = self._context.new_page()
        try:
            page.goto(url, timeout=self.timeout_ms, wait_until="domcontentloaded")
            if wait_selector:
                try:
                    page.wait_for_selector(wait_selector, timeout=self.timeout_ms)
                except Exception:
                    log.debug("wait_selector non trovato su %s: %s", url, wait_selector)
            for sel in (click_selectors or []):
                try:
                    page.click(sel, timeout=5_000)
                    page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
                except Exception:
                    log.debug("click fallito su %s: %s", url, sel)
            return page.content()
        finally:
            page.close()
