"""
Scheduler — Daily rechecking of validated offers.

Manages recurring validation checks:
- Recheck valid offers daily to ensure they're still working
- Generate expired reports when offers stop working
- Send red flag warnings when offers expire unexpectedly
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.utils.config import Config
from src.models.offer import Offer
from src.models.report import ValidationReport
from src.state.state_manager import StateManager
from src.reports.report_generator import ReportGenerator

logger = logging.getLogger("gini.scheduler")


class Scheduler:
    """Manages daily offer rechecks."""

    def __init__(self):
        self.state_manager = StateManager()
        self.report_generator = ReportGenerator()

    def run_daily_checks(self) -> list[ValidationReport]:
        """
        Run all pending daily rechecks.
        
        For each active offer state:
        1. Check if it needs rechecking (> 20 hours since last check)
        2. Launch the app and re-validate the coupon
        3. Update state and generate report if status changed
        """
        active_states = self.state_manager.list_active_states()
        logger.info(f"Daily check: {len(active_states)} active offers to check")

        results = []
        for state in active_states:
            if not self.state_manager.needs_recheck(state.offer_id):
                logger.info(f"Skipping {state.offer_id} — checked recently")
                continue

            logger.info(f"Rechecking: {state.offer_id}")
            report = self._recheck_offer(state)
            results.append(report)

        # Check for expiry warnings
        self.check_expiry_warnings()

        return results

    def _recheck_offer(self, state) -> ValidationReport:
        """Recheck a single offer from its saved state."""
        from src.validators.mobile_validator import MobileValidator

        try:
            # Load the offer data
            offer_data = state.data.get("offer_data", {})
            if not offer_data:
                # Try loading from saved offer file
                offer_path = Config.OFFERS_DIR / f"{state.offer_id}.json"
                if offer_path.exists():
                    offer = Offer.load(offer_path)
                else:
                    logger.warning(f"No offer data for {state.offer_id}")
                    return self._mark_state_error(state, "No offer data found")
            else:
                offer = Offer.from_dict(offer_data)

            # Check if offer has expired by date
            if offer.is_expired:
                logger.info(f"Offer expired by date: {state.offer_id}")
                self.state_manager.close_state(state.offer_id, "expired_by_date")
                return self.report_generator.generate_expired_report(
                    state.offer_id,
                    f"Offer expired on {offer.expiry_date.strftime('%Y-%m-%d')}"
                )

            # Run full validation
            validator = MobileValidator()
            report = validator.recheck_offer(offer, state=state)

            # Update state based on result
            if report.status == "valid":
                self.state_manager.update_state(
                    state.offer_id,
                    validation_status="valid",
                    screenshot_path=report.screenshots[-1] if report.screenshots else None,
                )
            elif report.status in ("invalid", "expired"):
                # Offer stopped working — close state. Return the actual report (invalid/expired).
                self.state_manager.close_state(state.offer_id, f"became_{report.status}")
                return report
            else:
                self.state_manager.update_state(
                    state.offer_id,
                    validation_status=report.status,
                )

            return report

        except Exception as e:
            logger.error(f"Recheck failed for {state.offer_id}: {e}")
            return self._mark_state_error(state, str(e))

    def _mark_state_error(self, state, error: str) -> ValidationReport:
        """Create an error report for a failed recheck."""
        report = ValidationReport(
            offer_id=state.offer_id,
            started_at=datetime.now(),
        )
        report.mark_failed(error)
        report.save()
        return report

    def check_expiry_warnings(self):
        """Check all active offers for upcoming expiration and send warnings."""
        for state in self.state_manager.list_active_states():
            offer_data = state.data.get("offer_data", {})
            expiry_str = offer_data.get("expiry_date")

            if not expiry_str:
                continue

            try:
                expiry = datetime.fromisoformat(expiry_str)
                days_left = (expiry - datetime.now()).days

                if days_left <= 0:
                    # Already expired
                    logger.warning(f"🚩 {state.offer_id} has EXPIRED!")
                    self.state_manager.close_state(state.offer_id, "expired")
                    self.report_generator.generate_expired_report(
                        state.offer_id,
                        f"Offer expired on {expiry.strftime('%Y-%m-%d')}"
                    )

                elif days_left <= 2:
                    # Expiring soon — red flag
                    logger.warning(f"🚩 {state.offer_id} expires in {days_left} day(s)!")
                    self.report_generator.generate_red_flag_report(
                        state.offer_id,
                        f"Offer expires in {days_left} day(s) on {expiry.strftime('%Y-%m-%d')}"
                    )

            except (ValueError, TypeError):
                continue

    def schedule_offer(self, offer: Offer, validation_status: str = "valid",
                       report: Optional[ValidationReport] = None):
        """Schedule an offer for daily rechecking after initial validation."""
        from src.core.adb_controller import ADBController

        try:
            adb = ADBController()
            activity = adb.get_current_activity()
        except Exception:
            activity = "unknown"

        # Prefer the in-memory report snapshot (most accurate), else fallback to disk.
        last_screenshot = ""
        items_in_cart: list[str] = []
        if report is not None:
            if report.screenshots:
                last_screenshot = report.screenshots[-1]
            items_in_cart = list(report.items_selected or [])
        else:
            try:
                latest = self.report_generator.get_latest_report(offer.id)
                if latest:
                    if latest.screenshots:
                        last_screenshot = latest.screenshots[-1]
                    items_in_cart = list(latest.items_selected or [])
            except Exception:
                last_screenshot = ""
                items_in_cart = []

        self.state_manager.save_state(
            offer_id=offer.id,
            package_name=offer.package_name or "",
            activity=activity,
            screenshot_path=last_screenshot,
            items_in_cart=items_in_cart,
            coupon_code=offer.redeem_code,
            validation_status=validation_status,
            offer_data=offer.to_dict(),
        )
        logger.info(f"Offer scheduled for daily checks: {offer.id}")

    def print_status(self):
        """Print status of all scheduled offers."""
        states = self.state_manager.list_active_states()

        if not states:
            print("\n  📭 No offers scheduled for daily checks.\n")
            return

        print("\n╔══════════════════════════════════════════════════════════╗")
        print("║              📅 SCHEDULED DAILY CHECKS                  ║")
        print("╠════════════════════╦══════════════╦══════════════════════╣")
        print("║ Offer ID           ║ Last Status  ║ Last Checked         ║")
        print("╠════════════════════╬══════════════╬══════════════════════╣")

        for s in states:
            oid = s.offer_id[:18]
            status = s.last_status[:12]
            checked = s.last_checked.strftime("%Y-%m-%d %H:%M") if s.last_checked else "Never"
            print(f"║ {oid:<19}║ {status:<13}║ {checked:<21}║")

        print("╚════════════════════╩══════════════╩══════════════════════╝")
        print(f"  Active: {len(states)} offers\n")
