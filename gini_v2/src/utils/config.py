"""
Gini v2.0 — Configuration Manager
Loads settings from .env and provides typed access to all config values.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Project root (gini/)
PROJECT_ROOT = Path(__file__).parent.parent.parent

# Load .env from project root
load_dotenv(PROJECT_ROOT / ".env")


class Config:
    """Centralized configuration with defaults."""

    # Expose project root for other modules
    PROJECT_ROOT: Path = PROJECT_ROOT

    # ── Gemini AI ──────────────────────────────────────────────
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    # ── ADB / Device ──────────────────────────────────────────
    ADB_PATH: str = os.getenv("ADB_PATH", "auto")
    EMULATOR_DEVICE_ID: str = os.getenv("EMULATOR_DEVICE_ID", "auto")

    # ── Paths ──────────────────────────────────────────────────
    SCREENSHOT_DIR: Path = PROJECT_ROOT / os.getenv("SCREENSHOT_DIR", "data/screenshots")
    REPORTS_DIR: Path = PROJECT_ROOT / os.getenv("REPORTS_DIR", "data/reports")
    STATES_DIR: Path = PROJECT_ROOT / os.getenv("STATES_DIR", "data/cart_states")
    OFFERS_DIR: Path = PROJECT_ROOT / "data" / "offers"

    # ── Timeouts (seconds) ─────────────────────────────────────
    APP_INSTALL_TIMEOUT: int = int(os.getenv("APP_INSTALL_TIMEOUT", "180"))
    ELEMENT_WAIT_TIMEOUT: int = int(os.getenv("ELEMENT_WAIT_TIMEOUT", "15"))
    SCREEN_LOAD_TIMEOUT: int = int(os.getenv("SCREEN_LOAD_TIMEOUT", "10"))

    # ── ADB Common Paths ───────────────────────────────────────
    ADB_SEARCH_PATHS: list = [
        os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"),
        r"C:\platform-tools\adb.exe",
        r"C:\Android\platform-tools\adb.exe",
    ]

    @classmethod
    def ensure_directories(cls):
        """Create all required data directories."""
        dirs = [
            cls.SCREENSHOT_DIR,
            cls.REPORTS_DIR / "valid",
            cls.REPORTS_DIR / "invalid",
            cls.REPORTS_DIR / "expired",
            cls.STATES_DIR,
            cls.OFFERS_DIR,
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)

    @classmethod
    def validate(cls) -> list[str]:
        """Validate configuration, return list of warnings."""
        warnings = []
        if not cls.GEMINI_API_KEY or cls.GEMINI_API_KEY == "your_gemini_api_key_here":
            warnings.append("⚠️  GEMINI_API_KEY not set. AI features will use fallback mode.")
        return warnings


# Auto-create directories on import
Config.ensure_directories()
