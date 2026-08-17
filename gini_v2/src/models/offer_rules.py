"""
Offer Rules — Structured T&C parsing result.
Extracted by AI from Terms & Conditions text.
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class OfferRules:
    """Structured rules extracted from offer T&C by AI."""

    # Monetary constraints
    min_order_value: Optional[float] = None
    max_discount: Optional[float] = None
    flat_discount: Optional[float] = None
    discount_percentage: Optional[float] = None

    # Item constraints
    applicable_categories: list[str] = field(default_factory=list)
    excluded_items: list[str] = field(default_factory=list)
    required_items: list[str] = field(default_factory=list)
    min_items: Optional[int] = None

    # Payment constraints
    valid_payment_methods: list[str] = field(default_factory=list)

    # Time constraints
    applicable_days: list[str] = field(default_factory=list)
    time_restrictions: Optional[str] = None

    # Usage constraints
    first_order_only: bool = False
    max_uses_per_user: Optional[int] = None

    # Items the AI should try to add to cart for testing
    suggested_test_items: list[str] = field(default_factory=list)

    # Raw AI analysis summary
    ai_summary: str = ""

    def to_dict(self) -> dict:
        return {
            "min_order_value": self.min_order_value,
            "max_discount": self.max_discount,
            "flat_discount": self.flat_discount,
            "discount_percentage": self.discount_percentage,
            "applicable_categories": self.applicable_categories,
            "excluded_items": self.excluded_items,
            "required_items": self.required_items,
            "min_items": self.min_items,
            "valid_payment_methods": self.valid_payment_methods,
            "applicable_days": self.applicable_days,
            "time_restrictions": self.time_restrictions,
            "first_order_only": self.first_order_only,
            "max_uses_per_user": self.max_uses_per_user,
            "suggested_test_items": self.suggested_test_items,
            "ai_summary": self.ai_summary,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "OfferRules":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
