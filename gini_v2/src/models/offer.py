"""
Offer Model v2.0 — Enhanced with app name, parsed rules, status tracking, and serialization.
"""
import re
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from pathlib import Path

from src.models.offer_rules import OfferRules


@dataclass
class Offer:
    """Represents an offer/coupon to be validated."""

    # ── Required fields ────────────────────────────────────────
    title: str
    redeem_code: str
    app_name: str
    terms_conditions: str
    expiry_date: datetime

    # ── Optional fields ────────────────────────────────────────
    id: str = ""
    website_url: Optional[str] = None
    playstore_url: Optional[str] = None
    details: Optional[str] = None

    # ── Auto-derived fields ────────────────────────────────────
    package_name: Optional[str] = None
    brand_key: str = ""
    status: str = "active"  # active, expired, closed

    # ── AI-populated fields ────────────────────────────────────
    parsed_rules: Optional[OfferRules] = None

    # ── Metadata ────────────────────────────────────────────────
    created_at: datetime = field(default_factory=datetime.now)
    last_checked: Optional[datetime] = None

    def __post_init__(self):
        # Auto-generate ID if not provided
        if not self.id:
            self.id = f"{self.brand_key or self.app_name}_{uuid.uuid4().hex[:8]}"

        # Derive brand_key from app_name
        if not self.brand_key:
            self.brand_key = self.app_name.lower().replace(" ", "_").replace("'", "")

        # Extract package name from Play Store URL
        if self.playstore_url and not self.package_name:
            match = re.search(r'id=([\w\.]+)', self.playstore_url)
            if match:
                self.package_name = match.group(1)

        # Check if already expired
        if self.expiry_date and datetime.now() > self.expiry_date:
            self.status = "expired"

    @property
    def is_expired(self) -> bool:
        return datetime.now() > self.expiry_date if self.expiry_date else False

    @property
    def days_until_expiry(self) -> int:
        if not self.expiry_date:
            return 999
        delta = self.expiry_date - datetime.now()
        return max(0, delta.days)

    @property
    def needs_app(self) -> bool:
        """Whether this offer requires an app (vs website)."""
        return bool(self.playstore_url or self.package_name)

    @property
    def needs_web(self) -> bool:
        """Whether this offer should be validated via website."""
        return bool(self.website_url) and not self.needs_app

    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "id": self.id,
            "title": self.title,
            "redeem_code": self.redeem_code,
            "app_name": self.app_name,
            "brand_key": self.brand_key,
            "website_url": self.website_url,
            "playstore_url": self.playstore_url,
            "package_name": self.package_name,
            "details": self.details,
            "terms_conditions": self.terms_conditions,
            "expiry_date": self.expiry_date.isoformat() if self.expiry_date else None,
            "status": self.status,
            "parsed_rules": self.parsed_rules.to_dict() if self.parsed_rules else None,
            "created_at": self.created_at.isoformat(),
            "last_checked": self.last_checked.isoformat() if self.last_checked else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Offer":
        """Deserialize from dictionary."""
        rules_data = data.pop("parsed_rules", None)
        
        # Handle datetime fields
        for dt_field in ["expiry_date", "created_at", "last_checked"]:
            if dt_field in data and isinstance(data[dt_field], str):
                try:
                    data[dt_field] = datetime.fromisoformat(data[dt_field])
                except (ValueError, TypeError):
                    if dt_field == "last_checked":
                        data[dt_field] = None

        # Filter to only valid fields
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}

        offer = cls(**filtered)
        if rules_data:
            offer.parsed_rules = OfferRules.from_dict(rules_data)
        return offer

    def save(self, directory: Path = None):
        """Save offer to JSON file."""
        from src.utils.config import Config
        if directory is None:
            directory = Config.OFFERS_DIR
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{self.id}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
        return path

    @classmethod
    def load(cls, path: Path) -> "Offer":
        """Load offer from JSON file."""
        with open(path, "r", encoding="utf-8") as f:
            return cls.from_dict(json.load(f))