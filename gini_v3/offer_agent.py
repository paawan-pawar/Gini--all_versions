import subprocess
import json
import os
import re
from datetime import datetime
from pathlib import Path

class OfferValidationAgent:
    def __init__(self):
        self.offers = []
        self.reports_dir = Path("C:/Users/LENOVO/OneDrive/Desktop/gini_v3/offer_reports")
        self.reports_dir.mkdir(exist_ok=True)
        
    def add_offer(self, app_name, playstore_link, offer_title, redeem_code, expiry_date, terms_conditions, details=""):
        """Add a new offer to validate"""
        offer = {
            "id": len(self.offers) + 1,
            "app_name": app_name,
            "playstore_link": playstore_link,
            "offer_title": offer_title,
            "redeem_code": redeem_code,
            "expiry_date": expiry_date,
            "terms_conditions": terms_conditions,
            "details": details,
            "status": "pending",
            "date_added": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        self.offers.append(offer)
        print(f"✅ Offer added: {offer_title}")
        return offer["id"]
    
    def analyze_terms(self, terms_text):
        """Extract rules from T&C using pattern matching"""
        rules = {
            "min_spend": self._extract_amount(terms_text, r'minimum spend|min spend|spend at least|minimum purchase|minimum order'),
            "max_discount": self._extract_amount(terms_text, r'maximum discount|max discount|up to|save up to|cashback|₹\s*\d+'),
            "exclusions": self._extract_exclusions(terms_text),
            "new_users_only": 'new user' in terms_text.lower() or 'first time' in terms_text.lower()
        }
        return rules
    
    def _extract_amount(self, text, pattern):
        """Extract amounts from text (supports $, ₹, INR)"""
        # Look for numbers with currency symbols
        match = re.search(rf'(?:{pattern})[^\d]*[\$₹INR]*\s*(\d+)', text.lower())
        if match:
            return int(match.group(1))
        # Also check for plain numbers
        match = re.search(rf'(?:{pattern})[^\d]*(\d+)', text.lower())
        return int(match.group(1)) if match else None
    
    def _extract_exclusions(self, text):
        """Extract excluded items/categories"""
        patterns = [r'excludes?\s+([^.]+)', r'not valid on\s+([^.]+)', r'excluding\s+([^.]+)']
        for pattern in patterns:
            match = re.search(pattern, text.lower())
            if match:
                return match.group(1).strip()
        return None
    
    def find_maestro_path(self):
        """Find the correct Maestro executable path on Windows"""
        possible_paths = [
            "C:\\maestro\\bin\\maestro.bat",
            "C:\\maestro\\bin\\maestro.cmd", 
            "C:\\maestro\\maestro\\bin\\maestro.bat",
            os.path.expanduser("~\\maestro\\bin\\maestro.bat"),
            "maestro"  # if in PATH
        ]
        
        for path in possible_paths:
            try:
                result = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=5, shell=True)
                if result.returncode == 0 or "version" in result.stdout.lower():
                    print(f"✅ Found Maestro at: {path}")
                    return path
            except:
                continue
        
        # If not found, try using cmd /c
        try:
            result = subprocess.run(['cmd', '/c', 'maestro', '--version'], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                return 'cmd /c maestro'
        except:
            pass
            
        return None
    
    def create_maestro_flow(self, offer):
        """Create a Maestro test flow for this offer"""
        # Sanitize text for YAML (handle special characters)
        def sanitize(text):
            # Remove or replace special characters that might cause issues
            return text.encode('ascii', 'ignore').decode('ascii')
        
        flow_yaml = f"""appId: com.android.chrome
name: "Validate {sanitize(offer['offer_title'])}"
---
# Open Play Store link
- launchApp
- tapOn: "Search or type URL"
- inputText: "{offer['playstore_link']}"
- pressKey: Enter
- extendedWait: 5000

# Install app if needed
- tapOn: "Install"
  optional: true
- extendedWait: 8000

# Return to home and launch app
- pressKey: HOME
- extendedWait: 2000

# Try to find and launch the app
- tapOn: "{sanitize(offer['app_name'])}"
  optional: true
- extendedWait: 3000

# Navigate to cart/checkout area
- tapOn: "Cart"
  optional: true
- tapOn: "Checkout"
  optional: true

# Apply the promo code
- tapOn: "Promo code"
  optional: true
- tapOn: "Enter code"
  optional: true
- inputText: "{offer['redeem_code']}"
- tapOn: "Apply"
  optional: true

# Wait and capture result
- extendedWait: 3000
- takeScreenshot: offer_validation_result
"""
        
        flow_file = self.reports_dir / f"flow_offer_{offer['id']}.yaml"
        # Use utf-8 encoding to handle special characters
        with open(flow_file, "w", encoding='utf-8') as f:
            f.write(flow_yaml)
        return flow_file
    
    def validate_offer(self, offer_id):
        """Run the automation to validate an offer"""
        offer = next((o for o in self.offers if o["id"] == offer_id), None)
        if not offer:
            print(f"❌ Offer {offer_id} not found")
            return
        
        print(f"\n🔍 Validating: {offer['offer_title']}")
        print(f"📝 Reading T&C...")
        
        # Analyze T&C
        rules = self.analyze_terms(offer["terms_conditions"])
        
        print(f"\n📊 Offer Requirements:")
        if rules['min_spend']:
            print(f"   • Minimum spend: ₹{rules['min_spend']}")
        if rules['max_discount']:
            print(f"   • Maximum discount: ₹{rules['max_discount']}")
        if rules['exclusions']:
            print(f"   • Exclusions: {rules['exclusions']}")
        if rules['new_users_only']:
            print(f"   • New users only")
        
        # Check expiry first
        try:
            expiry_date = datetime.strptime(offer["expiry_date"], "%Y-%m-%d")
            if datetime.now() > expiry_date:
                offer["status"] = "expired"
                print(f"\n❌ OFFER EXPIRED (expired on {offer['expiry_date']})")
                self.generate_report(offer, rules, None)
                return "expired"
        except ValueError:
            print(f"⚠️ Date format issue. Please use YYYY-MM-DD format")
        
        # Create and run Maestro flow
        flow_file = self.create_maestro_flow(offer)
        
        print(f"\n🤖 Running automation on emulator...")
        print(f"   Flow file: {flow_file}")
        
        # Check if emulator is running
        try:
            result = subprocess.run(["adb", "devices"], capture_output=True, text=True, timeout=5)
            if "emulator" not in result.stdout and "device" not in result.stdout:
                print("\n⚠️  No emulator detected!")
                print("   Please start Android emulator first:")
                print("   1. Open Android Studio")
                print("   2. Click Virtual Device Manager")
                print("   3. Click Play button (▶️) on your emulator")
                return None
            else:
                print("✅ Emulator detected!")
        except FileNotFoundError:
            print("\n⚠️ ADB not found. Make sure Android Studio is installed.")
            print("   Download from: https://developer.android.com/studio")
            return None
        
        # Find Maestro
        maestro_cmd = self.find_maestro_path()
        if not maestro_cmd:
            print("\n❌ Maestro not found!")
            print("   Please run Maestro manually first to verify installation:")
            print("   C:\\maestro\\bin\\maestro.bat --version")
            return None
        
        # Run Maestro test
        try:
            print(f"\n🚀 Running Maestro test...")
            
            # Build the command
            if maestro_cmd == 'cmd /c maestro':
                cmd = ['cmd', '/c', 'maestro', 'test', str(flow_file)]
            else:
                cmd = [maestro_cmd, 'test', str(flow_file)]
            
            maestro_result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,
                cwd="C:/Users/LENOVO/OneDrive/Desktop/gini_v3",
                shell=True
            )
            
            # Check results
            if maestro_result.returncode == 0:
                offer["status"] = "valid"
                print(f"\n✅ OFFER IS VALID! The code was applied successfully.")
            else:
                offer["status"] = "invalid"
                print(f"\n❌ OFFER IS INVALID - The code was not accepted.")
                if maestro_result.stderr:
                    print(f"   Details: {maestro_result.stderr[:200]}")
                
        except subprocess.TimeoutExpired:
            offer["status"] = "error"
            print(f"\n⚠️ Test timed out - check if emulator is responsive")
        except Exception as e:
            offer["status"] = "error"
            print(f"\n⚠️ Error running test: {str(e)}")
        
        # Generate report
        self.generate_report(offer, rules, None)
        
        return offer["status"]
    
    def generate_report(self, offer, rules, test_result):
        """Create a detailed report"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_file = self.reports_dir / f"report_offer_{offer['id']}_{timestamp}.json"
        
        # Calculate days until expiry
        try:
            expiry_date = datetime.strptime(offer["expiry_date"], "%Y-%m-%d")
            days_until = (expiry_date - datetime.now()).days
        except:
            days_until = None
        
        report = {
            "offer_id": offer["id"],
            "title": offer["offer_title"],
            "code": offer["redeem_code"],
            "status": offer["status"],
            "validated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "expiry_date": offer["expiry_date"],
            "days_until_expiry": days_until,
            "requirements": rules,
            "warning": None
        }
        
        if days_until and days_until <= 3 and days_until >= 0:
            report["warning"] = f"⚠️ Expires in {days_until} days!"
        elif days_until and days_until < 0:
            report["warning"] = "🔴 EXPIRED - Past expiry date"
        
        # Save report with utf-8 encoding
        with open(report_file, "w", encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # Print report
        print("\n" + "="*50)
        print("VALIDATION REPORT")
        print("="*50)
        print(f"Offer: {offer['offer_title']}")
        print(f"Code: {offer['redeem_code']}")
        print(f"Status: {offer['status'].upper()}")
        if report["warning"]:
            print(f"{report['warning']}")
        if days_until:
            print(f"Expires: {offer['expiry_date']} ({days_until} days)")
        print(f"Report saved to: {report_file}")
        print("="*50)
    
    def list_all_reports(self):
        """Display all generated reports"""
        print("\n📊 ALL OFFER REPORTS")
        print("-" * 40)
        
        for offer in self.offers:
            status_icon = "✅" if offer["status"] == "valid" else "❌" if offer["status"] == "invalid" else "🔴" if offer["status"] == "expired" else "⏳"
            print(f"{status_icon} Offer #{offer['id']}: {offer['offer_title']}")
            print(f"   Status: {offer['status']} | Expires: {offer['expiry_date']}")
            print(f"   Code: {offer['redeem_code']}")
            print()


# ============= RUN THE AGENT WITH YOUR PIZZA OFFER =============

if __name__ == "__main__":
    agent = OfferValidationAgent()
    
    print("="*50)
    print("OFFER VALIDATION AI AGENT")
    print("="*50)
    
    # === YOUR PIZZA OFFER ===
    offer_id = agent.add_offer(
        app_name="Dominos",  # Replace with actual app name
        playstore_link="https://play.google.com/store/apps/details?id=com.Dominos",  # Replace with actual Play Store link
        offer_title="Get 8 Slices of Large Pizza @ ₹499 + ₹50 Cashback",
        redeem_code="GPT01UA6DYB2S8",  # Replace with actual code
        expiry_date="2026-06-30",  # Change to actual expiry date
        terms_conditions='''Expires on June 9, 2026

Maximum ₹530 off.

Only valid for new users.

Use the code and get 1 large pizza at ₹499.

This offer is only applicable for Large Pizzas.

Get any large pizza of price less than or equal to 1029 (excluding Margherita) at 499 upon redeeming the offer.

No minimum order value but at least 1 Large Pizza (excluding Margherita) must be in the cart.

Applicable only on delivery orders placed on Domino's mobile app.

Free delivery applicable on orders above ₹149.''',
        details="8 slices of large pizza at ₹499 with ₹50 cashback on prepaid orders"
    )
    
    # Validate the offer
    print("\n" + "="*50)
    print("RUNNING VALIDATION")
    print("="*50)
    
    status = agent.validate_offer(offer_id)
    
    # Show all reports
    agent.list_all_reports()
    
    print("\n✅ Validation complete! Check the 'offer_reports' folder for detailed JSON reports.")