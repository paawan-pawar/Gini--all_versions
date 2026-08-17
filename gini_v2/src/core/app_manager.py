"""
App Manager v2.0 — Smart app installation, launch, and lifecycle management.

Uses element-based UI interactions instead of hardcoded coordinates.
"""
import re
import time
import logging
from typing import Optional
from src.core.adb_controller import ADBController

logger = logging.getLogger("gini.app")


class AppManager:
    """Manages app installation from Play Store and app lifecycle."""

    def __init__(self, adb: ADBController):
        self.adb = adb

    # ═══════════════════════════════════════════════════════════════
    #  PACKAGE NAME EXTRACTION
    # ═══════════════════════════════════════════════════════════════

    @staticmethod
    def extract_package_from_url(playstore_url: str) -> Optional[str]:
        """Extract package name from Play Store URL."""
        match = re.search(r'id=([\w\.]+)', playstore_url)
        return match.group(1) if match else None

    # ═══════════════════════════════════════════════════════════════
    #  APP INSTALLATION
    # ═══════════════════════════════════════════════════════════════

    def install_from_playstore(self, playstore_url: str,
                                package_name: Optional[str] = None,
                                timeout: int = 180) -> bool:
        """
        Install app from Google Play Store — fully automated.
        Uses element finding instead of hardcoded coordinates.
        """
        if not package_name:
            package_name = self.extract_package_from_url(playstore_url)
            if not package_name:
                logger.error(f"Cannot extract package from URL: {playstore_url}")
                return False

        # Already installed?
        if self.adb.is_app_installed(package_name):
            logger.info(f"Already installed: {package_name}")
            return True

        logger.info(f"Installing from Play Store: {package_name}")

        # Open Play Store page via intent
        self.adb.shell(f'am start -a android.intent.action.VIEW -d "{playstore_url}"')
        time.sleep(5)

        # Take debug screenshot
        self.adb.take_screenshot()

        # Find and tap Install button
        install_tapped = False
        for attempt in range(3):
            # Try various install button patterns
            if self.adb.find_and_tap(text="Install", delay=2.0):
                install_tapped = True
                break
            elif self.adb.find_and_tap(resource_id="install_button", delay=2.0):
                install_tapped = True
                break
            elif self.adb.find_and_tap(resource_id="action_button", delay=2.0):
                install_tapped = True
                break

            time.sleep(2)

        if not install_tapped:
            # Maybe it shows "Open" instead (already installed somehow)
            if self.adb.find_element(text="Open") or self.adb.find_element(text="Update"):
                logger.info("App appears already installed (Open button found)")
                return True
            logger.error("Install button not found")
            return False

        # Handle permissions/agreements
        time.sleep(2)
        self.adb.handle_popup(accept=True)

        # Wait for installation
        logger.info(f"Waiting for installation (up to {timeout}s)...")
        if self._wait_for_install(package_name, timeout):
            logger.info(f"✅ Successfully installed: {package_name}")
            # Go back to home
            self.adb.press_back()
            time.sleep(0.5)
            self.adb.press_back()
            return True

        logger.error(f"Installation timeout: {package_name}")
        return False

    def _wait_for_install(self, package_name: str, timeout: int = 180) -> bool:
        """Wait for app installation to complete."""
        start = time.time()
        while time.time() - start < timeout:
            if self.adb.is_app_installed(package_name):
                return True

            # Also check if Play Store shows "Open" button
            if self.adb.find_element(text="Open"):
                return True

            elapsed = int(time.time() - start)
            if elapsed % 15 == 0 and elapsed > 0:
                logger.info(f"  Still installing... ({elapsed}s)")

            time.sleep(3)

        return False

    # ═══════════════════════════════════════════════════════════════
    #  APP LIFECYCLE
    # ═══════════════════════════════════════════════════════════════

    def ensure_app_ready(self, package_name: str, playstore_url: str = None) -> bool:
        """
        Ensure app is installed and ready to use.
        Installs from Play Store if needed.
        """
        if self.adb.is_app_installed(package_name):
            logger.info(f"App ready: {package_name}")
            return True

        if playstore_url:
            return self.install_from_playstore(playstore_url, package_name)

        # Try constructing Play Store URL
        url = f"https://play.google.com/store/apps/details?id={package_name}"
        return self.install_from_playstore(url, package_name)

    def launch(self, package_name: str, fresh: bool = False):
        """Launch an app. If fresh=True, clear data first."""
        if fresh:
            self.adb.shell(f"pm clear {package_name}")
            time.sleep(1)

        self.adb.force_stop(package_name)
        time.sleep(0.5)
        self.adb.launch_app(package_name)
        time.sleep(3)

        # Handle initial popups/permissions
        for _ in range(3):
            self.adb.handle_popup(accept=True)
            time.sleep(1)

        logger.info(f"App launched: {package_name}")

    def open_deep_link(self, url: str):
        """Open a deep link / URL on the device."""
        self.adb.shell(f'am start -a android.intent.action.VIEW -d "{url}"')
        time.sleep(3)

    def get_app_version(self, package_name: str) -> Optional[str]:
        """Get installed app version."""
        output = self.adb.shell(f"dumpsys package {package_name} | grep versionName")
        match = re.search(r'versionName=([\d\.]+)', output)
        return match.group(1) if match else None

    def uninstall(self, package_name: str):
        """Uninstall an app."""
        self.adb.shell(f"pm uninstall {package_name}")
        logger.info(f"Uninstalled: {package_name}")

    def is_app_foreground(self, package_name: str) -> bool:
        """Check if the given app is currently in the foreground."""
        current = self.adb.get_current_package()
        return package_name in current