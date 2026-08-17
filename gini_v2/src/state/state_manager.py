"""
State Manager — Persists offer validation states for daily rechecking.

Saves the complete state of a validated offer (cart state, payment page, etc.)
so the AI doesn't have to re-add items every day — it can jump directly to
re-checking the coupon.
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.utils.config import Config

logger = logging.getLogger("gini.state")


class OfferState:
    """Represents a saved offer validation state."""

    def __init__(self, offer_id: str, data: dict = None):
        self.offer_id = offer_id
        self.data = data or {}

    @property
    def package_name(self) -> str:
        return self.data.get("package_name", "")

    @property
    def last_activity(self) -> str:
        return self.data.get("last_activity", "")

    @property
    def last_screenshot(self) -> str:
        return self.data.get("last_screenshot", "")

    @property
    def last_checked(self) -> Optional[datetime]:
        ts = self.data.get("last_checked")
        return datetime.fromisoformat(ts) if ts else None

    @property
    def is_active(self) -> bool:
        return self.data.get("status") == "active"

    @property
    def last_status(self) -> str:
        return self.data.get("last_validation_status", "unknown")


class StateManager:
    """Manages saved offer states for daily rechecking."""

    def __init__(self):
        self.states_dir = Config.STATES_DIR
        self.states_dir.mkdir(parents=True, exist_ok=True)

    def save_state(self, offer_id: str, package_name: str,
                   activity: str, screenshot_path: str,
                   items_in_cart: list[str] = None,
                   coupon_code: str = "",
                   validation_status: str = "valid",
                   offer_data: dict = None):
        """Save offer state for daily rechecking."""
        state = {
            "offer_id": offer_id,
            "package_name": package_name,
            "last_activity": activity,
            "last_screenshot": screenshot_path,
            "items_in_cart": items_in_cart or [],
            "coupon_code": coupon_code,
            "last_validation_status": validation_status,
            "status": "active",
            "created_at": datetime.now().isoformat(),
            "last_checked": datetime.now().isoformat(),
            "check_count": 1,
            "offer_data": offer_data or {},
        }

        path = self.states_dir / f"{offer_id}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)

        logger.info(f"💾 State saved: {offer_id}")
        return path

    def load_state(self, offer_id: str) -> Optional[OfferState]:
        """Load a saved offer state."""
        path = self.states_dir / f"{offer_id}.json"
        if not path.exists():
            return None

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        return OfferState(offer_id, data)

    def update_state(self, offer_id: str, validation_status: str,
                     screenshot_path: str = None):
        """Update state after a recheck."""
        path = self.states_dir / f"{offer_id}.json"
        if not path.exists():
            return

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        data["last_checked"] = datetime.now().isoformat()
        data["last_validation_status"] = validation_status
        data["check_count"] = data.get("check_count", 0) + 1

        if screenshot_path:
            data["last_screenshot"] = screenshot_path

        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def close_state(self, offer_id: str, reason: str = "expired"):
        """Close/deactivate an offer state (no more daily checks)."""
        path = self.states_dir / f"{offer_id}.json"
        if not path.exists():
            return

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        data["status"] = "closed"
        data["closed_at"] = datetime.now().isoformat()
        data["close_reason"] = reason

        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        logger.info(f"State closed: {offer_id} ({reason})")

    def list_active_states(self) -> list[OfferState]:
        """Get all active offer states that need daily checks."""
        active = []
        for path in self.states_dir.glob("*.json"):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("status") == "active":
                    active.append(OfferState(data["offer_id"], data))
            except Exception:
                continue
        return active

    def needs_recheck(self, offer_id: str) -> bool:
        """Check if an offer needs rechecking today."""
        state = self.load_state(offer_id)
        if not state or not state.is_active:
            return False

        if not state.last_checked:
            return True

        # Recheck if last check was > 20 hours ago
        hours_since = (datetime.now() - state.last_checked).total_seconds() / 3600
        return hours_since >= 20
