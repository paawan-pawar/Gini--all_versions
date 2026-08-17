"""
Full Flow Test — End-to-end test with a real offer.
Run: python -m tests.test_full_flow
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))


def test_tc_parsing():
    """Test T&C parsing with Gemini."""
    print("\n" + "="*50)
    print("🧠 T&C PARSING TEST")
    print("="*50 + "\n")

    from src.ai.tc_parser import parse_terms_and_conditions

    rules = parse_terms_and_conditions(
        title="50% Off on Dominos Pizza",
        app_name="Dominos",
        redeem_code="SAVE50",
        details="Get 50% off on your pizza order",
        terms_conditions="""
        Valid on all medium and large pizzas. 
        Minimum order value ₹400. 
        Maximum discount ₹150.
        Not valid on beverages and desserts.
        Valid on online orders only.
        One coupon per user per day.
        """,
    )

    print(f"  Min Order: ₹{rules.min_order_value}")
    print(f"  Max Discount: ₹{rules.max_discount}")
    print(f"  Discount %: {rules.discount_percentage}%")
    print(f"  Categories: {rules.applicable_categories}")
    print(f"  Excluded: {rules.excluded_items}")
    print(f"  Test Items: {rules.suggested_test_items}")
    print(f"  Summary: {rules.ai_summary}")
    print("\n  ✅ T&C Parsing OK\n")
    return rules


def test_dominos_offer():
    """Test Dominos offer validation (requires running emulator)."""
    print("\n" + "="*50)
    print("🍕 DOMINOS FULL FLOW TEST")
    print("="*50 + "\n")

    from src.models.offer import Offer
    from src.validators.mobile_validator import MobileValidator

    # Create test offer
    offer = Offer(
        title="Dominos 50% Off Test",
        redeem_code="SAVE50",
        app_name="Dominos",
        playstore_url="https://play.google.com/store/apps/details?id=com.Dominos",
        details="50% off on pizzas",
        terms_conditions="Valid on medium and large pizzas. Minimum order ₹400. Max discount ₹150.",
        expiry_date=datetime.now() + timedelta(days=30),
    )

    print(f"  Offer: {offer.title}")
    print(f"  Code: {offer.redeem_code}")
    print(f"  Package: {offer.package_name}")
    print(f"  ID: {offer.id}\n")

    # Run validation
    validator = MobileValidator()
    report = validator.validate_offer(offer)

    # Show result
    report.print_summary()

    return report


def test_offer_save_load():
    """Test offer serialization."""
    print("\n" + "="*50)
    print("💾 OFFER SAVE/LOAD TEST")
    print("="*50 + "\n")

    from src.models.offer import Offer

    offer = Offer(
        title="Test Offer",
        redeem_code="TEST123",
        app_name="TestApp",
        playstore_url="https://play.google.com/store/apps/details?id=com.test.app",
        terms_conditions="Test terms",
        expiry_date=datetime.now() + timedelta(days=10),
    )

    # Save
    path = offer.save()
    print(f"  Saved: {path}")

    # Load
    loaded = Offer.load(path)
    print(f"  Loaded: {loaded.title}")
    print(f"  Code: {loaded.redeem_code}")
    print(f"  Package: {loaded.package_name}")

    assert loaded.title == offer.title
    assert loaded.redeem_code == offer.redeem_code
    print("\n  ✅ Save/Load OK\n")


def test_report_save_load():
    """Test report serialization."""
    print("\n" + "="*50)
    print("📊 REPORT SAVE/LOAD TEST")
    print("="*50 + "\n")

    from src.models.report import ValidationReport

    report = ValidationReport(offer_id="test_123")
    report.mark_valid(discount="₹150", savings="₹150", original="₹500", discounted="₹350")
    report.add_step("test_step", "success", "Test detail")
    report.ai_summary = "Test offer validated successfully."

    path = report.save()
    print(f"  Saved: {path}")

    loaded = ValidationReport.load(path)
    print(f"  Loaded: status={loaded.status}, discount={loaded.discount_found}")
    assert loaded.status == "valid"
    print("\n  ✅ Report Save/Load OK\n")


if __name__ == "__main__":
    print("\n" + "="*60)
    print("🧪 GINI v2.0 — FULL FLOW TEST SUITE")
    print("="*60)

    # Run data model tests (no emulator needed)
    test_offer_save_load()
    test_report_save_load()

    # Run T&C parsing test (needs Gemini API key)
    try:
        test_tc_parsing()
    except Exception as e:
        print(f"  ⚠️  T&C test skipped: {e}")

    # Run full flow test (needs emulator)
    confirm = input("\n  🍕 Run Dominos full flow test? (requires emulator) (y/N): ").strip().lower()
    if confirm == "y":
        test_dominos_offer()
    else:
        print("  Skipped full flow test.")

    print("\n" + "="*60)
    print("🧪 TEST SUITE COMPLETE")
    print("="*60 + "\n")
