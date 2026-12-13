"""Static data, exchange-rate fetching and settings storage."""
from __future__ import annotations

import json
import os
import ssl
import time
import urllib.request
from pathlib import Path

# ---------------------------------------------------------------- storage

def storage_dir() -> Path:
    d = os.getenv("FLET_APP_STORAGE_DATA") or os.path.join(Path.home(), ".utility_master")  # kept from v1.0 so settings carry over
    p = Path(d)
    p.mkdir(parents=True, exist_ok=True)
    return p


class Settings:
    DEFAULTS = {
        "theme": "dark",
        "indian_format": True,
        "cur_from": "USD",
        "cur_to": "INR",
        "show_all_currencies": False,
        "clock_24h": False,
        "clock_cities": ["New Delhi", "London", "New York", "Dubai", "Singapore", "Tokyo"],
    }

    def __init__(self):
        self.path = storage_dir() / "settings.json"
        self.data = dict(self.DEFAULTS)
        try:
            self.data.update(json.loads(self.path.read_text("utf-8")))
        except Exception:
            pass

    def get(self, k):
        return self.data.get(k, self.DEFAULTS.get(k))

    def set(self, k, v):
        self.data[k] = v
        try:
            self.path.write_text(json.dumps(self.data, indent=1), "utf-8")
        except Exception:
            pass

# ---------------------------------------------------------------- currencies

# INR + 20 major world currencies
CURRENCIES = {
    "INR": ("Indian Rupee", "🇮🇳", "₹"),
    "USD": ("US Dollar", "🇺🇸", "$"),
    "EUR": ("Euro", "🇪🇺", "€"),
    "GBP": ("British Pound", "🇬🇧", "£"),
    "JPY": ("Japanese Yen", "🇯🇵", "¥"),
    "CNY": ("Chinese Yuan", "🇨🇳", "¥"),
    "AUD": ("Australian Dollar", "🇦🇺", "A$"),
    "CAD": ("Canadian Dollar", "🇨🇦", "C$"),
    "CHF": ("Swiss Franc", "🇨🇭", "Fr"),
    "HKD": ("Hong Kong Dollar", "🇭🇰", "HK$"),
    "SGD": ("Singapore Dollar", "🇸🇬", "S$"),
    "AED": ("UAE Dirham", "🇦🇪", "Dh"),
    "SAR": ("Saudi Riyal", "🇸🇦", "SR"),
    "SEK": ("Swedish Krona", "🇸🇪", "kr"),
    "NOK": ("Norwegian Krone", "🇳🇴", "kr"),
    "NZD": ("New Zealand Dollar", "🇳🇿", "NZ$"),
    "KRW": ("South Korean Won", "🇰🇷", "₩"),
    "MXN": ("Mexican Peso", "🇲🇽", "Mex$"),
    "ZAR": ("South African Rand", "🇿🇦", "R"),
    "BRL": ("Brazilian Real", "🇧🇷", "R$"),
    "THB": ("Thai Baht", "🇹🇭", "B"),
}

# Offline fallback only (approximate, per 1 USD). Replaced by live rates whenever online.
FALLBACK_RATES = {
    "USD": 1.0, "INR": 88.5, "EUR": 0.86, "GBP": 0.75, "JPY": 150.0, "CNY": 7.15,
    "AUD": 1.52, "CAD": 1.38, "CHF": 0.80, "HKD": 7.78, "SGD": 1.29, "AED": 3.6725,
    "SAR": 3.75, "SEK": 9.4, "NOK": 10.1, "NZD": 1.72, "KRW": 1390.0, "MXN": 18.4,
    "ZAR": 17.4, "BRL": 5.35, "THB": 32.4,
}

RATE_SOURCES = [
    # (display name, url, parser)
    ("ExchangeRate-API", "https://open.er-api.com/v6/latest/USD",
     lambda j: (j["rates"], j.get("time_last_update_utc", "")) if j.get("result") == "success" else None),
    ("Fawaz Ahmed currency-api (jsDelivr)",
     "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json",
     lambda j: ({k.upper(): v for k, v in j["usd"].items() if isinstance(v, (int, float))}, j.get("date", ""))),
    ("Frankfurter (European Central Bank)", "https://api.frankfurter.app/latest?from=USD",
     lambda j: ({**j["rates"], "USD": 1.0}, j.get("date", ""))),
]


def _ssl_context():
    try:
        import certifi  # bundled in the APK so HTTPS works on Android
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _get_json(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "UtilityHub/1.1"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as r:
        return json.loads(r.read().decode("utf-8"))


class Rates:
    """Holds USD-based rates. status: 'live' | 'cached' | 'offline'."""

    def __init__(self):
        self.cache_path = storage_dir() / "rates_cache.json"
        self.rates = dict(FALLBACK_RATES)
        self.source = "Built-in approximate rates"
        self.as_of = ""
        self.fetched_at = 0.0
        self.status = "offline"
        try:
            c = json.loads(self.cache_path.read_text("utf-8"))
            self.rates.update(c["rates"])
            self.source, self.as_of, self.fetched_at = c["source"], c["as_of"], c["fetched_at"]
            self.status = "cached"
        except Exception:
            pass

    def refresh(self) -> bool:
        """Try each source in order; return True if live rates were fetched."""
        errors = []
        for name, url, parse in RATE_SOURCES:
            try:
                res = parse(_get_json(url))
                if not res:
                    raise ValueError("bad response")
                rates, as_of = res
                if "INR" not in rates or "EUR" not in rates:
                    raise ValueError("missing currencies")
                self.rates = {k: float(v) for k, v in rates.items() if v}
                self.rates["USD"] = 1.0
                self.source, self.as_of = name, str(as_of)
                self.fetched_at = time.time()
                self.status = "live"
                try:
                    self.cache_path.write_text(json.dumps({
                        "rates": self.rates, "source": self.source,
                        "as_of": self.as_of, "fetched_at": self.fetched_at}), "utf-8")
                except Exception:
                    pass
                return True
            except Exception as e:  # try next source
                errors.append(f"{name}: {e}")
        self.last_errors = errors
        return False

    def convert(self, amount, src, dst):
        return amount * self.rates[dst] / self.rates[src]

    def available(self, show_all=False):
        if not show_all:
            return [c for c in CURRENCIES if c in self.rates]
        extra = sorted(c for c in self.rates if c not in CURRENCIES and len(c) == 3)
        return [c for c in CURRENCIES if c in self.rates] + extra

# ---------------------------------------------------------------- world clock

CITIES = {
    "New Delhi": ("Asia/Kolkata", "India"),
    "Mumbai": ("Asia/Kolkata", "India"),
    "Bengaluru": ("Asia/Kolkata", "India"),
    "London": ("Europe/London", "United Kingdom"),
    "New York": ("America/New_York", "USA"),
    "Los Angeles": ("America/Los_Angeles", "USA"),
    "Chicago": ("America/Chicago", "USA"),
    "Denver": ("America/Denver", "USA"),
    "Toronto": ("America/Toronto", "Canada"),
    "Vancouver": ("America/Vancouver", "Canada"),
    "Dubai": ("Asia/Dubai", "UAE"),
    "Abu Dhabi": ("Asia/Dubai", "UAE"),
    "Riyadh": ("Asia/Riyadh", "Saudi Arabia"),
    "Doha": ("Asia/Qatar", "Qatar"),
    "Kuwait City": ("Asia/Kuwait", "Kuwait"),
    "Muscat": ("Asia/Muscat", "Oman"),
    "Singapore": ("Asia/Singapore", "Singapore"),
    "Kuala Lumpur": ("Asia/Kuala_Lumpur", "Malaysia"),
    "Bangkok": ("Asia/Bangkok", "Thailand"),
    "Jakarta": ("Asia/Jakarta", "Indonesia"),
    "Hong Kong": ("Asia/Hong_Kong", "China"),
    "Shanghai / Beijing": ("Asia/Shanghai", "China"),
    "Tokyo": ("Asia/Tokyo", "Japan"),
    "Seoul": ("Asia/Seoul", "South Korea"),
    "Manila": ("Asia/Manila", "Philippines"),
    "Dhaka": ("Asia/Dhaka", "Bangladesh"),
    "Kathmandu": ("Asia/Kathmandu", "Nepal"),
    "Colombo": ("Asia/Colombo", "Sri Lanka"),
    "Karachi": ("Asia/Karachi", "Pakistan"),
    "Kabul": ("Asia/Kabul", "Afghanistan"),
    "Tehran": ("Asia/Tehran", "Iran"),
    "Istanbul": ("Europe/Istanbul", "Türkiye"),
    "Moscow": ("Europe/Moscow", "Russia"),
    "Paris": ("Europe/Paris", "France"),
    "Berlin / Frankfurt": ("Europe/Berlin", "Germany"),
    "Amsterdam": ("Europe/Amsterdam", "Netherlands"),
    "Zurich": ("Europe/Zurich", "Switzerland"),
    "Madrid": ("Europe/Madrid", "Spain"),
    "Rome": ("Europe/Rome", "Italy"),
    "Dublin": ("Europe/Dublin", "Ireland"),
    "Stockholm": ("Europe/Stockholm", "Sweden"),
    "Cairo": ("Africa/Cairo", "Egypt"),
    "Nairobi": ("Africa/Nairobi", "Kenya"),
    "Lagos": ("Africa/Lagos", "Nigeria"),
    "Johannesburg": ("Africa/Johannesburg", "South Africa"),
    "São Paulo": ("America/Sao_Paulo", "Brazil"),
    "Mexico City": ("America/Mexico_City", "Mexico"),
    "Buenos Aires": ("America/Argentina/Buenos_Aires", "Argentina"),
    "Sydney": ("Australia/Sydney", "Australia"),
    "Melbourne": ("Australia/Melbourne", "Australia"),
    "Perth": ("Australia/Perth", "Australia"),
    "Auckland": ("Pacific/Auckland", "New Zealand"),
    "Honolulu": ("Pacific/Honolulu", "USA"),
    "UTC / GMT": ("UTC", "Coordinated Universal Time"),
}
