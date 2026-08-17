"""
Test ADB Connection — Verifies emulator is connected and basic operations work.
Run: python -m tests.test_adb
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))


def test_adb_connection():
    """Test basic ADB connectivity and operations."""
    print("\n" + "="*50)
    print("🔌 ADB CONNECTION TEST")
    print("="*50 + "\n")

    # 1. Import and initialize
    print("1️⃣  Initializing ADB Controller...")
    try:
        from src.core.adb_controller import ADBController
        adb = ADBController()
        print(f"   ✅ Connected to: {adb.device_id}")
    except Exception as e:
        print(f"   ❌ FAILED: {e}")
        print("\n   ➜  Make sure your Android Studio emulator is running!")
        return False

    # 2. Screen size
    print("\n2️⃣  Getting screen size...")
    try:
        w, h = adb.get_screen_size()
        print(f"   ✅ Screen: {w}x{h}")
    except Exception as e:
        print(f"   ❌ FAILED: {e}")

    # 3. API level
    print("\n3️⃣  Getting API level...")
    try:
        api = adb.get_api_level()
        print(f"   ✅ API Level: {api}")
    except Exception as e:
        print(f"   ❌ FAILED: {e}")

    # 4. Current activity
    print("\n4️⃣  Getting current activity...")
    try:
        activity = adb.get_current_activity()
        print(f"   ✅ Activity: {activity}")
    except Exception as e:
        print(f"   ❌ FAILED: {e}")

    # 5. Screenshot
    print("\n5️⃣  Taking screenshot...")
    try:
        path = adb.take_screenshot()
        print(f"   ✅ Screenshot saved: {path}")
    except Exception as e:
        print(f"   ❌ FAILED: {e}")

    # 6. UI Hierarchy
    print("\n6️⃣  Dumping UI hierarchy...")
    try:
        elements = adb.get_ui_elements()
        print(f"   ✅ Found {len(elements)} UI elements")
        texts = adb.get_screen_text()
        if texts:
            print(f"   📝 Visible text: {', '.join(texts[:10])}")
    except Exception as e:
        print(f"   ❌ FAILED: {e}")

    # 7. Element finding
    print("\n7️⃣  Testing element finder...")
    try:
        from src.utils.ui_automator import get_screen_summary
        elements = adb.get_ui_elements()
        summary = get_screen_summary(elements)
        print(f"   📊 Screen summary:\n      {summary[:300]}")
    except Exception as e:
        print(f"   ❌ FAILED: {e}")

    # 8. Device info
    print("\n8️⃣  Device info...")
    try:
        from src.core.device_manager import DeviceManager
        dm = DeviceManager(adb.device_id)
        dm.print_status()
    except Exception as e:
        print(f"   ❌ FAILED: {e}")

    print("\n" + "="*50)
    print("✅ ADB CONNECTION TEST COMPLETE")
    print("="*50 + "\n")
    return True


if __name__ == "__main__":
    test_adb_connection()
