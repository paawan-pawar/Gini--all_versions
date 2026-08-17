"""
Validation Report v2.0 — Comprehensive report with evidence, savings, and persistence.
"""
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from pathlib import Path


@dataclass
class ValidationReport:
    """Complete report of an offer validation run."""

    # ── Identity ───────────────────────────────────────────────
    offer_id: str
    report_type: str = "pending"  # pending, valid, invalid, expired, red_flag

    # ── Timing ─────────────────────────────────────────────────
    started_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None

    # ── Validation Results ─────────────────────────────────────
    status: str = "pending"  # pending, valid, invalid, failed, expired
    discount_found: Optional[str] = None
    max_savings: Optional[str] = None
    original_price: Optional[str] = None
    discounted_price: Optional[str] = None
    error_message: Optional[str] = None

    # ── Evidence ───────────────────────────────────────────────
    screenshots: list[str] = field(default_factory=list)
    items_selected: list[str] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)

    # ── AI Analysis ────────────────────────────────────────────
    ai_summary: str = ""

    # ── Flags ──────────────────────────────────────────────────
    red_flag: bool = False
    red_flag_reason: Optional[str] = None

    def add_step(self, step_name: str, status: str = "success", detail: str = ""):
        """Record a step in the validation flow."""
        self.steps.append({
            "step": step_name,
            "status": status,
            "detail": detail,
            "timestamp": datetime.now().isoformat(),
        })

    def add_screenshot(self, path: str | Path):
        """Record a screenshot as evidence."""
        self.screenshots.append(str(path))

    def mark_valid(self, discount: str = None, savings: str = None,
                   original: str = None, discounted: str = None):
        """Mark the offer as valid with results."""
        self.status = "valid"
        self.report_type = "valid"
        self.completed_at = datetime.now()
        self.discount_found = discount
        self.max_savings = savings
        self.original_price = original
        self.discounted_price = discounted

    def mark_invalid(self, reason: str = ""):
        """Mark the offer as invalid."""
        self.status = "invalid"
        self.report_type = "invalid"
        self.completed_at = datetime.now()
        self.error_message = reason

    def mark_expired(self, reason: str = ""):
        """Mark the offer as expired."""
        self.status = "expired"
        self.report_type = "expired"
        self.completed_at = datetime.now()
        self.error_message = reason

    def mark_failed(self, error: str):
        """Mark validation as failed (technical error)."""
        self.status = "failed"
        self.report_type = "invalid"
        self.completed_at = datetime.now()
        self.error_message = error

    def set_red_flag(self, reason: str):
        """Set a red flag warning."""
        self.red_flag = True
        self.red_flag_reason = reason

    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "offer_id": self.offer_id,
            "report_type": self.report_type,
            "status": self.status,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "discount_found": self.discount_found,
            "max_savings": self.max_savings,
            "original_price": self.original_price,
            "discounted_price": self.discounted_price,
            "error_message": self.error_message,
            "screenshots": self.screenshots,
            "items_selected": self.items_selected,
            "steps": self.steps,
            "ai_summary": self.ai_summary,
            "red_flag": self.red_flag,
            "red_flag_reason": self.red_flag_reason,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ValidationReport":
        """Deserialize from dictionary."""
        for dt_field in ["started_at", "completed_at"]:
            if dt_field in data and isinstance(data[dt_field], str):
                try:
                    data[dt_field] = datetime.fromisoformat(data[dt_field])
                except (ValueError, TypeError):
                    data[dt_field] = None

        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)

    def save(self, directory: Path = None):
        """Save report to JSON file in the correct subfolder."""
        from src.utils.config import Config
        if directory is None:
            # Save to reports/{status}/ subfolder
            if self.report_type in ("valid",):
                directory = Config.REPORTS_DIR / "valid"
            elif self.report_type in ("expired",):
                directory = Config.REPORTS_DIR / "expired"
            else:
                directory = Config.REPORTS_DIR / "invalid"

        directory.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{self.offer_id}_{timestamp}.json"
        path = directory / filename

        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)

        return path

    @classmethod
    def load(cls, path: Path) -> "ValidationReport":
        """Load report from JSON file."""
        with open(path, "r", encoding="utf-8") as f:
            return cls.from_dict(json.load(f))

    def print_summary(self):
        """Print a formatted report summary."""
        icons = {
            "valid": "✅", "invalid": "❌", "expired": "⏰",
            "failed": "💥", "pending": "⏳", "red_flag": "🚩"
        }
        icon = icons.get(self.status, "❓")

        print("\n╔══════════════════════════════════════════════════╗")
        print(f"║  {icon} VALIDATION REPORT — {self.status.upper():<24}║")
        print("╠══════════════════════════════════════════════════╣")
        print(f"║  Offer ID: {self.offer_id:<37}║")

        if self.discount_found:
            print(f"║  Discount: {self.discount_found:<37}║")
        if self.max_savings:
            print(f"║  Max Savings: {self.max_savings:<34}║")
        if self.original_price:
            print(f"║  Original: {self.original_price:<37}║")
        if self.discounted_price:
            print(f"║  After Coupon: {self.discounted_price:<33}║")
        if self.error_message:
            print(f"║  Error: {self.error_message[:40]:<40}║")

        if self.red_flag:
            print("║                                                  ║")
            print(f"║  🚩 RED FLAG: {self.red_flag_reason[:34]:<34}║")

        print(f"║                                                  ║")
        print(f"║  Steps completed: {len(self.steps):<30}║")
        print(f"║  Screenshots: {len(self.screenshots):<34}║")

        if self.ai_summary:
            print("║                                                  ║")
            # Wrap AI summary
            for line in self.ai_summary[:200].split("\n"):
                print(f"║  {line[:48]:<48}║")

        print("╚══════════════════════════════════════════════════╝")