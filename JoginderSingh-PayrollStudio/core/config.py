"""Loading and saving profiles, synonyms, templates and app settings (JSON)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Optional

from pydantic import ValidationError

from core.log import get_logger
from core.models import CleaningRules, MappingTemplate, Profile
from core.paths import (APP_SETTINGS_FILE, DEFAULT_RULES_DIR, DEFAULT_SYNONYMS_FILE, PROFILES_DIR,
                        RULES_DIR, SYNONYMS_FILE, TEMPLATES_DIR, USER_PROFILES_DIR)

log = get_logger("config")


class ConfigError(Exception):
    """Configuration file problem (message is user-facing)."""


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"Configuration file not found: {path.name}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path.name} is not valid JSON (line {exc.lineno}).") from exc


def _safe_name(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_\- ]+", "", name).strip().replace(" ", "_")
    if not s:
        raise ConfigError("Please give a name using letters or numbers.")
    return s


# ------------------------------------------------------------------ synonyms

def load_synonyms(path: Optional[Path] = None) -> dict[str, list[str]]:
    """User-editable synonyms: {field_id: [synonym, ...]} (the user's copy, else the shipped default)."""
    if path is None:
        path = SYNONYMS_FILE if SYNONYMS_FILE.exists() else DEFAULT_SYNONYMS_FILE
    if not path.exists():
        return {}
    data = _read_json(path)
    if not isinstance(data, dict):
        raise ConfigError("synonyms.json must be an object of field id -> list of names.")
    return {str(k): [str(x) for x in v] for k, v in data.items() if isinstance(v, list)}


def save_synonyms(syn: dict[str, list[str]], path: Optional[Path] = None) -> None:
    """Persist the synonym dictionary."""
    clean = {k: sorted({s.strip() for s in v if s.strip()}) for k, v in syn.items()}
    path = path or SYNONYMS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ profiles

def _profile_path(name: str) -> Path:
    user = USER_PROFILES_DIR / f"{name}.json"
    return user if user.exists() else PROFILES_DIR / f"{name}.json"


def list_profiles() -> list[str]:
    """Names of available profiles (shipped and user-saved)."""
    names = {p.stem for p in PROFILES_DIR.glob("*.json")}
    if USER_PROFILES_DIR.is_dir():
        names |= {p.stem for p in USER_PROFILES_DIR.glob("*.json")}
    return sorted(names)


def load_profile(name: str, synonyms: Optional[dict[str, list[str]]] = None) -> Profile:
    """Load a profile and merge the user synonym dictionary into its fields."""
    data = _read_json(_profile_path(name))
    try:
        profile = Profile.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"Profile '{name}' is invalid: {exc.errors()[0]['msg']}") from exc
    syn = load_synonyms() if synonyms is None else synonyms
    if syn:
        merged = profile.model_dump()
        for f in merged["fields"]:
            extra = [s for s in syn.get(f["id"], []) if s not in f["synonyms"]]
            f["synonyms"] = f["synonyms"] + extra
        try:
            profile = Profile.model_validate(merged)
        except ValidationError as exc:
            raise ConfigError(f"synonyms.json conflicts with profile '{name}': {exc.errors()[0]['msg']}") from exc
    return profile


def save_profile(profile: Profile) -> Path:
    """Write a profile JSON file (to the user folder; shipped profiles are never changed)."""
    USER_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    path = USER_PROFILES_DIR / f"{_safe_name(profile.name)}.json"
    path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
    return path


# ----------------------------------------------------------------- templates

def list_templates() -> list[str]:
    """Names of saved mapping templates."""
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(p.stem for p in TEMPLATES_DIR.glob("*.json"))


def save_template(t: MappingTemplate) -> Path:
    """Save a mapping template in the user folder (config/templates)."""
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    path = TEMPLATES_DIR / f"{_safe_name(t.name)}.json"
    path.write_text(t.model_dump_json(indent=2), encoding="utf-8")
    log.info("Saved template %s (%d entries)", path.name, len(t.entries))
    return path


def template_from_json(text: str | bytes) -> MappingTemplate:
    """Parse an imported template file."""
    try:
        return MappingTemplate.model_validate_json(text)
    except ValidationError as exc:
        err = exc.errors()[0]
        raise ConfigError(f"Template file is invalid: {err['msg']} at {err['loc']}") from exc


def load_template(name: str) -> MappingTemplate:
    """Load a saved template by name."""
    return template_from_json((TEMPLATES_DIR / f"{name}.json").read_text(encoding="utf-8"))


# --------------------------------------------------------------- cleaning rules

def load_rules(profile_name: str, default_tolerance: float = 1.0) -> CleaningRules:
    """Cleaning rules for a profile: the user's saved rules, else the shipped default, else built-in defaults."""
    name = f"{_safe_name(profile_name)}.json"
    path = RULES_DIR / name
    if not path.exists():
        path = DEFAULT_RULES_DIR / name
    if not path.exists():
        return CleaningRules(profile_name=profile_name, amount_tolerance=default_tolerance)
    try:
        return CleaningRules.model_validate(_read_json(path))
    except ValidationError as exc:
        raise ConfigError(f"Cleaning rules for '{profile_name}' are invalid: {exc.errors()[0]['msg']}") from exc


def save_rules(rules: CleaningRules) -> Path:
    """Persist cleaning rules."""
    RULES_DIR.mkdir(parents=True, exist_ok=True)
    path = RULES_DIR / f"{_safe_name(rules.profile_name)}.json"
    path.write_text(rules.model_dump_json(indent=2), encoding="utf-8")
    return path


# -------------------------------------------------------------- app settings

def load_app_settings() -> dict[str, Any]:
    """Settings such as the optional password hash."""
    if not APP_SETTINGS_FILE.exists():
        return {}
    try:
        return _read_json(APP_SETTINGS_FILE)
    except ConfigError:
        log.warning("app_settings.json unreadable; using defaults")
        return {}


def save_app_settings(settings: dict[str, Any]) -> None:
    """Persist app settings."""
    APP_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    APP_SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")


def mask_bank_accounts() -> bool:
    """Whether bank account values are masked (last 4 characters kept) in the consolidated data.

    On by default. The *Mask bank account numbers* switch under Security in the sidebar turns it
    off; it takes effect from the next consolidation run.
    """
    return bool(load_app_settings().get("mask_bank_accounts", True))


def set_mask_bank_accounts(on: bool) -> None:
    """Save the masking switch."""
    settings = load_app_settings()
    settings["mask_bank_accounts"] = bool(on)
    save_app_settings(settings)


def hash_password(password: str, salt: str) -> str:
    """PBKDF2-SHA256 hash of a password (hex)."""
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
