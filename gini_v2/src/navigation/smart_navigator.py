"""
Smart Navigator v2.0 — AI-driven universal app navigator.

Replaces all app-specific hardcoded navigators with a single intelligent system
that works with ANY app by:
1. Taking screenshots → Analyzing with Gemini Vision
2. Reading UI hierarchy → Finding elements by text/id
3. Making decisions → What to tap, type, scroll next
4. Iterating → Until the goal is achieved or max steps reached

This is the primary automation engine for the validation flow.
"""
import time
import logging
from typing import Optional
from pathlib import Path

from src.core.adb_controller import ADBController
from src.ai.ai_brain import AIBrain
from src.models.offer import Offer
from src.models.offer_rules import OfferRules
from src.models.report import ValidationReport
from src.utils.ui_automator import (
    parse_ui_xml, find_by_text, find_input_fields,
    extract_all_text, extract_prices, get_screen_summary,
)
from src.utils.screenshot import generate_screenshot_path

logger = logging.getLogger("gini.navigator")

MAX_STEPS = 40  # Safety limit to prevent infinite loops


class SmartNavigator:
    """
    AI-powered universal app navigator.
    Works with any app — no hardcoded coordinates or app-specific logic.
    """

    def __init__(self, adb: ADBController, brain: AIBrain, report: ValidationReport):
        self.adb = adb
        self.brain = brain
        self.report = report
        self.step_count = 0

    @property
    def ai_available(self) -> bool:
        return bool(getattr(self.brain, "gemini_available", False))

    def _screen_contains_any(self, keywords: list[str]) -> bool:
        combined = " ".join(self.adb.get_screen_text()).lower()
        return any(k.lower() in combined for k in keywords)

    def _tap_first_matching(self, keywords: list[str]) -> bool:
        elements = self.adb.get_ui_elements()
        for kw in keywords:
            matches = find_by_text(elements, kw, exact=False)
            # Prefer clickable
            clickable = [m for m in matches if m.clickable and m.enabled]
            target = clickable[0] if clickable else (matches[0] if matches else None)
            if target:
                self.adb.tap(target.center_x, target.center_y, delay=1.0)
                return True
        return False

    # ═══════════════════════════════════════════════════════════════
    #  CORE NAVIGATION LOOP
    # ═══════════════════════════════════════════════════════════════

    def _execute_step(self, goal: str, offer_rules: dict = None) -> dict:
        """
        Execute a single navigation step:
        1. Capture current state (screenshot + UI elements)
        2. Ask AI what to do next
        3. Execute the decided action
        4. Return the action taken

        Returns the action dict from AI.
        """
        self.step_count += 1
        if self.step_count > MAX_STEPS:
            return {"action": "fail", "reasoning": "Max steps exceeded"}

        logger.info(f"── Step {self.step_count} ──")

        # 1. Capture current state
        screenshot = self.adb.take_screenshot(
            generate_screenshot_path(self.report.offer_id, f"step_{self.step_count}")
        )
        self.report.add_screenshot(str(screenshot))

        elements = self.adb.get_ui_elements()
        screen_summary = get_screen_summary(elements)
        ui_text = extract_all_text(elements)

        logger.debug(f"Screen: {screen_summary[:200]}")

        # 2. Ask AI for next action
        action = self.brain.decide_next_action(
            screenshot_path=screenshot,
            ui_elements_summary=screen_summary,
            goal=goal,
            offer_rules=offer_rules,
        )

        action_type = action.get("action", "wait")
        target_text = action.get("target_text", "")
        input_text = action.get("input_text", "")
        reasoning = action.get("reasoning", "")

        logger.info(f"AI Decision: {action_type} → '{target_text or input_text}' ({reasoning})")

        # 3. Execute the action
        if action_type == "tap":
            success = self._do_tap(target_text, action.get("target_resource_id", ""))
            if not success:
                logger.warning(f"Tap failed for '{target_text}', trying scroll + tap")
                success = self.adb.scroll_and_tap(target_text)

        elif action_type == "type":
            self._do_type(input_text)

        elif action_type == "scroll_down":
            self.adb.scroll_down(0.4)

        elif action_type == "scroll_up":
            self.adb.scroll_up(0.4)

        elif action_type == "back":
            self.adb.press_back()

        elif action_type == "wait":
            time.sleep(2)

        elif action_type in ("done", "fail"):
            pass  # Handled by caller

        # Record step
        self.report.add_step(
            step_name=f"step_{self.step_count}_{action_type}",
            status="executed",
            detail=f"{action_type}: {target_text or input_text} | {reasoning}"
        )

        time.sleep(1)  # Brief pause between actions
        return action

    def _do_tap(self, target_text: str, resource_id: str = "") -> bool:
        """Execute a tap action — try text first, then resource-id."""
        if target_text:
            if self.adb.find_and_tap(text=target_text, delay=1.0):
                return True
            # Try case-insensitive partial match
            if self.adb.find_and_tap(text=target_text.lower(), delay=1.0):
                return True

        if resource_id:
            if self.adb.find_and_tap(resource_id=resource_id, delay=1.0):
                return True

        return False

    def _do_type(self, text: str):
        """Execute a type action — find input field and type."""
        elements = self.adb.get_ui_elements()
        input_fields = find_input_fields(elements)

        if input_fields:
            # Tap the first (or focused) input field
            focused = [f for f in input_fields if f.focused]
            target = focused[0] if focused else input_fields[0]
            self.adb.clear_and_type(text, target)
        else:
            # Just type — assumes something is focused
            self.adb.type_text(text)

        time.sleep(0.5)

    # ═══════════════════════════════════════════════════════════════
    #  HIGH-LEVEL FLOWS
    # ═══════════════════════════════════════════════════════════════

    def handle_initial_screens(self, package_name: str, max_popups: int = 5):
        """
        Handle initial app screens — permissions, onboarding, login prompts.
        Try to get past them to the main content.
        """
        logger.info("Handling initial screens...")
        self.report.add_step("handle_initial_screens", "started")

        for i in range(max_popups):
            time.sleep(2)

            # Try dismissing popups/permissions
            if self.adb.handle_popup(accept=True):
                logger.info(f"Dismissed popup #{i+1}")
                continue

            # Check if we hit a login screen
            screenshot = self.adb.take_screenshot(
                generate_screenshot_path(self.report.offer_id, f"init_{i}")
            )
            ui_text = self.adb.get_screen_text()
            combined = " ".join(ui_text).lower()

            if any(kw in combined for kw in ["sign in", "log in", "login", "register", "sign up"]):
                logger.info("Login screen detected, trying to skip...")
                login_info = self.brain.suggest_login_skip_strategy(screenshot, package_name)

                if login_info.get("can_skip") and login_info.get("skip_button_text"):
                    self.adb.find_and_tap(text=login_info["skip_button_text"], delay=2.0)
                    logger.info(f"Skipped login via: {login_info['skip_button_text']}")
                elif login_info.get("strategy") == "back":
                    self.adb.press_back()
                else:
                    # Try common skip patterns
                    for skip_text in ["Skip", "Later", "Maybe Later", "Not now", "Guest", "Browse"]:
                        if self.adb.find_and_tap(text=skip_text, delay=1.5):
                            logger.info(f"Skipped login with: '{skip_text}'")
                            break
                continue

            # Check if we're on a main/home screen
            if any(kw in combined for kw in ["menu", "home", "browse", "search", "explore",
                                              "order", "categories", "popular"]):
                logger.info("Reached main screen")
                break

        self.report.add_step("handle_initial_screens", "completed")

    def navigate_and_add_items(self, offer: Offer, rules: OfferRules) -> bool:
        """
        Navigate through the app menu and add items to cart based on offer rules.
        Uses AI to decide what items to select.
        """
        logger.info("Starting item selection flow...")
        self.report.add_step("item_selection", "started")

        # Heuristic fallback when AI is unavailable
        if not self.ai_available:
            added = self._fallback_add_items(rules)
            self.report.add_step("item_selection", "completed" if added else "partial")
            return True

        goal = self._build_item_selection_goal(offer, rules)

        for step in range(20):
            action = self._execute_step(goal=goal, offer_rules=rules.to_dict())

            if action.get("action") == "done":
                logger.info("Item selection complete!")
                self.report.add_step("item_selection", "completed")
                return True

            if action.get("action") == "fail":
                logger.warning(f"Item selection failed: {action.get('reasoning')}")
                self.report.add_step("item_selection", "failed", action.get("reasoning", ""))
                return False

        logger.warning("Item selection did not complete within step limit")
        return True  # Continue anyway — maybe items are already in cart

    def _fallback_add_items(self, rules: OfferRules, taps: int = 2) -> bool:
        """Non-AI fallback: try to tap common 'Add' buttons a few times."""
        keywords = [
            "add to cart", "add", "add item", "add +", "+",
        ]
        added_any = False

        for _ in range(6):
            elements = self.adb.get_ui_elements()
            add_candidates: list = []
            for kw in keywords:
                add_candidates.extend(find_by_text(elements, kw))
            add_candidates = [c for c in add_candidates if c.clickable and c.enabled]

            if add_candidates:
                for candidate in add_candidates[:taps]:
                    self.adb.tap(candidate.center_x, candidate.center_y, delay=0.8)
                    added_any = True
                    # Best-effort item capture
                    if candidate.text and candidate.text not in self.report.items_selected:
                        self.report.items_selected.append(candidate.text)
                return True

            # If no obvious add button, try opening the first clickable product-like element
            clickable = [e for e in elements if e.clickable and e.enabled and e.display_text]
            clickable = [e for e in clickable if e.display_text.lower() not in ("cart", "bag", "checkout")]
            if clickable:
                self.adb.tap(clickable[0].center_x, clickable[0].center_y, delay=1.0)
                time.sleep(1)
                continue

            self.adb.scroll_down(0.4)
            time.sleep(1)

        return added_any

    def _build_item_selection_goal(self, offer: Offer, rules: OfferRules) -> str:
        """Build a goal string for the AI navigator."""
        parts = [f"I'm testing a coupon '{offer.redeem_code}' for {offer.app_name}."]

        if rules.suggested_test_items:
            parts.append(f"Try to add these items to cart: {', '.join(rules.suggested_test_items)}.")
        else:
            parts.append("Add some popular items to the cart.")

        if rules.min_order_value:
            parts.append(f"Make sure the cart total is at least ₹{rules.min_order_value}.")

        if rules.applicable_categories:
            parts.append(f"Items should be from: {', '.join(rules.applicable_categories)}.")

        if rules.excluded_items:
            parts.append(f"Avoid: {', '.join(rules.excluded_items)}.")

        if rules.min_items:
            parts.append(f"Add at least {rules.min_items} items.")

        parts.append("Navigate to the menu, select items, add them to cart. Once items are in cart, you're done.")
        return " ".join(parts)

    def navigate_to_cart(self) -> bool:
        """Navigate to the cart/bag screen."""
        logger.info("Navigating to cart...")
        self.report.add_step("navigate_to_cart", "started")

        if not self.ai_available:
            # Heuristic: tap common cart/bag buttons
            for _ in range(8):
                if self._screen_contains_any(["cart", "bag", "basket", "your cart"]):
                    self.report.add_step("navigate_to_cart", "completed")
                    return True
                if self._tap_first_matching(["cart", "bag", "basket", "view cart", "checkout", "go to cart"]):
                    time.sleep(1)
                    continue
                self.adb.press_back()
                time.sleep(0.5)
            self.report.add_step("navigate_to_cart", "completed")
            return True

        goal = "Navigate to the shopping cart/bag. Look for a cart icon, 'Cart', 'Bag', 'Basket', or 'View Cart' button. Tap it to go to the cart view."

        for step in range(10):
            action = self._execute_step(goal=goal)

            if action.get("action") == "done":
                self.report.add_step("navigate_to_cart", "completed")
                return True

            if action.get("action") == "fail":
                self.report.add_step("navigate_to_cart", "failed")
                return False

        return True  # Assume we're close enough

    def apply_coupon(self, coupon_code: str) -> bool:
        """
        Find coupon input field and apply the coupon code.
        """
        logger.info(f"Applying coupon: {coupon_code}")
        self.report.add_step("apply_coupon", "started")

        if not self.ai_available:
            ok = self._fallback_apply_coupon(coupon_code)
            self.report.add_step("apply_coupon", "completed" if ok else "partial")
            return True

        goal = (
            f"Apply the coupon/promo code '{coupon_code}'. "
            f"Look for 'Apply Coupon', 'Promo Code', 'Enter Coupon', 'Have a coupon?', or similar. "
            f"Tap it, type '{coupon_code}', and tap 'Apply' or 'Submit'. "
            f"If there's a direct coupon input field visible, use it directly."
        )

        for step in range(15):
            action = self._execute_step(goal=goal)

            if action.get("action") == "done":
                logger.info("Coupon applied!")
                self.report.add_step("apply_coupon", "completed")
                return True

            if action.get("action") == "fail":
                reason = action.get("reasoning", "unknown")
                logger.warning(f"Coupon application failed: {reason}")
                self.report.add_step("apply_coupon", "failed", reason)
                return False

        return True  # Continue to check result anyway

    def _fallback_apply_coupon(self, coupon_code: str) -> bool:
        """Non-AI fallback to apply coupon using common UI patterns."""
        # 1) Open coupon section if needed
        self._tap_first_matching([
            "apply coupon", "coupon", "promo", "redeem", "discount", "offers",
        ])
        time.sleep(1)

        # 2) Find input field and type
        elements = self.adb.get_ui_elements()
        inputs = find_input_fields(elements)
        if inputs:
            target = inputs[0]
            self.adb.clear_and_type(coupon_code, target)
        else:
            # Try tapping a field-like element first
            self._tap_first_matching(["enter code", "promo code", "coupon code", "code"])
            time.sleep(0.5)
            self.adb.type_text(coupon_code)

        time.sleep(0.5)
        # 3) Submit/apply
        if self._tap_first_matching(["apply", "submit", "done", "ok", "confirm"]):
            time.sleep(1.5)
            return True
        # Some apps auto-apply
        return True

    def fast_recheck_flow(self, offer: Offer, rules: OfferRules) -> dict:
        """Fast path for daily rechecks: skip item selection when possible."""
        try:
            self.handle_initial_screens(offer.package_name or offer.app_name)

            # If cart is empty, try adding items once
            if self._screen_contains_any(["empty cart", "cart is empty", "no items"]):
                self.navigate_and_add_items(offer, rules)

            self.navigate_to_cart()
            self.apply_coupon(offer.redeem_code)
            result = self.check_coupon_result(offer.redeem_code)

            final_screenshot = self.adb.take_screenshot(
                generate_screenshot_path(offer.id, "recheck_final_state")
            )
            self.report.add_screenshot(str(final_screenshot))
            return result

        except Exception as e:
            logger.error(f"Fast recheck flow error: {e}", exc_info=True)
            return {
                "is_valid": False,
                "error_message": str(e),
                "explanation": f"Recheck failed with error: {e}",
            }

    def check_coupon_result(self, coupon_code: str) -> dict:
        """
        Check if the coupon was applied successfully.
        Takes screenshot and uses AI to analyze the result.
        """
        logger.info("Checking coupon result...")
        time.sleep(2)  # Wait for any animations/updates

        screenshot = self.adb.take_screenshot(
            generate_screenshot_path(self.report.offer_id, "coupon_result")
        )
        self.report.add_screenshot(str(screenshot))

        ui_text = self.adb.get_screen_text()

        result = self.brain.extract_validation_result(
            screenshot_path=screenshot,
            ui_text=ui_text,
            coupon_code=coupon_code,
        )

        logger.info(f"Validation result: valid={result.get('is_valid')}, "
                     f"discount={result.get('discount_amount')}")

        return result

    # ═══════════════════════════════════════════════════════════════
    #  FULL VALIDATION FLOW
    # ═══════════════════════════════════════════════════════════════

    def full_validation_flow(self, offer: Offer, rules: OfferRules) -> dict:
        """
        Execute the complete validation pipeline:
        1. Handle initial screens (popups, login, permissions)
        2. Navigate menu and add items to cart
        3. Go to cart
        4. Apply coupon code
        5. Check result
        6. Capture final state

        Returns validation result dict.
        """
        logger.info(f"\n{'='*60}")
        logger.info(f"🤖 STARTING VALIDATION: {offer.title}")
        logger.info(f"   Code: {offer.redeem_code} | App: {offer.app_name}")
        logger.info(f"{'='*60}")

        try:
            # Step 1: Handle initial screens
            self.handle_initial_screens(offer.package_name or offer.app_name)

            # Step 2: Add items to cart
            self.navigate_and_add_items(offer, rules)

            # Step 3: Go to cart
            self.navigate_to_cart()

            # Step 4: Apply coupon
            self.apply_coupon(offer.redeem_code)

            # Step 5: Check result
            result = self.check_coupon_result(offer.redeem_code)

            # Step 6: Take final screenshot
            final_screenshot = self.adb.take_screenshot(
                generate_screenshot_path(offer.id, "final_state")
            )
            self.report.add_screenshot(str(final_screenshot))

            return result

        except Exception as e:
            logger.error(f"Validation flow error: {e}", exc_info=True)
            return {
                "is_valid": False,
                "error_message": str(e),
                "explanation": f"Validation failed with error: {e}",
            }
