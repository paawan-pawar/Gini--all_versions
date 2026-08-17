"""
Mobile Validator v2.0 — Orchestrates the full mobile app offer validation.

Flow: Install app → Launch → AI-navigate → Add items → Apply coupon → Check result → Report
"""
import logging
from datetime import datetime
from typing import Optional

from src.core.adb_controller import ADBController
from src.core.app_manager import AppManager
from src.ai.ai_brain import AIBrain
from src.ai.tc_parser import parse_terms_and_conditions
from src.models.offer import Offer
from src.models.report import ValidationReport
from src.navigation.smart_navigator import SmartNavigator

logger = logging.getLogger("gini.mobile_validator")


class MobileValidator:
    """
    Full mobile validation pipeline.
    Uses AI Brain + Smart Navigator instead of hardcoded app logic.
    """

    def __init__(self, device_id: Optional[str] = None):
        self.adb = ADBController(device_id)
        self.app_manager = AppManager(self.adb)
        self.brain = AIBrain()

    def validate_offer(self, offer: Offer) -> ValidationReport:
        """
        Main entry point — validate an offer on a mobile app.

        Pipeline:
        1. Parse T&C with AI to understand rules
        2. Install app if needed
        3. Launch app
        4. Navigate, add items, apply coupon
        5. Check result and generate report
        """
        report = ValidationReport(
            offer_id=offer.id,
            started_at=datetime.now(),
        )

        try:
            # ── Step 1: Parse T&C ──────────────────────────────────
            logger.info("📝 Step 1: Parsing Terms & Conditions...")
            report.add_step("parse_tc", "started")

            if not offer.parsed_rules:
                offer.parsed_rules = parse_terms_and_conditions(
                    title=offer.title,
                    app_name=offer.app_name,
                    redeem_code=offer.redeem_code,
                    details=offer.details or "",
                    terms_conditions=offer.terms_conditions,
                )

            rules = offer.parsed_rules
            logger.info(f"T&C parsed: {rules.ai_summary[:100]}")
            report.add_step("parse_tc", "completed", rules.ai_summary)

            # ── Step 2: Ensure App Installed ───────────────────────
            logger.info("📱 Step 2: Ensuring app is installed...")
            report.add_step("install_app", "started")

            package_name = offer.package_name
            if not package_name and offer.playstore_url:
                package_name = AppManager.extract_package_from_url(offer.playstore_url)

            if not package_name:
                report.mark_failed(f"Cannot determine package name for {offer.app_name}")
                return report

            # Store package name back on offer
            offer.package_name = package_name

            if not self.app_manager.ensure_app_ready(package_name, offer.playstore_url):
                report.mark_failed(f"Failed to install {offer.app_name}")
                return report

            report.add_step("install_app", "completed")

            # ── Step 3: Launch App ─────────────────────────────────
            logger.info("🚀 Step 3: Launching app...")
            report.add_step("launch_app", "started")

            self.app_manager.launch(package_name)
            report.add_step("launch_app", "completed")

            # ── Step 4: Full Validation Flow ───────────────────────
            logger.info("🤖 Step 4: Running AI-powered validation flow...")
            navigator = SmartNavigator(self.adb, self.brain, report)
            result = navigator.full_validation_flow(offer, rules)

            # ── Step 5: Process Result ─────────────────────────────
            logger.info("📊 Step 5: Processing validation result...")

            if result.get("is_valid"):
                report.mark_valid(
                    discount=result.get("discount_amount"),
                    savings=result.get("savings"),
                    original=result.get("original_price"),
                    discounted=result.get("discounted_price"),
                )
            else:
                error = result.get("error_message") or result.get("explanation", "Coupon not valid")
                report.mark_invalid(reason=error)

            # ── Step 6: Generate AI Summary ────────────────────────
            try:
                summary = self.brain.generate_report_summary(
                    offer_dict=offer.to_dict(),
                    validation_result=result,
                    steps=report.steps,
                )
                report.ai_summary = summary
            except Exception as e:
                report.ai_summary = f"Validation {'passed' if result.get('is_valid') else 'failed'} for {offer.title}"
                logger.warning(f"AI summary generation failed: {e}")

            # ── Step 7: Check Expiry Red Flag ──────────────────────
            if offer.days_until_expiry <= 2:
                report.set_red_flag(
                    f"Offer expires in {offer.days_until_expiry} day(s)! "
                    f"Expiry: {offer.expiry_date.strftime('%Y-%m-%d')}"
                )
                logger.warning(f"🚩 RED FLAG: Offer expires in {offer.days_until_expiry} days!")

            # ── Save Report ────────────────────────────────────────
            report_path = report.save()
            logger.info(f"Report saved: {report_path}")

            # ── Save Offer ─────────────────────────────────────────
            offer.last_checked = datetime.now()
            offer.save()

        except Exception as e:
            logger.error(f"Validation error: {e}", exc_info=True)
            report.mark_failed(str(e))
            report.save()

        return report

    def recheck_offer(self, offer: Offer, state=None) -> ValidationReport:
        """Daily recheck path that tries to reuse existing cart/payment state.

        This is intentionally faster than a full validation:
        - does NOT clear app data
        - attempts to resume the last known activity (if available)
        - navigates to cart/checkout and reapplies the coupon
        """
        report = ValidationReport(
            offer_id=offer.id,
            started_at=datetime.now(),
        )

        try:
            # Parse rules (used for fallback item-add if cart is empty)
            report.add_step("parse_tc", "started")
            if not offer.parsed_rules:
                offer.parsed_rules = parse_terms_and_conditions(
                    title=offer.title,
                    app_name=offer.app_name,
                    redeem_code=offer.redeem_code,
                    details=offer.details or "",
                    terms_conditions=offer.terms_conditions,
                )
            rules = offer.parsed_rules
            report.add_step("parse_tc", "completed", rules.ai_summary)

            # Ensure app installed
            report.add_step("ensure_app", "started")
            package_name = offer.package_name
            if not package_name and offer.playstore_url:
                package_name = AppManager.extract_package_from_url(offer.playstore_url)
            if not package_name:
                report.mark_failed(f"Cannot determine package name for {offer.app_name}")
                report.save()
                return report
            offer.package_name = package_name

            if not self.app_manager.ensure_app_ready(package_name, offer.playstore_url):
                report.mark_failed(f"Failed to ensure app ready: {offer.app_name}")
                report.save()
                return report
            report.add_step("ensure_app", "completed")

            # Launch app
            report.add_step("launch_app", "started")
            self.app_manager.launch(package_name)

            # Attempt to resume last known activity (best-effort)
            last_activity = None
            try:
                last_activity = getattr(state, "last_activity", None) if state else None
            except Exception:
                last_activity = None
            if last_activity and last_activity != "unknown":
                self.adb.start_activity(last_activity)
            report.add_step("launch_app", "completed")

            # Fast recheck flow
            report.add_step("fast_recheck", "started")
            navigator = SmartNavigator(self.adb, self.brain, report)
            result = navigator.fast_recheck_flow(offer, rules)
            report.add_step("fast_recheck", "completed")

            # Process result
            if result.get("is_valid"):
                report.mark_valid(
                    discount=result.get("discount_amount"),
                    savings=result.get("savings"),
                    original=result.get("original_price"),
                    discounted=result.get("discounted_price"),
                )
            else:
                error = result.get("error_message") or result.get("explanation", "Coupon not valid")
                report.mark_invalid(reason=error)

            # Red-flag if expiring soon
            if offer.days_until_expiry <= 2:
                report.set_red_flag(
                    f"Offer expires in {offer.days_until_expiry} day(s)! "
                    f"Expiry: {offer.expiry_date.strftime('%Y-%m-%d')}"
                )

            report.save()
            offer.last_checked = datetime.now()
            offer.save()

        except Exception as e:
            logger.error(f"Recheck error: {e}", exc_info=True)
            report.mark_failed(str(e))
            report.save()

        return report