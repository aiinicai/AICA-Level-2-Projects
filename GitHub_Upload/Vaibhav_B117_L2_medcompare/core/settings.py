"""Settings stored in %APPDATA%\\MedCompare\\settings.json (defaults ship in data/)."""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict, fields

from . import paths


@dataclass
class Settings:
    confidence_threshold: float = 0.85
    trend_change_threshold_pct: float = 10.0
    severity_mild_pct: float = 10.0
    severity_moderate_pct: float = 25.0
    ocr_dpi: int = 300
    text_page_min_chars: int = 40
    max_trend_charts: int = 12
    cache_results: bool = False
    date_day_first: bool = True
    theme: str = "system"            # system | light | dark

    def severity(self, deviation_pct: float | None) -> str:
        """Descriptive wording only (mild / moderate / marked)."""
        if deviation_pct is None:
            return ""
        if deviation_pct < self.severity_mild_pct:
            return "mild"
        if deviation_pct < self.severity_moderate_pct:
            return "moderate"
        return "marked"


def _settings_file():
    return paths.app_data_dir() / "settings.json"


def load_settings() -> Settings:
    s = Settings()
    default = paths.resource_path("data", "settings.default.json")
    allowed = {f.name for f in fields(Settings)}
    for src in (default, _settings_file()):
        try:
            data = json.loads(src.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for k, v in data.items():
            if k in allowed:
                try:
                    setattr(s, k, type(getattr(s, k))(v))
                except (TypeError, ValueError):
                    pass
    return s


def save_settings(s: Settings) -> None:
    _settings_file().write_text(json.dumps(asdict(s), indent=2), encoding="utf-8")
