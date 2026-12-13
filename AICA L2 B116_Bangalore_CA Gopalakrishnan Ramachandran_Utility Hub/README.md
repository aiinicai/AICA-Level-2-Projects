# Utility Hub

**AICA Level 2 Project** | CA Gopalakrishnan Ramachandran | Batch 116, Bangalore

A one-stop daily utility app for **Android** and **desktop (Windows / macOS / Linux)**. It's one Python codebase built with [Flet](https://flet.dev). The app icon is a navy-and-cream **tool-tiles** symbol (calculator, rupee, clock, ruler: a hub of daily tools); the **GR** logo appears inside the app.

## What's inside

**Home screen**
- **Search:** type "emi", "kg", "usd" or "dubai" to jump straight to a tool, a unit pair, a currency (with today's rate) or a city (with its current time).
- **Favourites:** tap the star on any tool to pin it to the top.
- **Recent:** your last few tools appear as quick chips.
- **Today's rates:** USD, EUR, GBP, AED, SGD and JPY in rupees.

**On every result screen**
- **Tap any result to copy it**, for example the EMI amount or a converted value.
- **Share:** sends a neat summary through the phone's share sheet (WhatsApp, email and so on). On the desktop it copies the summary.
- **Star:** pins or unpins the tool.

| Section | Tool | Highlights |
|---|---|---|
| Loans & Interest | **Loan EMI** | Solve for EMI, tenure, rate or loan amount. Sliders, a principal/interest donut, and a yearly repayment chart and table. |
| | **Loan Prepayment** | A one-time and/or monthly extra payment, either reducing the tenure or reducing the EMI. Shows interest saved and a without-vs-with comparison. |
| | **Interest** | Simple or compound interest. Solve for maturity, rate, time or principal, with a growth chart. |
| Savings & Planning | **SIP & Goals** | Future value, SIP needed or time needed, with step-up and lumpsum |
| | **RD · PPF · EPF · SSY** | Post Office/bank RD (quarterly compounding), PPF (15 years + extensions), EPF to retirement (your share + employer share, excluding EPS) and Sukanya Samriddhi (deposits for 15 years, matures at 21). Defaults are the Oct–Dec 2026 rates. |
| | **Retirement Planner** | Corpus needed (expenses rising with inflation), what your savings grow to, the shortfall and the monthly SIP needed |
| | **Inflation** | Future cost of something, or today's value of a future amount |
| Money & Shopping | **Currency** | INR + 20 major currencies, live rates, saved for offline use |
| | **GST** | Add or remove GST, with a CGST/SGST/IGST breakup |
| | **Discount** | Discount + extra discount + coupon + cashback |
| | **Unit Price** | Compare up to 6 packs (g/kg, ml/L, pieces/dozen) to see the best value and how much costlier the others are |
| Home & Travel | **Electricity Cost** | Appliance list (21 presets including AC, geyser and EV charging) giving units per month, the bill, the yearly cost and the biggest consumer. The list and your rate are remembered. |
| | **Trip Cost** | Petrol, diesel, CNG or EV; one-way or return; tolls; split per person; cost per km |
| Measure & Time | **Unit Converter** | 13 categories, including Indian units |
| | **World Clock** | Live clocks, a 12/24-hour switch and a meeting planner |
| | **Working Days** | Business days between dates, weekly-off rules including bank Saturdays, your own holidays |
| | **Timer & Stopwatch** | Countdown with presets, +1 min and a "Time's up!" alert; stopwatch with laps. Both keep running while you use other tools. |
| Everyday | **Calculator** | Basic and scientific modes, calculator-style %, history and keyboard support |
| | **Percentage** | X% of Y, X as a % of Y, % change, and add/subtract a % |
| | **Age & Dates** | Exact age, days between dates, next birthday, and add days |
| | **Bill Split & Tip** | Per-person share with tip and extra charges |
| | **Quick Pickers** | Coin toss, dice (1–6), random numbers, and picking a name, shuffling or making teams from a list |

Settings: dark or light theme, and Indian (1,00,000) or international (100,000) number format.

**Exchange-rate sources** (the app tries them in this order): ExchangeRate-API (`open.er-api.com`), then fawazahmed0 currency-api on jsDelivr, then Frankfurter (European Central Bank). These are mid-market rates; banks add their own margin.

## Screenshots

| | | |
|---|---|---|
| <img src="Screenshots/01_home.png" width="240"><br>Home: search, today's rates, favourites, recent | <img src="Screenshots/02_search.png" width="240"><br>Search | <img src="Screenshots/03_loan_emi.png" width="240"><br>Loan EMI |
| <img src="Screenshots/04_loan_prepayment.png" width="240"><br>Loan Prepayment | <img src="Screenshots/05_savings_schemes.png" width="240"><br>RD · PPF · EPF · SSY | <img src="Screenshots/06_retirement.png" width="240"><br>Retirement Planner |
| <img src="Screenshots/07_currency.png" width="240"><br>Currency | <img src="Screenshots/08_unit_price.png" width="240"><br>Unit Price | <img src="Screenshots/09_electricity.png" width="240"><br>Electricity Cost |
| <img src="Screenshots/10_unit_converter.png" width="240"><br>Unit Converter | <img src="Screenshots/11_world_clock.png" width="240"><br>World Clock | <img src="Screenshots/12_calculator.png" width="240"><br>Calculator |
| <img src="Screenshots/13_timer.png" width="240"><br>Timer & Stopwatch | <img src="Screenshots/14_quick_pickers.png" width="240"><br>Quick Pickers | <img src="Screenshots/15_desktop_home.png" width="240"><br>Desktop window |

*The phone screenshots were taken in a test environment without internet, so the currency screen shows built-in approximate rates. On a connected phone it shows live rates.*

---

## Run on a desktop (Windows)
Install **Python 3.10 or newer** from python.org and tick **"Add Python to PATH"** during setup. Then:

- **`Start Utility Hub.bat`** opens the app without a console window. The first time, it installs Flet (about a minute).
- **`Create Desktop Shortcut.bat`** (run it once) puts a **Utility Hub** shortcut with the **app icon** on your Desktop and in the Start menu. To pin it to the taskbar, right-click it in the Start menu.
- The app window and taskbar button show the app icon, which is `UH_Icon.ico` / `UH_Icon.png` in this folder.
- `run_desktop_windows.bat` still works too: it updates the packages and shows a console, which is handy for troubleshooting.

**macOS / Linux:** run `./run_desktop_mac_linux.sh`.

## Build the Android APK (same method as GR Password Vault)
Double-click **`Build Android APK.bat`**. It builds inside WSL (Ubuntu) and saves the result as `Android APK\Utility_Hub_v<version>.apk`, then opens that folder.
- The first build takes about 30–60 minutes because it downloads the Android tools. Later builds take a few minutes.
- Everything shown on screen is also saved to `build_log.txt`.
- The app keeps the package ID of the first "Utility Master" builds, so installing it **updates the existing app** and keeps your favourites and settings.

Optional cloud build: `.github/workflows/build.yml` builds the APK and a Windows app on GitHub Actions.

## App icon standard
The Android launcher icon follows the GR standard. The full logo sits in the visible 72/108 area of the adaptive icon (`src/assets/icon_android.png`), and the background is `#0F2544`. This keeps the letters the same size as in GR Password Vault.

## Project layout
```
pyproject.toml            app name, package ID, icons, splash and dependencies for `flet build`
Build Android APK.bat     one-click APK build (runs build_android.sh in WSL)
src/main.py               app shell: home, search, favourites/recent, share, navigation, settings
src/ui.py                 brand palette and widgets: slider fields, bar and donut charts
src/tools_money.py        Currency, Interest, EMI, SIP, Inflation, GST, Discount
src/tools_more.py         Units, World Clock, Working Days, Percentage, Age & Dates, Bill Split
src/tools_calc.py         Calculator
src/tools_plan.py         Loan Prepayment, RD/PPF/EPF/SSY, Retirement
src/tools_life.py         Unit Price, Electricity, Trip Cost, Timer & Stopwatch, Quick Pickers
src/core/calc.py          all formulas, including the safe calculator engine (pure Python)
src/core/units.py         unit definitions
src/core/data.py          currencies, rates, cities, settings storage
src/assets/icon.png       app icon (tool tiles)
src/assets/icon_android.png   Android launcher icon, sized to the GR standard
src/assets/gr_logo.png    GR logo shown inside the app
src/assets/UH_Icon.ico    window / taskbar icon on Windows
UH_Icon.png / UH_Icon.ico app icon files (the shortcut uses the .ico)
```

*Calculations are for guidance only. Confirm with your bank or advisor before making financial decisions.*

*App icon symbols (calculator, rupee, clock, ruler) are from [Font Awesome Free](https://fontawesome.com), licensed CC BY 4.0.*

## Declaration
This app was specified, reviewed and tested by me. The code was generated with Claude, an AI coding agent, from my requirements, as taught in AICA Level 2. No client data is used; all examples are illustrative.
