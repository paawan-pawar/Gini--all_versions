"""
Report Generator — Creates, manages, and retrieves validation reports.

Handles:
- Generating valid/invalid/expired reports
- Red flag warnings for early expiration
- Listing and filtering reports
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.utils.config import Config
from src.models.report import ValidationReport

logger = logging.getLogger("gini.reports")


class ReportGenerator:
    """Manages validation reports."""

    def __init__(self):
        self.reports_dir = Config.REPORTS_DIR
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    def get_all_reports(self) -> list[ValidationReport]:
        """Get all reports across all categories."""
        reports = []
        for category in ["valid", "invalid", "expired"]:
            reports.extend(self.get_reports_by_type(category))
        return sorted(reports, key=lambda r: r.started_at or datetime.min, reverse=True)

    def get_reports_by_type(self, report_type: str) -> list[ValidationReport]:
        """Get reports filtered by type (valid/invalid/expired)."""
        type_dir = self.reports_dir / report_type
        if not type_dir.exists():
            return []

        reports = []
        for path in type_dir.glob("*.json"):
            try:
                reports.append(ValidationReport.load(path))
            except Exception as e:
                logger.warning(f"Failed to load report {path}: {e}")
        return reports

    def get_offer_reports(self, offer_id: str) -> list[ValidationReport]:
        """Get all reports for a specific offer."""
        reports = []
        for category in ["valid", "invalid", "expired"]:
            type_dir = self.reports_dir / category
            if not type_dir.exists():
                continue
            for path in type_dir.glob(f"{offer_id}_*.json"):
                try:
                    reports.append(ValidationReport.load(path))
                except Exception:
                    continue
        return sorted(reports, key=lambda r: r.started_at or datetime.min, reverse=True)

    def get_latest_report(self, offer_id: str) -> Optional[ValidationReport]:
        """Get the most recent report for an offer."""
        reports = self.get_offer_reports(offer_id)
        return reports[0] if reports else None

    def generate_expired_report(self, offer_id: str, reason: str = "Offer expired") -> ValidationReport:
        """Generate an expired report when an offer is no longer valid."""
        report = ValidationReport(
            offer_id=offer_id,
            started_at=datetime.now(),
        )
        report.mark_expired(reason=reason)
        report.ai_summary = f"Offer {offer_id} has expired. {reason}"
        report.save()
        logger.info(f"Expired report generated: {offer_id}")
        return report

    def generate_red_flag_report(self, offer_id: str, reason: str,
                                  base_report: ValidationReport = None) -> ValidationReport:
        """Generate a red flag warning report."""
        if base_report:
            base_report.set_red_flag(reason)
            base_report.save()
            return base_report

        report = ValidationReport(
            offer_id=offer_id,
            started_at=datetime.now(),
        )
        report.set_red_flag(reason)
        report.mark_invalid(reason=f"RED FLAG: {reason}")
        report.save()
        logger.warning(f"🚩 Red flag report: {offer_id} — {reason}")
        return report

    def print_all_reports(self):
        """Print a formatted table of all reports."""
        reports = self.get_all_reports()

        if not reports:
            print("\n  📭 No reports found yet.\n")
            return

        print("\n╔══════════════════════════════════════════════════════════════════╗")
        print("║                      📊 ALL VALIDATION REPORTS                  ║")
        print("╠═══════════════════╦════════════╦══════════════╦═════════════════╣")
        print("║ Offer ID          ║ Status     ║ Discount     ║ Date            ║")
        print("╠═══════════════════╬════════════╬══════════════╬═════════════════╣")

        for r in reports:
            icons = {"valid": "✅", "invalid": "❌", "expired": "⏰", "failed": "💥", "pending": "⏳"}
            icon = icons.get(r.status, "❓")
            flag = "🚩" if r.red_flag else "  "

            oid = r.offer_id[:17]
            status = f"{icon} {r.status}"
            discount = (r.discount_found or r.max_savings or "—")[:12]
            date = r.started_at.strftime("%Y-%m-%d %H:%M") if r.started_at else "—"

            print(f"║ {flag}{oid:<16}║ {status:<11}║ {discount:<13}║ {date:<16}║")

        print("╚═══════════════════╩════════════╩══════════════╩═════════════════╝")
        print(f"  Total: {len(reports)} reports\n")
