"""
Web Validator — Validates offers on websites using Playwright.

For offers that have a website URL instead of (or in addition to) a Play Store link.
Uses Playwright for browser automation + Gemini Vision for page understanding.
"""
import logging
from datetime import datetime
from typing import Optional

from src.models.offer import Offer
from src.models.report import ValidationReport

logger = logging.getLogger("gini.web_validator")


class WebValidator:
    """
    Validate offers on websites using Playwright browser automation.
    
    Note: Playwright must be installed separately:
        pip install playwright
        playwright install chromium
    """

    def __init__(self):
        self._playwright = None
        self._browser = None

    def _ensure_playwright(self) -> bool:
        """Check if Playwright is available."""
        try:
            from playwright.sync_api import sync_playwright
            return True
        except ImportError:
            logger.error(
                "Playwright not installed. Run:\n"
                "  pip install playwright\n"
                "  playwright install chromium"
            )
            return False

    def validate_offer(self, offer: Offer) -> ValidationReport:
        """Validate an offer on a website."""
        report = ValidationReport(
            offer_id=offer.id,
            started_at=datetime.now(),
        )

        if not self._ensure_playwright():
            report.mark_failed("Playwright not installed")
            return report

        if not offer.website_url:
            report.mark_failed("No website URL provided")
            return report

        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=False)
                page = browser.new_page()

                report.add_step("open_website", "started")
                page.goto(offer.website_url, wait_until="domcontentloaded", timeout=30000)
                report.add_step("open_website", "completed")

                # Take screenshot
                screenshot_path = f"data/screenshots/{offer.id}_web.png"
                page.screenshot(path=screenshot_path)
                report.add_screenshot(screenshot_path)

                # TODO: Full web validation flow with AI navigation
                # For now, mark as pending
                report.add_step("web_validation", "pending", "Web validation coming soon")
                report.mark_failed("Web validation flow not yet fully implemented")

                browser.close()

        except Exception as e:
            logger.error(f"Web validation error: {e}")
            report.mark_failed(str(e))

        report.save()
        return report