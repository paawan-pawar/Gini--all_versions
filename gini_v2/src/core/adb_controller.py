"""
ADB Controller v2.0 — Enhanced wrapper for Android Debug Bridge.

Key improvements over v1:
- Auto-detects ADB path from ANDROID_HOME / common locations
- Element-based interactions (find_and_tap, wait_for_element) instead of hardcoded coords
- Integrated UI XML parsing via ui_automator
- Robust error handling and logging
"""
import subprocess
import time
import re
import os
import logging
from typing import Optional
from pathlib import Path

from src.utils.config import Config
from src.utils.ui_automator import (
    UIElement, parse_ui_xml, find_by_text, find_by_resource_id,
    find_clickable, find_input_fields, extract_all_text, get_screen_summary,
)

logger = logging.getLogger("gini.adb")


class ADBController:
    """Enhanced ADB controller with intelligent element finding."""

    def __init__(self, device_id: Optional[str] = None):
        self.adb_path = self._resolve_adb_path()
        self.device_id = device_id or self._detect_device()
        self._screen_size: Optional[tuple[int, int]] = None
        logger.info(f"ADB ready: {self.adb_path} → device={self.device_id}")

    # ═══════════════════════════════════════════════════════════════
    #  ADB PATH RESOLUTION
    # ═══════════════════════════════════════════════════════════════

    def _resolve_adb_path(self) -> str:
        """Auto-detect ADB executable path."""
        # 1. Check config override
        if Config.ADB_PATH != "auto":
            if os.path.exists(Config.ADB_PATH):
                return Config.ADB_PATH

        # 2. Check ANDROID_HOME env variable
        android_home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
        if android_home:
            adb = os.path.join(android_home, "platform-tools", "adb.exe")
            if os.path.exists(adb):
                return adb

        # 3. Check common installation paths
        for path in Config.ADB_SEARCH_PATHS:
            expanded = os.path.expandvars(path)
            if os.path.exists(expanded):
                return expanded

        # 4. Check if adb is in system PATH
        try:
            result = subprocess.run(
                ["adb", "version"], capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                return "adb"
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

        raise RuntimeError(
            "ADB not found. Install Android Studio and ensure platform-tools is in PATH, "
            "or set ADB_PATH in .env"
        )

    def _detect_device(self) -> str:
        """Detect first connected device/emulator."""
        if Config.EMULATOR_DEVICE_ID != "auto":
            return Config.EMULATOR_DEVICE_ID

        result = subprocess.run(
            [self.adb_path, "devices"], capture_output=True, text=True, timeout=10
        )
        for line in result.stdout.strip().split("\n")[1:]:
            line = line.strip()
            if line and "device" in line and "offline" not in line:
                device_id = line.split("\t")[0]
                logger.info(f"Connected to: {device_id}")
                return device_id

        raise RuntimeError(
            "No emulator/device found. Start Android Studio emulator first."
        )

    # ═══════════════════════════════════════════════════════════════
    #  LOW-LEVEL COMMANDS
    # ═══════════════════════════════════════════════════════════════

    def _run(self, command: list[str], timeout: int = 30) -> tuple[int, str]:
        """Execute an ADB command. Returns (return_code, stdout)."""
        cmd = [self.adb_path]
        if self.device_id:
            cmd.extend(["-s", self.device_id])
        cmd.extend(command)

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            return result.returncode, result.stdout.strip()
        except subprocess.TimeoutExpired:
            logger.warning(f"Command timed out: {' '.join(command)}")
            return -1, ""

    def shell(self, command: str, timeout: int = 30) -> str:
        """Run shell command on device."""
        _, output = self._run(["shell", command], timeout=timeout)
        return output

    # ═══════════════════════════════════════════════════════════════
    #  INPUT ACTIONS
    # ═══════════════════════════════════════════════════════════════

    def tap(self, x: int, y: int, delay: float = 0.3):
        """Tap at specific coordinates."""
        self._run(["shell", "input", "tap", str(x), str(y)])
        time.sleep(delay)

    def long_press(self, x: int, y: int, duration: int = 1000):
        """Long press at coordinates."""
        self._run(["shell", "input", "swipe", str(x), str(y), str(x), str(y), str(duration)])

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration: int = 300):
        """Swipe from (x1,y1) to (x2,y2)."""
        self._run(["shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration)])

    def scroll_down(self, amount: float = 0.5):
        """Scroll down by a fraction of screen height."""
        w, h = self.get_screen_size()
        cx = w // 2
        start_y = int(h * 0.7)
        end_y = int(h * (0.7 - amount))
        end_y = max(end_y, int(h * 0.1))
        self.swipe(cx, start_y, cx, end_y, 400)
        time.sleep(0.5)

    def scroll_up(self, amount: float = 0.5):
        """Scroll up by a fraction of screen height."""
        w, h = self.get_screen_size()
        cx = w // 2
        start_y = int(h * 0.3)
        end_y = int(h * (0.3 + amount))
        end_y = min(end_y, int(h * 0.9))
        self.swipe(cx, start_y, cx, end_y, 400)
        time.sleep(0.5)

    def type_text(self, text: str):
        """Type text into focused field. Handles special characters."""
        # ADB input text doesn't handle spaces/special chars well
        escaped = text.replace(" ", "%s").replace("&", "\\&").replace("<", "\\<").replace(">", "\\>")
        self._run(["shell", "input", "text", escaped])

    def clear_and_type(self, text: str, field_element: Optional[UIElement] = None):
        """Clear existing text in a field and type new text."""
        if field_element:
            self.tap(field_element.center_x, field_element.center_y, delay=0.3)

        # Select all existing text and delete
        self.shell("input keyevent KEYCODE_MOVE_END")
        self.shell("input keyevent --longpress KEYCODE_DEL")
        time.sleep(0.2)

        # Also try Ctrl+A then Delete for robustness
        self.shell("input keyevent 29 --meta CTRL_ON")  # Ctrl+A
        time.sleep(0.1)
        self.shell("input keyevent KEYCODE_DEL")
        time.sleep(0.2)

        self.type_text(text)

    def press_key(self, key_code: int):
        """Press a key by code (4=BACK, 3=HOME, 66=ENTER, 82=MENU)."""
        self._run(["shell", "input", "keyevent", str(key_code)])

    def press_back(self):
        self.press_key(4)
        time.sleep(0.5)

    def press_home(self):
        self.press_key(3)
        time.sleep(0.5)

    def press_enter(self):
        self.press_key(66)
        time.sleep(0.3)

    def press_tab(self):
        self.press_key(61)
        time.sleep(0.2)

    # ═══════════════════════════════════════════════════════════════
    #  APP MANAGEMENT
    # ═══════════════════════════════════════════════════════════════

    def launch_app(self, package_name: str, activity: Optional[str] = None):
        """Launch an app by package name."""
        if activity:
            # If a full component string is provided (pkg/activity), start it directly.
            if "/" in activity:
                self.shell(f"am start -n {activity}")
                time.sleep(3)
                logger.info(f"Launched component: {activity}")
                return
            self.shell(f"am start -n {package_name}/{activity}")
        else:
            # Use monkey to launch main activity
            self.shell(f"monkey -p {package_name} -c android.intent.category.LAUNCHER 1")
        time.sleep(3)
        logger.info(f"Launched: {package_name}")

    def start_activity(self, component: str):
        """Start an activity/component.

        Accepts either a full component string like 'pkg/.MainActivity' or
        'pkg/com.example.MainActivity'.
        """
        if not component:
            return
        if "/" in component:
            self.shell(f"am start -n {component}")
            time.sleep(2)
            return
        # Fallback: treat as package name
        self.launch_app(component)

    def force_stop(self, package_name: str):
        """Force stop an app."""
        self.shell(f"am force-stop {package_name}")
        time.sleep(1)

    def is_app_installed(self, package_name: str) -> bool:
        """Check if app is installed."""
        output = self.shell(f"pm list packages {package_name}")
        return f"package:{package_name}" in output

    def get_current_activity(self) -> str:
        """Get current foreground activity."""
        # Try newer method first
        output = self.shell("dumpsys activity activities | grep mResumedActivity")
        match = re.search(r'([\w\.]+)/([\w\.]+)', output)
        if match:
            return f"{match.group(1)}/{match.group(2)}"

        # Fallback
        output = self.shell("dumpsys window | grep mCurrentFocus")
        match = re.search(r'([\w\.]+)/([\w\.]+)', output)
        return match.group(0) if match else "unknown"

    def get_current_package(self) -> str:
        """Get current foreground package name."""
        activity = self.get_current_activity()
        return activity.split("/")[0] if "/" in activity else activity

    # ═══════════════════════════════════════════════════════════════
    #  DEVICE INFO
    # ═══════════════════════════════════════════════════════════════

    def get_screen_size(self) -> tuple[int, int]:
        """Get device screen resolution. Cached after first call."""
        if self._screen_size:
            return self._screen_size

        output = self.shell("wm size")
        match = re.search(r'(\d+)x(\d+)', output)
        if match:
            self._screen_size = (int(match.group(1)), int(match.group(2)))
        else:
            self._screen_size = (1080, 2400)  # Fallback

        return self._screen_size

    def get_api_level(self) -> int:
        """Get Android API level."""
        output = self.shell("getprop ro.build.version.sdk")
        try:
            return int(output.strip())
        except ValueError:
            return 30

    # ═══════════════════════════════════════════════════════════════
    #  SCREENSHOTS & UI HIERARCHY
    # ═══════════════════════════════════════════════════════════════

    def take_screenshot(self, local_path: Optional[str | Path] = None) -> Path:
        """Take screenshot and save locally. Returns the path."""
        if local_path is None:
            from src.utils.screenshot import generate_screenshot_path
            local_path = generate_screenshot_path()

        local_path = Path(local_path)
        local_path.parent.mkdir(parents=True, exist_ok=True)

        remote = "/sdcard/gini_screenshot.png"
        self._run(["shell", "screencap", "-p", remote])
        self._run(["pull", remote, str(local_path)])
        self._run(["shell", "rm", remote])

        logger.debug(f"Screenshot: {local_path}")
        return local_path

    def get_ui_hierarchy(self) -> str:
        """Get current UI hierarchy as XML string."""
        remote = "/sdcard/gini_ui.xml"
        self._run(["shell", "uiautomator", "dump", remote], timeout=15)

        # Pull to temp location
        local = Config.PROJECT_ROOT / "data" / "ui_dump.xml"
        local.parent.mkdir(parents=True, exist_ok=True)
        self._run(["pull", remote, str(local)])
        self._run(["shell", "rm", remote])

        try:
            return local.read_text(encoding="utf-8")
        except Exception:
            return ""

    def get_ui_elements(self) -> list[UIElement]:
        """Get parsed UI elements from current screen."""
        xml = self.get_ui_hierarchy()
        return parse_ui_xml(xml)

    def get_screen_text(self) -> list[str]:
        """Get all visible text on current screen."""
        elements = self.get_ui_elements()
        return extract_all_text(elements)

    # ═══════════════════════════════════════════════════════════════
    #  INTELLIGENT ELEMENT INTERACTION  (the core upgrade)
    # ═══════════════════════════════════════════════════════════════

    def find_element(self, text: str = None, resource_id: str = None,
                     exact: bool = False) -> Optional[UIElement]:
        """Find a single element by text or resource-id. Returns None if not found."""
        elements = self.get_ui_elements()

        if text:
            matches = find_by_text(elements, text, exact=exact)
        elif resource_id:
            matches = find_by_resource_id(elements, resource_id)
        else:
            return None

        if not matches:
            return None

        # Prefer clickable elements
        clickable = [m for m in matches if m.clickable]
        if clickable:
            return clickable[0]
        return matches[0]

    def find_and_tap(self, text: str = None, resource_id: str = None,
                     exact: bool = False, delay: float = 1.0) -> bool:
        """Find an element and tap its center. Returns True if found and tapped."""
        element = self.find_element(text=text, resource_id=resource_id, exact=exact)
        if element:
            self.tap(element.center_x, element.center_y, delay=delay)
            logger.info(f"Tapped: '{element.display_text}' @ ({element.center_x}, {element.center_y})")
            return True

        logger.warning(f"Element not found: text='{text}' id='{resource_id}'")
        return False

    def wait_for_element(self, text: str = None, resource_id: str = None,
                         timeout: int = None, poll_interval: float = 1.5) -> Optional[UIElement]:
        """Wait for an element to appear on screen. Returns element or None on timeout."""
        if timeout is None:
            timeout = Config.ELEMENT_WAIT_TIMEOUT

        start = time.time()
        while time.time() - start < timeout:
            element = self.find_element(text=text, resource_id=resource_id)
            if element:
                return element
            time.sleep(poll_interval)

        logger.warning(f"Timeout waiting for: text='{text}' id='{resource_id}'")
        return None

    def wait_and_tap(self, text: str = None, resource_id: str = None,
                     timeout: int = None, delay: float = 1.0) -> bool:
        """Wait for element to appear, then tap it."""
        element = self.wait_for_element(text=text, resource_id=resource_id, timeout=timeout)
        if element:
            self.tap(element.center_x, element.center_y, delay=delay)
            logger.info(f"Wait+Tap: '{element.display_text}'")
            return True
        return False

    def scroll_to_find(self, text: str, max_scrolls: int = 5,
                       direction: str = "down") -> Optional[UIElement]:
        """Scroll until element with given text is found."""
        for i in range(max_scrolls):
            element = self.find_element(text=text)
            if element:
                return element

            if direction == "down":
                self.scroll_down(0.4)
            else:
                self.scroll_up(0.4)

            time.sleep(1)

        return None

    def scroll_and_tap(self, text: str, max_scrolls: int = 5) -> bool:
        """Scroll to find and tap an element."""
        element = self.scroll_to_find(text, max_scrolls)
        if element:
            self.tap(element.center_x, element.center_y)
            return True
        return False

    def wait_for_screen_change(self, timeout: int = 10) -> bool:
        """Wait until the screen content changes. Returns True if changed."""
        initial_text = set(self.get_screen_text())
        start = time.time()
        while time.time() - start < timeout:
            time.sleep(1)
            current_text = set(self.get_screen_text())
            if current_text != initial_text:
                return True
        return False

    def is_text_on_screen(self, text: str) -> bool:
        """Quick check if text is visible on current screen."""
        screen_text = " ".join(self.get_screen_text()).lower()
        return text.lower() in screen_text

    def handle_popup(self, accept: bool = True) -> bool:
        """Try to dismiss a popup/dialog by tapping Accept/Allow/OK or Deny/Cancel."""
        if accept:
            keywords = ["Allow", "OK", "Accept", "Yes", "Got it", "Continue",
                        "ALLOW", "ACCEPT", "I agree", "Agree", "CONFIRM"]
        else:
            keywords = ["Deny", "Cancel", "No", "Not now", "Skip", "Later",
                        "DENY", "NO THANKS", "Maybe Later", "Dismiss"]

        for kw in keywords:
            if self.find_and_tap(text=kw, delay=1.0):
                logger.info(f"Popup dismissed with: '{kw}'")
                return True
        return False