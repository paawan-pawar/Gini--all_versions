"""
Device Manager v2.0 — Handles emulator/device lifecycle with cloud-readiness.

Abstracts the device layer so the same code works with:
- Local Android Studio emulator (current)
- Xingjie Cloud Phone (future)
- Genymotion Cloud (future)
"""
import subprocess
import time
import logging
from typing import Optional
from src.core.adb_controller import ADBController

logger = logging.getLogger("gini.device")


class DeviceManager:
    """Manages device lifecycle and health."""

    def __init__(self, device_id: Optional[str] = None):
        self.adb = ADBController(device_id)

    def health_check(self) -> dict:
        """Run full device health check. Returns status dict."""
        status = {
            "connected": False,
            "device_id": self.adb.device_id,
            "screen_size": None,
            "api_level": None,
            "play_store": False,
            "battery": None,
            "issues": [],
        }

        try:
            # Check connection
            ret, out = self.adb._run(["get-state"])
            status["connected"] = "device" in out

            if not status["connected"]:
                status["issues"].append("Device not responding")
                return status

            # Screen size
            status["screen_size"] = self.adb.get_screen_size()

            # API level
            status["api_level"] = self.adb.get_api_level()

            # Play Store
            status["play_store"] = self.adb.is_app_installed("com.android.vending")
            if not status["play_store"]:
                status["issues"].append("Play Store not installed")

            # Battery (for real devices)
            battery_out = self.adb.shell("dumpsys battery | grep level")
            if "level" in battery_out:
                try:
                    level = int(battery_out.split(":")[-1].strip())
                    status["battery"] = level
                    if level < 20:
                        status["issues"].append(f"Low battery: {level}%")
                except ValueError:
                    pass

        except Exception as e:
            status["issues"].append(f"Health check error: {e}")

        return status

    def get_installed_apps(self) -> list[str]:
        """Get list of installed package names (3rd party only)."""
        output = self.adb.shell("pm list packages -3")
        return [
            line.replace("package:", "").strip()
            for line in output.split("\n")
            if line.strip()
        ]

    def clear_app_data(self, package_name: str):
        """Clear app data (reset to fresh install state)."""
        self.adb.shell(f"pm clear {package_name}")
        logger.info(f"Cleared data: {package_name}")

    def reboot(self):
        """Reboot the device/emulator."""
        self.adb._run(["reboot"])
        logger.info("Rebooting device... waiting 45s")
        time.sleep(45)
        # Wait for device to come back
        self._wait_for_boot(timeout=120)

    def _wait_for_boot(self, timeout: int = 120):
        """Wait for device to finish booting."""
        start = time.time()
        while time.time() - start < timeout:
            output = self.adb.shell("getprop sys.boot_completed")
            if output.strip() == "1":
                logger.info("Device boot completed")
                return True
            time.sleep(5)
        logger.warning("Device boot timeout")
        return False

    def wake_screen(self):
        """Wake device screen if off."""
        # Check if screen is on
        output = self.adb.shell("dumpsys power | grep 'mWakefulness'")
        if "Awake" not in output:
            self.adb.press_key(26)  # POWER
            time.sleep(1)
            self.adb.swipe(540, 1800, 540, 800, 300)  # Swipe up to unlock
            time.sleep(1)

    def set_wifi(self, enabled: bool = True):
        """Enable/disable WiFi."""
        state = "enable" if enabled else "disable"
        self.adb.shell(f"svc wifi {state}")

    def get_device_info(self) -> dict:
        """Get comprehensive device information."""
        return {
            "device_id": self.adb.device_id,
            "model": self.adb.shell("getprop ro.product.model").strip(),
            "brand": self.adb.shell("getprop ro.product.brand").strip(),
            "android_version": self.adb.shell("getprop ro.build.version.release").strip(),
            "api_level": self.adb.get_api_level(),
            "screen_size": self.adb.get_screen_size(),
        }

    def print_status(self):
        """Print formatted device status."""
        health = self.health_check()
        info = self.get_device_info()

        print("\n╔══════════════════════════════════════════╗")
        print("║         📱 DEVICE STATUS                 ║")
        print("╠══════════════════════════════════════════╣")
        print(f"║  Device: {info['device_id']:<31}║")
        print(f"║  Model:  {info['model']:<31}║")
        print(f"║  Android: {info['android_version']} (API {info['api_level']}){' ' * (22 - len(info['android_version']) - len(str(info['api_level'])))}║")
        print(f"║  Screen: {info['screen_size'][0]}x{info['screen_size'][1]:<26}║")
        print(f"║  Play Store: {'✅ Yes' if health['play_store'] else '❌ No':<27}║")
        status_icon = "🟢" if health["connected"] else "🔴"
        print(f"║  Status: {status_icon} {'Connected' if health['connected'] else 'Disconnected':<28}║")

        if health["issues"]:
            print("║                                          ║")
            print("║  ⚠️  Issues:                              ║")
            for issue in health["issues"]:
                print(f"║    • {issue:<35}║")

        print("╚══════════════════════════════════════════╝")