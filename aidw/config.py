"""Administrator configuration (config.json) with validation.

The file is written by the installer into the admin-only config folder.
Employees can read it (the agent needs to) but cannot change it.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

DEFAULT_EXCLUDED_PROCESSES = [
    "keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe",
    "lastpass.exe", "dashlane.exe",
]

# Windows whose title matches any of these are treated as private:
# the time is recorded, the title/screen content is not.
DEFAULT_EXCLUDED_TITLE_PATTERNS = [
    r"(?i)pass(word|code)",
    r"(?i)\botp\b",
    r"(?i)credential",
    r"(?i)incognito",
    r"(?i)inprivate",
    r"(?i)private browsing",
]

DEFAULT_NOTICE = (
    "This computer is monitored by AI Digital Workforce, as set out in the "
    "company's monitoring policy. Screenshots and application activity are "
    "recorded. Passwords and excluded applications are never captured. "
    "Contact your administrator for details."
)


class ConfigError(ValueError):
    """Raised when config.json is missing required sanity or has bad values."""


@dataclass
class Config:
    screenshot_interval_sec: int = 30
    screenshot_on_app_switch: bool = True
    screenshot_on_click: bool = False
    event_screenshot_min_gap_sec: float = 5.0
    event_screenshot_delay_sec: float = 1.0
    jpeg_quality: int = 60
    max_screenshot_width: int = 1920
    idle_threshold_sec: int = 120
    heartbeat_sec: int = 15
    key_summary_sec: int = 10
    time_gap_threshold_sec: int = 30
    mask_titles: bool = True
    capture_ui_elements: bool = True
    excluded_processes: list[str] = field(
        default_factory=lambda: list(DEFAULT_EXCLUDED_PROCESSES))
    excluded_title_patterns: list[str] = field(
        default_factory=lambda: list(DEFAULT_EXCLUDED_TITLE_PATTERNS))
    screenshot_retention_days: int = 30
    event_retention_days: int = 180
    show_notice_on_start: bool = True
    notice_text: str = DEFAULT_NOTICE
    excluded_domains: list[str] = field(default_factory=list)
    ocr_enabled: bool = True
    store_ocr_terms: bool = True
    domain_check_sec: float = 3.0
    discovery_resume_gap_min: int = 30
    discovery_link_switches: int = 3
    discovery_min_instance_sec: int = 30
    screen_labels_enabled: bool = True
    actions_enabled: bool = True
    learn_min_runs: int = 3
    learn_min_share: float = 0.6
    screen_sample_sec: float = 10.0
    screens_run_gap_sec: int = 120
    screens_nav_max_sec: int = 15
    screens_new_group_sec: int = 45
    screens_state_sim: float = 0.45
    screens_match_sim: float = 0.5
    screens_min_samples: int = 2
    automation_max_rows: int = 200
    automation_step_delay_sec: float = 0.5
    automation_step_timeout_sec: int = 15
    automation_max_minutes: int = 60
    automation_stop_hotkey: str = "<ctrl>+<alt>+q"
    perf_benchmark_days: int = 90
    perf_min_runs: int = 3
    perf_min_peer_employees: int = 2
    perf_min_peer_runs: int = 6
    perf_similar_band: float = 0.15
    perf_pause_margin: float = 0.10
    watchdog_stale_sec: int = 60
    agent_launch_cooldown_sec: int = 60

    # ------------------------------------------------------------------
    def validate(self) -> list[str]:
        errors: list[str] = []

        def rng(name: str, lo: float, hi: float) -> None:
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                errors.append(f"{name} must be a number")
            elif not lo <= v <= hi:
                errors.append(f"{name} must be between {lo} and {hi} (got {v})")

        rng("screenshot_interval_sec", 5, 3600)
        rng("event_screenshot_min_gap_sec", 1, 600)
        rng("event_screenshot_delay_sec", 0, 30)
        rng("jpeg_quality", 20, 95)
        rng("max_screenshot_width", 640, 7680)
        rng("idle_threshold_sec", 30, 3600)
        rng("heartbeat_sec", 5, 300)
        rng("key_summary_sec", 2, 300)
        rng("time_gap_threshold_sec", 10, 3600)
        rng("screenshot_retention_days", 1, 3650)
        rng("event_retention_days", 1, 3650)
        rng("watchdog_stale_sec", 20, 3600)
        rng("domain_check_sec", 1, 60)
        rng("discovery_resume_gap_min", 1, 480)
        rng("discovery_link_switches", 2, 50)
        rng("discovery_min_instance_sec", 0, 3600)
        rng("screen_sample_sec", 3, 120)
        rng("learn_min_runs", 2, 50)
        rng("learn_min_share", 0.3, 1.0)
        rng("screens_run_gap_sec", 20, 3600)
        rng("screens_nav_max_sec", 0, 120)
        rng("screens_new_group_sec", 0, 900)
        rng("screens_state_sim", 0.1, 0.95)
        rng("screens_match_sim", 0.1, 0.95)
        rng("screens_min_samples", 1, 50)
        rng("automation_max_rows", 1, 5000)
        rng("automation_step_delay_sec", 0.1, 10)
        rng("automation_step_timeout_sec", 3, 120)
        rng("automation_max_minutes", 1, 480)
        rng("perf_benchmark_days", 14, 730)
        rng("perf_min_runs", 2, 50)
        rng("perf_min_peer_employees", 1, 50)
        rng("perf_min_peer_runs", 2, 500)
        rng("perf_similar_band", 0.05, 0.5)
        rng("perf_pause_margin", 0.02, 0.5)
        rng("agent_launch_cooldown_sec", 10, 3600)

        for name in ("screenshot_on_app_switch", "screenshot_on_click",
                     "mask_titles", "capture_ui_elements", "show_notice_on_start",
                     "ocr_enabled", "store_ocr_terms", "screen_labels_enabled", "actions_enabled"):
            if not isinstance(getattr(self, name), bool):
                errors.append(f"{name} must be true or false")

        if not isinstance(self.excluded_processes, list) or not all(
                isinstance(x, str) and x.strip() for x in self.excluded_processes):
            errors.append("excluded_processes must be a list of process names")
        if not isinstance(self.excluded_title_patterns, list):
            errors.append("excluded_title_patterns must be a list of regex strings")
        else:
            for pat in self.excluded_title_patterns:
                try:
                    re.compile(pat)
                except (re.error, TypeError) as exc:
                    errors.append(f"excluded_title_patterns: bad regex {pat!r}: {exc}")
        if not isinstance(self.excluded_domains, list) or not all(
                isinstance(x, str) and x.strip() for x in self.excluded_domains):
            errors.append("excluded_domains must be a list of domain names")
        if not isinstance(self.notice_text, str):
            errors.append("notice_text must be text")
        return errors

    def hash(self) -> str:
        blob = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, ensure_ascii=False)

    # ------------------------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Config":
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            log.warning("Ignoring unknown config keys: %s", ", ".join(unknown))
        cfg = cls(**{k: v for k, v in data.items() if k in known})
        errors = cfg.validate()
        if errors:
            raise ConfigError("Invalid configuration:\n  - " + "\n  - ".join(errors))
        return cfg

    @classmethod
    def load(cls, path: Path) -> "Config":
        """Load config.json; if the file does not exist, use safe defaults."""
        path = Path(path)
        if not path.exists():
            log.warning("Config file %s not found; using defaults", path)
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise ConfigError(f"{path} is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ConfigError(f"{path} must contain a JSON object")
        return cls.from_dict(data)

    @classmethod
    def write_default(cls, path: Path, overwrite: bool = False) -> bool:
        """Write default config. Returns True if a file was written."""
        path = Path(path)
        if path.exists() and not overwrite:
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(cls().to_json(), encoding="utf-8")
        return True
