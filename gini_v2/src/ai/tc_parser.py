"""
T&C Parser — Uses Gemini to parse Terms & Conditions into structured OfferRules.
Uses the new `google.genai` SDK.
"""
import json
import logging
from typing import Optional

from src.models.offer_rules import OfferRules

logger = logging.getLogger("gini.tc_parser")

_client = None


def _get_client():
    """Lazy-initialize Gemini client."""
    global _client
    if _client is None:
        try:
            from google import genai
            from src.utils.config import Config

            if not Config.GEMINI_API_KEY:
                logger.warning("No Gemini API key — T&C parsing will use fallback")
                return None

            _client = genai.Client(api_key=Config.GEMINI_API_KEY)
        except Exception as e:
            logger.error(f"Failed to initialize Gemini: {e}")
            return None
    return _client


TC_PARSE_PROMPT = """You are an expert at analyzing offer Terms & Conditions for Indian apps/websites.

Given the following offer details, extract structured rules as JSON:

**Offer Title:** {title}
**App/Brand:** {app_name}
**Redeem Code:** {redeem_code}
**Details:** {details}
**Terms & Conditions:** {terms_conditions}

Extract and return ONLY a JSON object with these fields (use null for unknown):
{{
    "min_order_value": <number or null>,
    "max_discount": <number or null>,
    "flat_discount": <number or null>,
    "discount_percentage": <number or null>,
    "applicable_categories": [<list of applicable food/product categories>],
    "excluded_items": [<list of excluded items/categories>],
    "required_items": [<items that must be in cart>],
    "min_items": <minimum number of items needed or null>,
    "valid_payment_methods": [<list of valid payment methods>],
    "applicable_days": [<list of valid days like "Monday", "Tuesday" or empty for all>],
    "time_restrictions": "<time range like '12PM-3PM' or null>",
    "first_order_only": <true/false>,
    "max_uses_per_user": <number or null>,
    "suggested_test_items": [<3-5 specific items to add to cart for testing this offer, be specific like 'Margherita Pizza Medium' not just 'pizza'>],
    "ai_summary": "<2-3 sentence summary of what this offer does and key restrictions>"
}}

IMPORTANT: Return ONLY the JSON object, no markdown, no explanation.
"""


def parse_terms_and_conditions(
    title: str,
    app_name: str,
    redeem_code: str,
    details: str = "",
    terms_conditions: str = "",
) -> OfferRules:
    """
    Parse T&C using Gemini AI and return structured OfferRules.
    Falls back to basic parsing if Gemini is unavailable.
    """
    from src.utils.config import Config
    client = _get_client()

    if client is None:
        logger.info("Using fallback T&C parsing (no Gemini)")
        return _fallback_parse(title, app_name, details, terms_conditions)

    prompt = TC_PARSE_PROMPT.format(
        title=title,
        app_name=app_name,
        redeem_code=redeem_code,
        details=details or "Not provided",
        terms_conditions=terms_conditions or "Not provided",
    )

    try:
        response = client.models.generate_content(
            model=Config.GEMINI_MODEL,
            contents=prompt,
        )
        text = response.text.strip()

        # Clean up response — remove markdown code fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
        if text.endswith("```"):
            text = text.rsplit("\n", 1)[0]
        if text.startswith("json"):
            text = text[4:].strip()

        rules_dict = json.loads(text)
        rules = OfferRules.from_dict(rules_dict)
        logger.info(f"T&C parsed successfully: {rules.ai_summary[:80]}")
        return rules

    except json.JSONDecodeError as e:
        logger.warning(f"Failed to parse Gemini response as JSON: {e}")
        return _fallback_parse(title, app_name, details, terms_conditions)
    except Exception as e:
        logger.error(f"Gemini T&C parsing failed: {e}")
        return _fallback_parse(title, app_name, details, terms_conditions)


def _fallback_parse(title: str, app_name: str, details: str, tc: str) -> OfferRules:
    """Basic rule extraction without AI — keyword-based fallback."""
    import re

    rules = OfferRules()
    combined = f"{title} {details} {tc}".lower()

    # Try to extract min order value
    mov_match = re.search(r'(?:min(?:imum)?\.?\s*(?:order)?\s*(?:value|of)?\s*(?:rs\.?|₹)\s*(\d+))', combined)
    if mov_match:
        rules.min_order_value = float(mov_match.group(1))

    # Max discount
    max_match = re.search(r'(?:max(?:imum)?\.?\s*(?:discount)?\s*(?:of|upto|up\s*to)?\s*(?:rs\.?|₹)\s*(\d+))', combined)
    if max_match:
        rules.max_discount = float(max_match.group(1))

    # Percentage off
    pct_match = re.search(r'(\d+)\s*%\s*(?:off|discount)', combined)
    if pct_match:
        rules.discount_percentage = float(pct_match.group(1))

    # Flat discount
    flat_match = re.search(r'(?:flat|get)\s*(?:rs\.?|₹)\s*(\d+)\s*(?:off|discount)?', combined)
    if flat_match:
        rules.flat_discount = float(flat_match.group(1))

    # Suggested items based on app
    app_lower = app_name.lower()
    if "domino" in app_lower:
        rules.suggested_test_items = ["Margherita Pizza Regular", "Peppy Paneer Pizza", "Garlic Breadstick"]
    elif "zomato" in app_lower or "swiggy" in app_lower:
        rules.suggested_test_items = ["Biryani", "Pizza", "Burger"]
    elif "amazon" in app_lower or "flipkart" in app_lower:
        rules.suggested_test_items = ["Phone case", "USB cable", "Earphones"]
    elif "makemytrip" in app_lower or "mmt" in app_lower:
        rules.suggested_test_items = ["Hotel booking", "Flight ticket"]
    else:
        rules.suggested_test_items = ["Popular item 1", "Popular item 2"]

    rules.ai_summary = f"Fallback parsing for {app_name} offer. Review rules manually."
    return rules
