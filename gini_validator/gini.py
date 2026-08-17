"""
Gini - Universal Offer Validator
Hardcoded but intelligent - uses LLM to understand offers, ADB to execute
"""
import subprocess
import time
import re
import json
import requests
from datetime import datetime
from typing import Dict, List, Optional, Tuple

# ============================================================
# ADB CONTROLLER (Direct, no abstraction)
# ============================================================

class ADBController:
    def __init__(self):
        self.device_id = self._get_device()
    
    def _get_device(self) -> str:
        result = subprocess.run(['adb', 'devices'], capture_output=True, text=True)
        for line in result.stdout.split('\n'):
            if 'emulator' in line and 'device' in line:
                return line.split('\t')[0]
        raise RuntimeError("No emulator found. Start Android Studio emulator first.")
    
    def _cmd(self, command: str) -> str:
        full_cmd = f'adb -s {self.device_id} {command}'
        result = subprocess.run(full_cmd, shell=True, capture_output=True, text=True)
        return result.stdout.strip()
    
    def tap(self, x: int, y: int):
        self._cmd(f'shell input tap {x} {y}')
        time.sleep(0.5)
    
    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration: int = 300):
        self._cmd(f'shell input swipe {x1} {y1} {x2} {y2} {duration}')
        time.sleep(1)
    
    def type(self, text: str):
        text = text.replace(' ', '%s')
        self._cmd(f'shell input text {text}')
        time.sleep(0.5)
    
    def press_key(self, key: int):
        self._cmd(f'shell input keyevent {key}')
        time.sleep(0.5)
    
    def back(self):
        self.press_key(4)
    
    def home(self):
        self.press_key(3)
    
    def enter(self):
        self.press_key(66)
    
    def launch_app(self, package: str):
        self._cmd(f'shell monkey -p {package} 1')
        time.sleep(3)
    
    def is_app_installed(self, package: str) -> bool:
        output = self._cmd(f'shell pm list packages | grep {package}')
        return package in output
    
    def install_app(self, playstore_url: str, package: str) -> bool:
        print(f"📦 Installing {package} from Play Store...")
        
        # Open Play Store
        self._cmd(f'shell am start -a android.intent.action.VIEW -d "{playstore_url}"')
        time.sleep(5)
        
        # Tap Install button (try multiple positions)
        install_positions = [(540, 1800), (540, 1700), (540, 1900)]
        for x, y in install_positions:
            self.tap(x, y)
            time.sleep(2)
            
            # Check if download started
            if self.is_app_installed(package) or "downloading" in self._get_screen_text().lower():
                print(f"✅ Installation started")
                break
        
        # Wait for installation
        for i in range(60):  # 2 minutes timeout
            if self.is_app_installed(package):
                print(f"✅ Installed successfully")
                self.back()
                self.back()
                return True
            time.sleep(2)
        
        return False
    
    def screenshot(self, filename: str = None) -> str:
        if not filename:
            filename = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        self._cmd(f'exec-out screencap -p > {filename}')
        print(f"📸 Screenshot: {filename}")
        return filename
    
    def _get_screen_text(self) -> str:
        self._cmd('shell uiautomator dump /sdcard/ui.xml')
        self._cmd('pull /sdcard/ui.xml ui_dump.xml')
        self._cmd('shell rm /sdcard/ui.xml')
        with open('ui_dump.xml', 'r', encoding='utf-8') as f:
            return f.read()
    
    def check_discount(self) -> Tuple[bool, Optional[str]]:
        """Check if discount was applied on current screen"""
        text = self._get_screen_text().lower()
        
        success_keywords = ["applied", "saved", "discount", "₹", "you saved", "coupon applied"]
        failure_keywords = ["invalid", "expired", "not valid", "doesn't apply", "enter valid"]
        
        for kw in success_keywords:
            if kw in text:
                # Try to extract amount
                import re
                match = re.search(r'[₹](\d+)', text)
                if match:
                    return True, f"₹{match.group(1)}"
                match = re.search(r'(\d+)%', text)
                if match:
                    return True, f"{match.group(1)}% off"
                return True, "Discount applied"
        
        for kw in failure_keywords:
            if kw in text:
                # Try to get error message
                match = re.search(r'([^.]+invalid[^.]+)', text)
                if match:
                    return False, match.group(1)
                return False, "Invalid or expired coupon"
        
        return False, None


# ============================================================
# OLLAMA LLM FOR T&C PARSING
# ============================================================

class OllamaParser:
    def __init__(self, model: str = "deepseek-r1:14b"):
        self.model = model
        self.url = "http://localhost:11434/api/generate"
    
    def parse_terms(self, brand: str, details: str, terms: str, code: str) -> Dict:
        """Send T&C to Ollama and get structured validation rules"""
        
        prompt = f"""Analyze this offer and return ONLY valid JSON (no other text):

Brand: {brand}
Details: {details}
Terms: {terms}
Coupon Code: {code}

Return JSON with these exact fields:
{{
    "min_cart_value": number (in INR, 0 if not specified),
    "required_items": ["list", "of", "items"],
    "excluded_items": ["list", "of", "items"],
    "max_discount": number or null,
    "valid_sizes": ["list"] or [],
    "offer_type": "discount" or "cashback" or "free_item",
    "navigation_plan": "brief description of what to do"
}}

Example for Domino's: 
{{
    "min_cart_value": 500,
    "required_items": ["Large Pizza"],
    "excluded_items": [],
    "max_discount": null,
    "valid_sizes": ["Large"],
    "offer_type": "discount",
    "navigation_plan": "Select Non-Veg tab, add a Large Pizza, add a drink to meet min value"
}}"""

        response = requests.post(self.url, json={
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "temperature": 0.3
        })
        
        result = response.json()
        text = result.get('response', '{}')
        
        # Extract JSON from response
        json_match = re.search(r'\{.*\}', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except:
                pass
        
        # Default fallback
        return {
            "min_cart_value": 0,
            "required_items": [],
            "excluded_items": [],
            "max_discount": None,
            "valid_sizes": [],
            "offer_type": "discount",
            "navigation_plan": "Navigate to cart/checkout and apply code"
        }


# ============================================================
# APP-SPECIFIC NAVIGATORS
# ============================================================

class AppNavigator:
    def __init__(self, adb: ADBController):
        self.adb = adb
    
    def navigate_dominos(self, rules: Dict, code: str) -> Tuple[bool, Optional[str]]:
        """Domino's specific navigation"""
        print("🍕 Navigating Domino's app...")
        
        # Wait for app to load
        time.sleep(5)
        
        # Close any popups
        self.adb.tap(540, 2000)
        time.sleep(2)
        
        # Select Non-Veg tab
        self.adb.tap(800, 400)
        time.sleep(2)
        
        # Add a Large Pizza (first item)
        self.adb.tap(540, 800)
        time.sleep(2)
        
        # Select Large size if needed
        if "Large" in rules.get('valid_sizes', []):
            self.adb.tap(540, 1200)  # Size selector
            time.sleep(1)
            self.adb.tap(540, 1400)  # Large option
            time.sleep(1)
        
        # Add to cart
        self.adb.tap(540, 2000)
        time.sleep(2)
        
        # Add beverage to meet min value
        if rules.get('min_cart_value', 0) > 300:
            self.adb.back()
            time.sleep(1)
            self.adb.tap(300, 600)  # Beverages category
            time.sleep(2)
            self.adb.tap(540, 1000)  # First beverage
            time.sleep(2)
            self.adb.tap(540, 2000)  # Add to cart
            time.sleep(2)
        
        # Go to cart
        self.adb.tap(950, 2250)
        time.sleep(2)
        
        # Apply coupon
        self.adb.tap(540, 1800)  # Apply coupon button
        time.sleep(1)
        self.adb.type(code)
        time.sleep(1)
        self.adb.tap(900, 1500)  # Apply button
        time.sleep(3)
        
        # Check result
        return self.adb.check_discount()
    
    def navigate_amazon(self, rules: Dict, code: str) -> Tuple[bool, Optional[str]]:
        """Amazon specific navigation"""
        print("🛍️ Navigating Amazon app...")
        
        # Search for product
        self.adb.tap(540, 200)  # Search bar
        time.sleep(1)
        self.adb.type("mobile phone cover")
        time.sleep(1)
        self.adb.enter()
        time.sleep(3)
        
        # Add first product
        self.adb.tap(540, 800)
        time.sleep(3)
        
        # Add to cart
        self.adb.swipe(540, 1800, 540, 1000, 500)
        self.adb.tap(540, 2000)
        time.sleep(2)
        
        # Go to cart
        self.adb.tap(950, 150)
        time.sleep(2)
        
        # Apply coupon
        self.adb.tap(540, 1800)
        time.sleep(1)
        self.adb.type(code)
        time.sleep(1)
        self.adb.tap(900, 1600)
        time.sleep(3)
        
        return self.adb.check_discount()
    
    def navigate_generic(self, rules: Dict, code: str) -> Tuple[bool, Optional[str]]:
        """Generic navigation for unknown apps"""
        print("🔍 Generic navigation - looking for coupon input...")
        
        # Take screenshot for debugging
        self.adb.screenshot()
        
        # Look for coupon field
        self.adb.swipe(540, 1500, 540, 800, 500)
        time.sleep(1)
        
        # Try to find coupon input (common patterns)
        self.adb.tap(540, 1200)  # Try middle of screen
        time.sleep(1)
        self.adb.type(code)
        time.sleep(1)
        self.adb.tap(900, 1500)
        time.sleep(3)
        
        return self.adb.check_discount()


# ============================================================
# MAIN GINI VALIDATOR
# ============================================================

class GiniValidator:
    def __init__(self):
        self.adb = ADBController()
        self.llm = OllamaParser()
        
        # App package mappings
        self.app_packages = {
            "dominos": "com.Dominos",
            "domino's": "com.Dominos",
            "amazon": "com.amazon.mShop.android.shopping",
            "zomato": "com.application.zomato",
            "swiggy": "in.swiggy.android",
            "redbus": "in.redbus.android",
            "paytm": "net.one97.paytm",
        }
        
        # Play Store URLs
        self.playstore_urls = {
            "dominos": "https://play.google.com/store/apps/details?id=com.Dominos",
            "amazon": "https://play.google.com/store/apps/details?id=com.amazon.mShop.android.shopping",
            "zomato": "https://play.google.com/store/apps/details?id=com.application.zomato",
            "swiggy": "https://play.google.com/store/apps/details?id=in.swiggy.android",
            "redbus": "https://play.google.com/store/apps/details?id=in.redbus.android",
            "paytm": "https://play.google.com/store/apps/details?id=net.one97.paytm",
        }
    
    def validate(self, brand: str, code: str, details: str, terms: str, playstore_url: str = None) -> Dict:
        """
        Main validation function
        """
        print("\n" + "="*60)
        print(f"🤖 GINI VALIDATING: {brand} - {code}")
        print("="*60)
        
        # Step 1: Parse T&C with LLM
        print("\n📖 Parsing terms and conditions...")
        rules = self.llm.parse_terms(brand, details, terms, code)
        print(f"   Min cart value: ₹{rules.get('min_cart_value', 0)}")
        print(f"   Required items: {rules.get('required_items', [])}")
        print(f"   Plan: {rules.get('navigation_plan', 'Unknown')[:100]}...")
        
        # Step 2: Get app package
        brand_lower = brand.lower()
        package = self.app_packages.get(brand_lower)
        
        if not package:
            return {
                "success": False,
                "error": f"Unknown brand: {brand}. Supported: {list(self.app_packages.keys())}"
            }
        
        # Step 3: Install app if needed
        if not self.adb.is_app_installed(package):
            url = playstore_url or self.playstore_urls.get(brand_lower)
            if not url:
                return {"success": False, "error": f"No Play Store URL for {brand}"}
            
            if not self.adb.install_app(url, package):
                return {"success": False, "error": f"Failed to install {brand}"}
        
        # Step 4: Launch app
        print(f"\n🚀 Launching {brand}...")
        self.adb.launch_app(package)
        
        # Step 5: Navigate based on brand
        navigator = AppNavigator(self.adb)
        
        if brand_lower in ["dominos", "domino's"]:
            is_valid, discount = navigator.navigate_dominos(rules, code)
        elif brand_lower == "amazon":
            is_valid, discount = navigator.navigate_amazon(rules, code)
        else:
            is_valid, discount = navigator.navigate_generic(rules, code)
        
        # Step 6: Take final screenshot
        self.adb.screenshot(f"result_{brand}_{code}.png")
        
        # Step 7: Return result
        return {
            "success": True,
            "is_valid": is_valid,
            "discount": discount,
            "brand": brand,
            "code": code,
            "rules": rules
        }


# ============================================================
# INTERACTIVE MODE
# ============================================================

def interactive():
    print("\n" + "="*60)
    print("🤖 GINI - UNIVERSAL OFFER VALIDATOR")
    print("="*60)
    
    print("\nEnter offer details:")
    print("-" * 40)
    
    brand = input("Brand name (dominos, amazon, zomato, swiggy, redbus, paytm): ").strip()
    code = input("Redeem code: ").strip().upper()
    details = input("Offer details: ").strip()
    
    print("\nTerms & Conditions (paste, then press Enter twice):")
    lines = []
    while True:
        line = input()
        if line == "" and lines:
            break
        lines.append(line)
    terms = "\n".join(lines)
    
    playstore = input("\nPlay Store URL (optional, press Enter to skip): ").strip()
    
    # Validate
    gini = GiniValidator()
    result = gini.validate(brand, code, details, terms, playstore if playstore else None)
    
    print("\n" + "="*60)
    print("📊 VALIDATION RESULT")
    print("="*60)
    
    if result.get('success'):
        if result['is_valid']:
            print(f"✅ COUPON IS VALID!")
            print(f"   Discount: {result['discount']}")
        else:
            print(f"❌ COUPON IS INVALID")
            print(f"   Reason: {result['discount']}")
    else:
        print(f"❌ ERROR: {result.get('error')}")
    
    return result


if __name__ == "__main__":
    try:
        interactive()
    except KeyboardInterrupt:
        print("\n\n👋 Goodbye!")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        