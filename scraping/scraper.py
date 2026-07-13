"""Scrape a URL with Playwright, then extract structured data with the LLM.

Pipeline: render page (Playwright) -> collect visible text -> LLM extracts
rows/summary per natural-language instructions -> save CSV + SQLite.
Includes respectful randomised delays.
"""

from __future__ import annotations

import csv
import random
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from auto.config import Settings, get_settings
from auto.llm.base import LLMProvider
from auto.llm.factory import build_llm
from auto.logging_config import get_logger
from auto.storage.database import Database
from auto.storage.models import ScrapeExtraction

logger = get_logger(__name__)

SCRAPE_SYSTEM_PROMPT = (
    "You are a precise web-data extraction engine. Given the visible text of a "
    "web page and the user's instructions, extract the requested information. "
    "Return a JSON object with a 'summary' string and an 'items' array of flat "
    "objects (rows). Use consistent keys across all rows. If nothing matches, "
    "return an empty 'items' array."
)


@dataclass
class ScrapeOutcome:
    url: str
    instructions: str
    extraction: ScrapeExtraction
    csv_path: Optional[str]
    scrape_id: int


class WebScraper:
    def __init__(
        self,
        settings: Optional[Settings] = None,
        llm: Optional[LLMProvider] = None,
        db: Optional[Database] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm = llm or build_llm(self.settings)
        self.db = db or Database(self.settings.database_path())

    # ------------------------------------------------------------------ #
    def _polite_delay(self) -> None:
        cfg = self.settings.config.scraping
        delay = random.uniform(cfg.min_delay_seconds, cfg.max_delay_seconds)
        logger.debug("Polite delay: %.1fs", delay)
        time.sleep(delay)

    # ------------------------------------------------------------------ #
    def fetch_page_text(self, url: str) -> str:
        """Render ``url`` with Playwright and return visible body text."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "Playwright is not installed. Run: pip install playwright "
                "&& python -m playwright install chromium"
            ) from exc

        cfg = self.settings.config.scraping
        logger.info("Scraping %s", url)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=cfg.headless)
            context = browser.new_context(user_agent=cfg.user_agent)
            page = context.new_page()
            try:
                page.goto(
                    url,
                    timeout=cfg.timeout_seconds * 1000,
                    wait_until="domcontentloaded",
                )
                self._polite_delay()  # let JS settle + be respectful
                text = page.inner_text("body")
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(f"Failed to load {url}: {exc}") from exc
            finally:
                context.close()
                browser.close()

        return text[: cfg.max_content_chars]

    # ------------------------------------------------------------------ #
    def extract(self, page_text: str, instructions: str) -> ScrapeExtraction:
        prompt = (
            f"User instructions:\n{instructions}\n\n"
            f"Page content:\n{page_text}"
        )
        return self.llm.complete_json(
            prompt, schema=ScrapeExtraction, system=SCRAPE_SYSTEM_PROMPT
        )

    # ------------------------------------------------------------------ #
    def scrape(
        self, url: str, instructions: str, save_csv: bool = True
    ) -> ScrapeOutcome:
        """Full scrape pipeline -> persisted result."""
        page_text = self.fetch_page_text(url)
        extraction = self.extract(page_text, instructions)
        logger.info(
            "Extracted %d item(s) from %s", len(extraction.items), url
        )

        csv_path: Optional[str] = None
        if save_csv and extraction.items:
            csv_path = self._write_csv(url, extraction.items)

        scrape_id = self.db.record_scrape(
            url=url,
            instructions=instructions,
            summary=extraction.summary,
            rows=extraction.items,
            csv_path=csv_path,
        )

        return ScrapeOutcome(
            url=url,
            instructions=instructions,
            extraction=extraction,
            csv_path=csv_path,
            scrape_id=scrape_id,
        )

    # ------------------------------------------------------------------ #
    def _write_csv(self, url: str, rows: list[dict[str, Any]]) -> str:
        # Union of keys across rows -> stable header.
        headers: list[str] = []
        for row in rows:
            for key in row:
                if key not in headers:
                    headers.append(key)

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"scrape_{timestamp}.csv"
        path: Path = self.settings.csv_dir() / filename

        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=headers)
            writer.writeheader()
            for row in rows:
                writer.writerow({k: row.get(k, "") for k in headers})

        logger.info("Wrote %d rows to %s", len(rows), path)
        return str(path)
