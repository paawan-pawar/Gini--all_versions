# 🤖 Gini v2.0 — Agentic AI Offer Validator

An AI-powered agent that **automatically validates coupon/offer codes** on any app or website. It understands Terms & Conditions, navigates apps using Gemini Vision, adds items to cart, applies coupon codes, and generates detailed validation reports.

## 🚀 How It Works

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  You Enter   │────▶│  AI Parses   │────▶│  AI Navigates│────▶│   Report     │
│  Offer Info  │     │  T&C Rules   │     │  App + Tests │     │  Generated   │
└──────────────┘     └──────────────┘     └──────────────┘     └──────────────┘
```

1. **Input** — You provide: App name, coupon code, Play Store link, T&C, expiry date
2. **Understand** — Gemini AI parses the T&C to extract rules (min order, max discount, valid categories)
3. **Navigate** — AI installs the app (if needed), opens it, navigates menus, adds items to cart
4. **Validate** — AI applies the coupon code and checks if it works
5. **Report** — Generates valid/invalid report with screenshots and savings info
6. **Monitor** — Schedules daily rechecks; generates expired/red-flag reports automatically

## 📦 Setup

### Prerequisites
- Python 3.11+
- Android Studio with an emulator running
- Gemini API key (free from [Google AI Studio](https://aistudio.google.com/apikey))

### Installation

```bash
# Clone and enter project
cd gini

# Install dependencies
pip install -r requirements.txt

# Setup environment
copy .env.example .env
# Edit .env and add your GEMINI_API_KEY
```

### Verify Setup

```bash
# Test ADB connection (make sure emulator is running)
python -m tests.test_adb

# Test full flow (models + T&C parsing + optional emulator test)
python -m tests.test_full_flow
```

## 🎮 Usage

### Interactive Mode
```bash
python -m src.main
```

Choose from:
1. **Validate** — Enter offer details and run validation
2. **Recheck** — Run daily rechecks on saved offers
3. **Reports** — View all validation reports
4. **Status** — Check device and system status

### Command Line
```bash
python -m src.main validate    # Direct to validation
python -m src.main recheck     # Run daily rechecks
python -m src.main reports     # View reports
python -m src.main status      # Check status
```

### Example: Dominos Coupon

```
📱 App Name: Dominos
📋 Offer Title: 50% Off Pizza
🔑 Redeem Code: SAVE50
🔗 Play Store: https://play.google.com/store/apps/details?id=com.Dominos
📜 T&C: Valid on medium and large pizzas. Min order ₹400. Max discount ₹150.
📅 Expiry: 2026-05-30
```

## 📁 Project Structure

```
gini/
├── .env                          # API keys (gitignored)
├── .env.example                  # Template
├── requirements.txt              # Dependencies
├── src/
│   ├── main.py                   # CLI entry point
│   ├── ai/
│   │   ├── ai_brain.py           # Gemini Vision + LLM intelligence
│   │   └── tc_parser.py          # T&C understanding
│   ├── core/
│   │   ├── adb_controller.py     # Enhanced ADB with element finding
│   │   ├── app_manager.py        # App install/launch management
│   │   └── device_manager.py     # Device lifecycle
│   ├── models/
│   │   ├── offer.py              # Offer data model
│   │   ├── offer_rules.py        # Parsed T&C rules
│   │   └── report.py             # Validation report model
│   ├── navigation/
│   │   └── smart_navigator.py    # AI-driven universal navigator
│   ├── reports/
│   │   └── report_generator.py   # Report CRUD and display
│   ├── scheduler/
│   │   └── scheduler.py          # Daily recheck scheduling
│   ├── state/
│   │   └── state_manager.py      # Cart/payment state persistence
│   ├── utils/
│   │   ├── config.py             # Configuration management
│   │   ├── screenshot.py         # Screenshot utilities
│   │   └── ui_automator.py       # UI XML parsing engine
│   └── validators/
│       ├── mobile_validator.py   # Mobile app validation pipeline
│       └── web_validator.py      # Website validation (Playwright)
├── data/
│   ├── cart_states/              # Saved offer states for rechecking
│   ├── offers/                   # Saved offer definitions
│   ├── reports/                  # Generated reports
│   │   ├── valid/
│   │   ├── invalid/
│   │   └── expired/
│   └── screenshots/              # Evidence screenshots
└── tests/
    ├── test_adb.py               # ADB connection test
    └── test_full_flow.py         # End-to-end test
```

## 🧠 Key Architecture Decisions

### AI-Driven Navigation (No Hardcoded Coordinates)
The old v1 used `tap(540, 1800)` — hardcoded pixel positions that break on any different device. v2.0 uses:
- **UI Hierarchy parsing** — Reads Android's accessibility XML to find elements by text/ID
- **Gemini Vision** — Screenshots are analyzed by AI to understand what's on screen
- **Smart decisions** — AI decides what to tap, type, or scroll based on the current goal

### Universal App Support
No app-specific navigation code. The `SmartNavigator` works with ANY app:
- Dominos, Zomato, Swiggy, Amazon, Flipkart, MakeMyTrip, etc.
- Handles login screens (skip/guest mode)
- Handles popups and permissions automatically

### State Persistence
After a successful validation, the cart state is saved. Daily rechecks can:
- Skip item selection (already knows what to check)
- Directly re-validate the coupon
- Auto-generate expired reports when offers stop working

## 🔮 Future: Cloud Devices
Currently tested with local Android Studio emulator. Ready for cloud migration to:
- **Xingjie Cloud Phone (星界云手机)**
- **Genymotion Cloud on Alibaba Cloud**

The `DeviceManager` abstraction layer makes switching to cloud devices straightforward.

## 📄 License
Private — Internal use only.
