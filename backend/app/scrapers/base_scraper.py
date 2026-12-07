"""
Abstract base class for all scheme scrapers.

Two fetch strategies are provided:
  - fetch_static(url): requests + BeautifulSoup, for plain server-rendered HTML.
  - fetch_rendered(url): Playwright (Chromium), for JS-heavy sites where the
    scheme listing/detail content is injected client-side.

Concrete scrapers (one per government/scholarship source) subclass
BaseScraper, pick whichever fetch strategy their target site needs, and
implement `scrape()` to return a list of RawScrapedScheme. Site-specific
CSS/XPath selectors live ONLY in the concrete subclasses — this base class
has no knowledge of any particular site's markup.

Error handling philosophy: a single page/item failure must never crash the
whole run. `scrape()` implementations should catch per-item parsing errors,
append a message to `self.errors`, and continue with the next item. Network-
level failures (timeouts, 4xx/5xx, DNS errors) are handled centrally here in
fetch_static/fetch_rendered with retries + backoff, and also get logged to
`self.errors` rather than raised, so a source going down doesn't block other
sources in the same scheduled run.
"""
import logging
import time
from abc import ABC, abstractmethod
from typing import List, Optional

import requests
from bs4 import BeautifulSoup

from app.scrapers.schema import RawScrapedScheme

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 "
        "AIStudentSchemePortalBot/1.0 (+educational final-year project)"
    )
}


class ScraperFetchError(Exception):
    """Raised when a page could not be fetched after all retries."""


class BaseScraper(ABC):
    #: Human-readable source name, used in ScraperLogs (e.g. "National Scholarship Portal")
    source_name: str = "unknown_source"

    #: Base URL of the site being scraped, used for resolving relative links
    base_url: str = ""

    #: Max retry attempts for a single HTTP request
    max_retries: int = 3

    #: Seconds to wait between retries (exponential backoff applied on top)
    retry_backoff_seconds: float = 2.0

    #: Seconds to wait between consecutive requests to be a polite scraper
    request_delay_seconds: float = 1.0

    def __init__(self):
        self.errors: List[str] = []
        self._session: Optional[requests.Session] = None

    # ---- Static (BeautifulSoup + Requests) fetch ---------------------------------

    def _get_session(self) -> requests.Session:
        if self._session is None:
            self._session = requests.Session()
            self._session.headers.update(DEFAULT_HEADERS)
        return self._session

    def fetch_static(self, url: str, timeout: int = 20) -> Optional[BeautifulSoup]:
        """
        Fetch a server-rendered page and return a parsed BeautifulSoup object.
        Returns None (and logs to self.errors) if the page could not be
        fetched after all retries — callers should check for None.
        """
        session = self._get_session()
        last_exception: Optional[Exception] = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = session.get(url, timeout=timeout)
                response.raise_for_status()
                time.sleep(self.request_delay_seconds)
                return BeautifulSoup(response.text, "html.parser")
            except requests.exceptions.RequestException as exc:
                last_exception = exc
                wait = self.retry_backoff_seconds * attempt
                logger.warning(
                    "[%s] Attempt %d/%d failed for %s: %s. Retrying in %.1fs.",
                    self.source_name, attempt, self.max_retries, url, exc, wait,
                )
                time.sleep(wait)

        message = f"Failed to fetch {url} after {self.max_retries} attempts: {last_exception}"
        logger.error("[%s] %s", self.source_name, message)
        self.errors.append(message)
        return None

    # ---- JS-rendered (Playwright) fetch ------------------------------------------

    def fetch_rendered(
        self,
        url: str,
        wait_for_selector: Optional[str] = None,
        timeout_ms: int = 30000,
    ) -> Optional[BeautifulSoup]:
        """
        Fetch a JS-rendered page using Playwright (Chromium headless), wait
        for a selector that indicates the content has loaded, and return the
        fully-rendered DOM as a BeautifulSoup object so downstream parsing
        code can use the same API regardless of fetch strategy.

        Playwright is imported lazily inside this method so environments
        that only scrape static sites don't need the browser binaries
        installed to import this module.
        """
        try:
            from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
        except ImportError:
            message = (
                "Playwright is not installed. Run `pip install playwright` and "
                "`playwright install chromium` to enable JS-rendered scraping."
            )
            logger.error("[%s] %s", self.source_name, message)
            self.errors.append(message)
            return None

        last_exception: Optional[Exception] = None

        for attempt in range(1, self.max_retries + 1):
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True)
                    try:
                        page = browser.new_page(user_agent=DEFAULT_HEADERS["User-Agent"])
                        page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
                        if wait_for_selector:
                            page.wait_for_selector(wait_for_selector, timeout=timeout_ms)
                        html = page.content()
                    finally:
                        browser.close()
                time.sleep(self.request_delay_seconds)
                return BeautifulSoup(html, "html.parser")
            except PlaywrightTimeoutError as exc:
                last_exception = exc
                wait = self.retry_backoff_seconds * attempt
                logger.warning(
                    "[%s] Playwright timeout (attempt %d/%d) for %s: %s. Retrying in %.1fs.",
                    self.source_name, attempt, self.max_retries, url, exc, wait,
                )
                time.sleep(wait)
            except Exception as exc:  # noqa: BLE001 — Playwright can raise many browser-level errors
                last_exception = exc
                wait = self.retry_backoff_seconds * attempt
                logger.warning(
                    "[%s] Playwright error (attempt %d/%d) for %s: %s. Retrying in %.1fs.",
                    self.source_name, attempt, self.max_retries, url, exc, wait,
                )
                time.sleep(wait)

        message = f"Failed to render {url} after {self.max_retries} attempts: {last_exception}"
        logger.error("[%s] %s", self.source_name, message)
        self.errors.append(message)
        return None

    # ---- Link validation ----------------------------------------------------------

    def is_link_alive(self, url: str, timeout: int = 10) -> bool:
        """
        Cheap HEAD-based liveness check used by the cleaning pipeline to drop
        schemes whose official/application link is broken. Falls back to GET
        if the server doesn't support HEAD (common on government sites).
        """
        session = self._get_session()
        try:
            response = session.head(url, timeout=timeout, allow_redirects=True)
            if response.status_code < 400:
                return True
            # Some servers reject HEAD but allow GET
            response = session.get(url, timeout=timeout, stream=True)
            return response.status_code < 400
        except requests.exceptions.RequestException as exc:
            logger.warning("[%s] Link check failed for %s: %s", self.source_name, url, exc)
            return False

    def close(self):
        if self._session is not None:
            self._session.close()
            self._session = None

    # ---- Contract every concrete scraper must implement --------------------------

    @abstractmethod
    def scrape(self) -> List[RawScrapedScheme]:
        """
        Run the full scrape for this source and return a list of
        RawScrapedScheme. Implementations should catch per-item errors
        internally (append to self.errors) rather than raising, so one bad
        item doesn't abort the whole source.
        """
        raise NotImplementedError
