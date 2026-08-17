"""
Gini v2.0 — Agentic AI Offer Validator
Main entry point with Rich CLI interface.

Modes:
  validate   — Validate a new offer
  recheck    — Run daily rechecks on saved offers
  reports    — View all validation reports
  status     — Check device and system status
"""
import sys
import logging
from datetime import datetime
from pathlib import Path

# Setup path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(name)-20s │ %(levelname)-7s │ %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("gini")

# Suppress noisy loggers
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("google").setLevel(logging.WARNING)

from src.utils.config import Config
from src.models.offer import Offer
from src.models.report import ValidationReport
from src.reports.report_generator import ReportGenerator
from src.scheduler.scheduler import Scheduler


BANNER = r"""
   ██████╗ ██╗███╗   ██╗██╗    ██╗   ██╗██████╗    ██████╗ 
  ██╔════╝ ██║████╗  ██║██║    ██║   ██║╚════██╗  ██╔═████╗
  ██║  ███╗██║██╔██╗ ██║██║    ██║   ██║ █████╔╝  ██║██╔██║
  ██║   ██║██║██║╚██╗██║██║    ╚██╗ ██╔╝██╔═══╝   ████╔╝██║
  ╚██████╔╝██║██║ ╚████║██║     ╚████╔╝ ███████╗  ╚██████╔╝
   ╚═════╝ ╚═╝╚═╝  ╚═══╝╚═╝      ╚═══╝  ╚══════╝   ╚═════╝ 
  ═══════════════════════════════════════════════════════════
          🤖  Agentic AI Offer Validator
  ═══════════════════════════════════════════════════════════
"""


def print_banner():
    print(BANNER)

    # Show config warnings
    warnings = Config.validate()
    for w in warnings:
        print(f"  {w}")
    if warnings:
        print()


def collect_offer_details() -> Offer:
    """Interactive prompt to collect offer details from user."""
    print("\n┌─────────────────────────────────────────────────┐")
    print("│           📝 ENTER OFFER DETAILS                │")
    print("└─────────────────────────────────────────────────┘\n")

    app_name = input("  📱 App Name (e.g., Dominos, Zomato, MakeMyTrip): ").strip()
    if not app_name:
        print("  ❌ App name is required!")
        return None

    title = input("  📋 Offer Title: ").strip()
    if not title:
        title = f"{app_name} Offer"

    redeem_code = input("  🔑 Redeem/Coupon Code: ").strip().upper()
    if not redeem_code:
        print("  ❌ Redeem code is required!")
        return None

    playstore_url = input("  🔗 Play Store Link (or press Enter to skip): ").strip()
    package_name = None
    if not playstore_url:
        package_name = input("  📦 Package Name (optional if app already installed): ").strip() or None
    website_url = input("  🌐 Website URL (or press Enter to skip): ").strip()

    details = input("  📄 Details (optional, press Enter to skip): ").strip()

    print("\n  📜 Terms & Conditions (paste below, press Enter twice when done):")
    tc_lines = []
    empty_count = 0
    while True:
        line = input("     ")
        if not line:
            empty_count += 1
            if empty_count >= 1:  # Single empty line to finish
                break
        else:
            empty_count = 0
            tc_lines.append(line)
    terms_conditions = "\n".join(tc_lines)

    # Expiry date
    expiry_str = input("  📅 Expiry Date (YYYY-MM-DD, or press Enter for 30 days): ").strip()
    if expiry_str:
        try:
            expiry_date = datetime.strptime(expiry_str, "%Y-%m-%d")
        except ValueError:
            print("  ⚠️  Invalid date format, using 30 days from now")
            from datetime import timedelta
            expiry_date = datetime.now() + timedelta(days=30)
    else:
        from datetime import timedelta
        expiry_date = datetime.now() + timedelta(days=30)

    # Create offer
    offer = Offer(
        title=title,
        redeem_code=redeem_code,
        app_name=app_name,
        playstore_url=playstore_url or None,
        package_name=package_name,
        website_url=website_url or None,
        details=details or None,
        terms_conditions=terms_conditions,
        expiry_date=expiry_date,
    )

    # Print summary
    print("\n┌─────────────────────────────────────────────────┐")
    print("│           📋 OFFER SUMMARY                      │")
    print("├─────────────────────────────────────────────────┤")
    print(f"│  Title:    {offer.title[:37]:<37} │")
    print(f"│  App:      {offer.app_name[:37]:<37} │")
    print(f"│  Code:     {offer.redeem_code[:37]:<37} │")
    print(f"│  Expiry:   {offer.expiry_date.strftime('%Y-%m-%d'):<37} │")
    if offer.playstore_url:
        print(f"│  Play:     {offer.playstore_url[:37]:<37} │")
    if offer.website_url:
        print(f"│  Web:      {offer.website_url[:37]:<37} │")
    print(f"│  Package:  {(offer.package_name or 'auto-detect')[:37]:<37} │")
    print("└─────────────────────────────────────────────────┘")

    confirm = input("\n  ✅ Proceed with validation? (Y/n): ").strip().lower()
    if confirm == "n":
        print("  Cancelled.")
        return None

    return offer


def run_validation():
    """Run validation mode — collect offer details and validate."""
    offer = collect_offer_details()
    if not offer:
        return

    # Save offer
    offer.save()
    print(f"\n  💾 Offer saved: {offer.id}")

    # Determine validation type
    if offer.needs_app:
        print("\n  📱 Mobile App Validation Mode")
        print("  ─────────────────────────────")
        print("  Make sure your Android emulator is running!\n")

        from src.validators.mobile_validator import MobileValidator
        validator = MobileValidator()
        report = validator.validate_offer(offer)

    elif offer.needs_web:
        print("\n  🌐 Web Validation Mode")
        print("  ─────────────────────────────")

        from src.validators.web_validator import WebValidator
        validator = WebValidator()
        report = validator.validate_offer(offer)

    else:
        print("  ❌ No Play Store link or website URL provided. Cannot validate.")
        return

    # Display report
    report.print_summary()

    # Schedule for daily checks if valid
    if report.status == "valid":
        schedule = input("\n  📅 Schedule daily rechecks? (Y/n): ").strip().lower()
        if schedule != "n":
            scheduler = Scheduler()
            scheduler.schedule_offer(offer, validation_status=report.status, report=report)
            print("  ✅ Scheduled for daily rechecking!")


def run_recheck():
    """Run daily rechecks on all scheduled offers."""
    print("\n  📅 Running daily rechecks...")
    print("  ─────────────────────────────\n")

    scheduler = Scheduler()
    scheduler.print_status()

    confirm = input("  Run all pending checks? (Y/n): ").strip().lower()
    if confirm == "n":
        return

    results = scheduler.run_daily_checks()

    if not results:
        print("  ✅ No offers need rechecking right now.")
        return

    print(f"\n  Completed {len(results)} rechecks:\n")
    for report in results:
        icon = "✅" if report.status == "valid" else "❌" if report.status in ("invalid", "failed") else "⏰"
        print(f"    {icon} {report.offer_id}: {report.status}")


def view_reports():
    """View all validation reports."""
    generator = ReportGenerator()
    generator.print_all_reports()

    # Ask to view specific report
    offer_id = input("  🔍 Enter offer ID for details (or press Enter to skip): ").strip()
    if offer_id:
        reports = generator.get_offer_reports(offer_id)
        if reports:
            for r in reports:
                r.print_summary()
        else:
            print(f"  No reports found for: {offer_id}")


def check_status():
    """Check device and system status."""
    print("\n  🔍 Checking system status...")
    print("  ─────────────────────────────\n")

    # Config check
    print("  ⚙️  Configuration:")
    warnings = Config.validate()
    if warnings:
        for w in warnings:
            print(f"     {w}")
    else:
        print("     ✅ All config OK")

    # Device check
    try:
        from src.core.device_manager import DeviceManager
        dm = DeviceManager()
        dm.print_status()
    except Exception as e:
        print(f"\n  ❌ Device Error: {e}")
        print("     Make sure your Android emulator is running.")

    # Scheduler status
    scheduler = Scheduler()
    scheduler.print_status()


def main():
    """Main entry point."""
    print_banner()

    if len(sys.argv) > 1:
        mode = sys.argv[1].lower()
    else:
        print("  Choose a mode:\n")
        print("    1. 🔍 validate  — Validate a new offer")
        print("    2. 📅 recheck   — Run daily rechecks")
        print("    3. 📊 reports   — View all reports")
        print("    4. 📱 status    — Check device status")
        print("    5. ❌ exit      — Exit\n")

        choice = input("  Enter choice (1-5): ").strip()
        mode_map = {"1": "validate", "2": "recheck", "3": "reports", "4": "status", "5": "exit"}
        mode = mode_map.get(choice, choice)

    if mode == "validate":
        run_validation()
    elif mode == "recheck":
        run_recheck()
    elif mode == "reports":
        view_reports()
    elif mode == "status":
        check_status()
    elif mode == "exit":
        print("  Goodbye! 👋")
    else:
        print(f"  Unknown mode: {mode}")
        print("  Usage: python -m src.main [validate|recheck|reports|status]")


if __name__ == "__main__":
    main()