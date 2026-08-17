"""Quick validation of all modules - no emulator needed."""
import sys
sys.path.insert(0, '.')

# Force UTF-8 output
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

def run_tests():
    print("\n" + "="*50)
    print("  GINI v2.0 - MODULE TESTS")
    print("="*50 + "\n")
    passed = 0
    failed = 0

    # Test 1: Offer save/load
    try:
        from src.models.offer import Offer
        from datetime import datetime, timedelta
        offer = Offer(
            title="Test Offer", redeem_code="TEST123", app_name="TestApp",
            playstore_url="https://play.google.com/store/apps/details?id=com.test.app",
            terms_conditions="Test terms", expiry_date=datetime.now() + timedelta(days=10),
        )
        path = offer.save()
        loaded = Offer.load(path)
        assert loaded.title == offer.title
        assert loaded.redeem_code == offer.redeem_code
        assert loaded.package_name == "com.test.app"
        print("  [PASS] Offer save/load + package extraction")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] Offer save/load: {e}")
        failed += 1

    # Test 2: Report save/load
    try:
        from src.models.report import ValidationReport
        report = ValidationReport(offer_id="test_123")
        report.mark_valid(discount="Rs 150", savings="Rs 150")
        report.add_step("test_step", "success", "detail")
        rpath = report.save()
        loaded_r = ValidationReport.load(rpath)
        assert loaded_r.status == "valid"
        assert loaded_r.discount_found == "Rs 150"
        print("  [PASS] Report save/load")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] Report save/load: {e}")
        failed += 1

    # Test 3: OfferRules
    try:
        from src.models.offer_rules import OfferRules
        rules = OfferRules(min_order_value=400, max_discount=150, discount_percentage=50)
        d = rules.to_dict()
        loaded_rules = OfferRules.from_dict(d)
        assert loaded_rules.min_order_value == 400
        assert loaded_rules.max_discount == 150
        print("  [PASS] OfferRules serialize/deserialize")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] OfferRules: {e}")
        failed += 1

    # Test 4: UI Automator
    try:
        from src.utils.ui_automator import parse_ui_xml, find_by_text, find_clickable, extract_all_text
        xml = (
            '<?xml version="1.0" ?>'
            '<hierarchy rotation="0">'
            '<node text="Add to Cart" class="android.widget.Button" '
            'bounds="[100,200][300,250]" clickable="true" resource-id="btn_add" '
            'content-desc="" checkable="false" checked="false" enabled="true" '
            'focusable="false" focused="false" scrollable="false" '
            'long-clickable="false" password="false" selected="false" '
            'package="com.test" hint="" />'
            '<node text="Rs 499" class="android.widget.TextView" '
            'bounds="[100,300][300,350]" clickable="false" resource-id="price" '
            'content-desc="" checkable="false" checked="false" enabled="true" '
            'focusable="false" focused="false" scrollable="false" '
            'long-clickable="false" password="false" selected="false" '
            'package="com.test" hint="" />'
            '</hierarchy>'
        )
        elems = parse_ui_xml(xml)
        assert len(elems) == 2, f"Expected 2 elements, got {len(elems)}"
        assert elems[0].text == "Add to Cart"
        assert elems[0].center == (200, 225)

        found = find_by_text(elems, "cart")
        assert len(found) == 1

        clickable = find_clickable(elems)
        assert len(clickable) == 1

        texts = extract_all_text(elems)
        assert "Add to Cart" in texts
        assert "Rs 499" in texts

        print("  [PASS] UI Automator (parse, find, extract)")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] UI Automator: {e}")
        failed += 1

    # Test 5: Config
    try:
        from src.utils.config import Config
        assert Config.SCREENSHOT_DIR.exists()
        assert Config.REPORTS_DIR.exists()
        assert Config.STATES_DIR.exists()
        assert Config.OFFERS_DIR.exists()
        print("  [PASS] Config + directory creation")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] Config: {e}")
        failed += 1

    # Test 6: T&C Fallback Parser
    try:
        from src.ai.tc_parser import _fallback_parse
        rules = _fallback_parse(
            "50% Off", "Dominos", "50% off pizzas",
            "Minimum order Rs 400. Maximum discount Rs 150. Not valid on beverages."
        )
        assert rules.min_order_value == 400.0, f"Got {rules.min_order_value}"
        assert rules.max_discount == 150.0, f"Got {rules.max_discount}"
        assert len(rules.suggested_test_items) > 0
        print("  [PASS] T&C Fallback Parser")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] T&C Parser: {e}")
        failed += 1

    # Test 7: ReportGenerator
    try:
        from src.reports.report_generator import ReportGenerator
        rg = ReportGenerator()
        all_reports = rg.get_all_reports()
        print(f"  [PASS] ReportGenerator ({len(all_reports)} reports)")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] ReportGenerator: {e}")
        failed += 1

    # Test 8: StateManager
    try:
        from src.state.state_manager import StateManager
        sm = StateManager()
        sm.save_state("unit_test_state", "com.test", "TestActivity", "test.png",
                       ["item1"], "CODE1", "valid", {"title": "Test"})
        state = sm.load_state("unit_test_state")
        assert state.is_active
        assert state.package_name == "com.test"
        sm.close_state("unit_test_state", "test_done")
        state2 = sm.load_state("unit_test_state")
        assert not state2.is_active
        print("  [PASS] StateManager (save/load/close)")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] StateManager: {e}")
        failed += 1

    # Test 9: Scheduler init
    try:
        from src.scheduler.scheduler import Scheduler
        sched = Scheduler()
        active = sched.state_manager.list_active_states()
        print(f"  [PASS] Scheduler ({len(active)} active states)")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] Scheduler: {e}")
        failed += 1

    # Test 10: AI Brain init
    try:
        from src.ai.ai_brain import AIBrain
        brain = AIBrain()
        # Test fallback validation
        result = brain._fallback_validation(["Coupon applied", "You saved Rs 150", "Total Rs 350"])
        assert result["is_valid"] == True
        result2 = brain._fallback_validation(["Invalid coupon code", "Please try again"])
        assert result2["is_valid"] == False
        print("  [PASS] AIBrain (init + fallback validation)")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] AIBrain: {e}")
        failed += 1

    # Test 11: Screenshot utils
    try:
        from src.utils.screenshot import generate_screenshot_path, encode_image_for_gemini
        path = generate_screenshot_path("test_offer", "checkout")
        assert "test_offer" in str(path)
        assert str(path).endswith(".png")
        # encode should return None for non-existent file
        result = encode_image_for_gemini("/nonexistent.png")
        assert result is None
        print("  [PASS] Screenshot utilities")
        passed += 1
    except Exception as e:
        print(f"  [FAIL] Screenshot utils: {e}")
        failed += 1

    # Summary
    print("\n" + "="*50)
    total = passed + failed
    if failed == 0:
        print(f"  ALL {total} TESTS PASSED!")
    else:
        print(f"  {passed}/{total} passed, {failed} failed")
    print("="*50 + "\n")

    return failed == 0


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
