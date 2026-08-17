"""
AI Brain v2.0 — Gemini Vision + LLM for intelligent UI understanding and decision making.

Uses the new `google.genai` SDK (not the deprecated google.generativeai).

This is the 'brain' of the agentic AI. It:
1. Analyzes screenshots to understand what's on screen
2. Decides what action to take next (tap, scroll, type, etc.)
3. Extracts validation results from checkout/payment screens
4. Generates natural language report summaries
"""
import json
import logging
import time
import base64
from typing import Optional
from pathlib import Path

from src.utils.config import Config
from src.utils.screenshot import encode_image_for_gemini, resize_for_gemini

logger = logging.getLogger("gini.brain")

_client = None


def _init_gemini():
    """Lazy-initialize Gemini client using new google.genai SDK."""
    global _client
    if _client is not None:
        return True

    try:
        from google import genai

        if not Config.GEMINI_API_KEY:
            logger.warning("No Gemini API key set")
            return False

        _client = genai.Client(api_key=Config.GEMINI_API_KEY)
        logger.info(f"Gemini initialized: {Config.GEMINI_MODEL}")
        return True

    except ImportError:
        logger.error("google-genai not installed. Run: pip install google-genai")
        return False
    except Exception as e:
        logger.error(f"Gemini init failed: {e}")
        return False


class AIBrain:
    """
    AI Brain — Uses Gemini Vision to understand app screens and make decisions.
    """

    def __init__(self):
        self.gemini_available = _init_gemini()
        self.context_history: list[str] = []  # Track recent actions for context

    def _call_gemini(self, prompt: str, image_path: str | Path = None,
                     max_retries: int = 2) -> Optional[str]:
        """Call Gemini with text and optional image. Returns response text."""
        if not self.gemini_available or _client is None:
            return None

        for attempt in range(max_retries + 1):
            try:
                contents = []

                if image_path:
                    # Read and encode image
                    path = Path(image_path)
                    resized = resize_for_gemini(path)
                    img_data = encode_image_for_gemini(resized)
                    if img_data:
                        from google.genai import types
                        image_part = types.Part.from_bytes(
                            data=base64.b64decode(img_data["data"]),
                            mime_type=img_data["mime_type"],
                        )
                        contents.append(image_part)

                contents.append(prompt)

                response = _client.models.generate_content(
                    model=Config.GEMINI_MODEL,
                    contents=contents,
                )

                return response.text.strip()

            except Exception as e:
                logger.warning(f"Gemini call failed (attempt {attempt + 1}): {e}")
                if attempt < max_retries:
                    time.sleep(2 ** attempt)  # Exponential backoff

        return None

    def _parse_json_response(self, text: str) -> Optional[dict]:
        """Parse JSON from Gemini response, handling markdown fences."""
        if not text:
            return None

        # Clean markdown code fences
        cleaned = text
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("\n", 1)[0] if "\n" in cleaned else cleaned[:-3]
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            # Try to find JSON object in the text
            import re
            match = re.search(r'\{.*\}', cleaned, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass
            logger.warning("Failed to parse JSON from Gemini response")
            return None

    # ═══════════════════════════════════════════════════════════════
    #  SCREEN ANALYSIS
    # ═══════════════════════════════════════════════════════════════

    def analyze_screen(self, screenshot_path: str | Path,
                       ui_text: list[str] = None,
                       goal: str = "") -> dict:
        """
        Analyze a screenshot to understand the current screen.

        Returns dict with:
        - screen_type: 'menu', 'cart', 'checkout', 'payment', 'login', etc.
        - description: what's on screen
        - actions_available: list of possible actions
        """
        context = f"\nRecent actions: {', '.join(self.context_history[-5:])}" if self.context_history else ""

        prompt = f"""Analyze this Android app screenshot. 

{f"Current goal: {goal}" if goal else ""}
{f"Text visible on screen: {', '.join(ui_text[:20])}" if ui_text else ""}
{context}

Return a JSON object:
{{
    "screen_type": "<one of: home, menu, category, product, search, cart, checkout, payment, coupon_input, coupon_result, login, signup, permission, popup, error, loading, unknown>",
    "app_name": "<detected app name if visible>",
    "description": "<brief 1-2 sentence description of what's on screen>",
    "actions_available": ["<list of actions user can take>"],
    "prices_visible": ["<list of any prices visible>"],
    "discount_info": "<any discount or coupon info visible, or null>",
    "error_messages": ["<any error or warning messages visible>"],
    "has_coupon_field": <true if there's a coupon/promo code input field visible>,
    "coupon_applied": <true if a coupon appears applied, false if not, null if unclear>,
    "login_required": <true if login screen or login prompt is visible>,
    "next_step_suggestion": "<what should be done next to achieve the goal>"
}}

Return ONLY JSON, no explanation."""

        result = self._call_gemini(prompt, image_path=screenshot_path)
        parsed = self._parse_json_response(result)

        if parsed:
            return parsed

        return self._fallback_screen_analysis(ui_text or [])

    def _fallback_screen_analysis(self, ui_text: list[str]) -> dict:
        """Basic screen analysis without Gemini."""
        combined = " ".join(ui_text).lower()

        screen_type = "unknown"
        if any(w in combined for w in ["cart", "bag", "basket"]):
            screen_type = "cart"
        elif any(w in combined for w in ["checkout", "payment", "pay now"]):
            screen_type = "checkout"
        elif any(w in combined for w in ["menu", "browse", "categories"]):
            screen_type = "menu"
        elif any(w in combined for w in ["sign in", "log in", "login", "register"]):
            screen_type = "login"
        elif any(w in combined for w in ["coupon", "promo", "redeem"]):
            screen_type = "coupon_input"
        elif any(w in combined for w in ["search"]):
            screen_type = "search"

        return {
            "screen_type": screen_type,
            "description": f"Screen with text: {', '.join(ui_text[:10])}",
            "actions_available": [],
            "prices_visible": [],
            "discount_info": None,
            "error_messages": [],
            "has_coupon_field": "coupon" in combined or "promo" in combined,
            "coupon_applied": None,
            "login_required": screen_type == "login",
            "next_step_suggestion": "",
        }

    # ═══════════════════════════════════════════════════════════════
    #  ACTION DECISION
    # ═══════════════════════════════════════════════════════════════

    def decide_next_action(self, screenshot_path: str | Path,
                           ui_elements_summary: str,
                           goal: str,
                           offer_rules: dict = None) -> dict:
        """
        Given the current screen state and goal, decide what to do next.

        Returns dict with:
        - action: 'tap', 'type', 'scroll_down', 'scroll_up', 'back', 'wait', 'done', 'fail'
        - target_text: text to find and tap
        - input_text: text to type
        - reasoning: why this action was chosen
        """
        rules_info = json.dumps(offer_rules, indent=2) if offer_rules else "Not parsed yet"

        prompt = f"""You are an AI agent controlling an Android phone. Decide the NEXT action.

**Goal:** {goal}

**Offer Rules:**
{rules_info}

**Current screen elements:**
{ui_elements_summary}

**Recent actions:** {', '.join(self.context_history[-5:])}

Choose ONE action and return JSON:
{{
    "action": "<one of: tap, type, scroll_down, scroll_up, back, wait, done, fail>",
    "target_text": "<exact text of the UI element to tap, for 'tap' action>",
    "target_resource_id": "<resource-id to tap if text is ambiguous, for 'tap' action>",
    "input_text": "<text to type, for 'type' action>",
    "reasoning": "<brief explanation of why this action>"
}}

RULES:
- For 'tap': provide the EXACT text visible on the button/element to tap
- For 'type': provide the text to enter
- Return 'done' if the goal appears achieved
- Return 'fail' if the goal seems impossible from current state
- Be precise with target_text

Return ONLY JSON."""

        result = self._call_gemini(prompt, image_path=screenshot_path)
        parsed = self._parse_json_response(result)

        if parsed:
            action = parsed.get("action", "wait")
            self.context_history.append(f"{action}: {parsed.get('target_text', parsed.get('input_text', ''))}")
            return parsed

        return {"action": "wait", "reasoning": "AI unavailable, defaulting to wait"}

    # ═══════════════════════════════════════════════════════════════
    #  VALIDATION RESULT EXTRACTION
    # ═══════════════════════════════════════════════════════════════

    def extract_validation_result(self, screenshot_path: str | Path,
                                   ui_text: list[str] = None,
                                   coupon_code: str = "") -> dict:
        """
        Analyze checkout/coupon screen to determine if offer is valid.
        """
        prompt = f"""Analyze this Android app screenshot after applying coupon code "{coupon_code}".

{f"Text on screen: {', '.join(ui_text[:30])}" if ui_text else ""}

Determine if the coupon was SUCCESSFULLY APPLIED or if it FAILED/INVALID.

Return JSON:
{{
    "is_valid": <true if coupon is applied and working, false if invalid/expired/failed>,
    "discount_amount": "<discount amount like 'Rs 150' or '20% off' or null>",
    "original_price": "<original total price before discount or null>",
    "discounted_price": "<price after discount or null>",
    "savings": "<total savings amount or null>",
    "error_message": "<any error message shown or null>",
    "explanation": "<brief explanation of what happened>"
}}

Look for success: "applied", "saved", "discount", "you save"
Look for failure: "invalid", "expired", "not applicable", "doesn't apply"

Return ONLY JSON."""

        result = self._call_gemini(prompt, image_path=screenshot_path)
        parsed = self._parse_json_response(result)

        if parsed:
            return parsed

        return self._fallback_validation(ui_text or [])

    def _fallback_validation(self, ui_text: list[str]) -> dict:
        """Fallback validation without Gemini."""
        import re
        combined = " ".join(ui_text).lower()

        is_valid = False
        discount = None
        error_msg = None

        success_kw = ["applied", "saved", "you save", "coupon applied", "discount"]
        fail_kw = ["invalid", "expired", "not valid", "not applicable", "enter valid", "doesn't apply"]

        for kw in success_kw:
            if kw in combined:
                is_valid = True
                break

        for kw in fail_kw:
            if kw in combined:
                is_valid = False
                error_msg = f"Found '{kw}' on screen"
                break

        for text in ui_text:
            match = re.search(r'[₹$]\s*[\d,]+', text)
            if match and "save" in text.lower():
                discount = match.group()
                break

        return {
            "is_valid": is_valid,
            "discount_amount": discount,
            "original_price": None,
            "discounted_price": None,
            "savings": discount,
            "error_message": error_msg,
            "explanation": "Analyzed via keyword matching (AI unavailable)",
        }

    # ═══════════════════════════════════════════════════════════════
    #  REPORT GENERATION
    # ═══════════════════════════════════════════════════════════════

    def generate_report_summary(self, offer_dict: dict, validation_result: dict,
                                 steps: list[dict]) -> str:
        """Generate a natural language report summary."""
        prompt = f"""Generate a brief, professional validation report summary.

Offer: {json.dumps(offer_dict, indent=2, default=str)}
Validation Result: {json.dumps(validation_result, indent=2)}
Steps Taken: {json.dumps(steps[-10:], indent=2)}

Write 3-5 sentences summarizing:
1. What offer was tested
2. What items were selected
3. Whether the coupon worked
4. How much savings were found
5. Any issues or warnings

Keep it concise and factual."""

        result = self._call_gemini(prompt)
        return result or f"Offer '{offer_dict.get('title', 'Unknown')}' validation completed with status: {validation_result.get('is_valid', 'unknown')}"

    # ═══════════════════════════════════════════════════════════════
    #  LOGIN HANDLING
    # ═══════════════════════════════════════════════════════════════

    def suggest_login_skip_strategy(self, screenshot_path: str | Path,
                                     app_name: str) -> dict:
        """
        Analyze login screen and suggest how to skip or handle it.
        """
        prompt = f"""This is a login/signup screen from the {app_name} app.

Can the user skip login and still browse/add items to cart?

Return JSON:
{{
    "can_skip": <true/false>,
    "skip_button_text": "<exact text of skip/guest/later button if visible, or null>",
    "strategy": "<one of: skip, guest, back, none>",
    "explanation": "<brief explanation>"
}}

Look for: "Skip", "Later", "Guest", "Browse as guest", "Continue without login", "Maybe later"

Return ONLY JSON."""

        result = self._call_gemini(prompt, image_path=screenshot_path)
        parsed = self._parse_json_response(result)

        return parsed or {
            "can_skip": False,
            "skip_button_text": None,
            "strategy": "none",
            "explanation": "Could not analyze login screen",
        }
