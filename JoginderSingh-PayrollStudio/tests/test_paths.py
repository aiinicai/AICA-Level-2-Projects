"""User data lives outside the app folder, so the app works from a read-only install."""

from __future__ import annotations

import os
from pathlib import Path

from core import config, paths
from core.models import CleaningRules, MappingTemplate


def test_user_dir_follows_studio_home():
    assert paths.USER_DIR == Path(os.environ["STUDIO_HOME"]).resolve()
    for p in (paths.DATA_DIR, paths.LOG_DIR, paths.TEMPLATES_DIR, paths.RULES_DIR,
              paths.APP_SETTINGS_FILE, paths.SYNONYMS_FILE, paths.DB_FILE, paths.SAMPLE_FILES_DIR):
        assert paths.USER_DIR in p.parents, p
        assert paths.ROOT not in p.parents, p


def test_rules_fall_back_to_shipped_default_then_user_copy_wins():
    user_file = paths.RULES_DIR / "payroll.json"
    if user_file.exists():
        user_file.unlink()
    shipped = config.load_rules("payroll")
    assert shipped.value_maps["STATUS"]["1"] == "Active"
    edited = shipped.model_copy(update={"amount_tolerance": 7.5})
    saved = config.save_rules(edited)
    try:
        assert saved == user_file and paths.ROOT not in saved.parents
        assert config.load_rules("payroll").amount_tolerance == 7.5
        assert CleaningRules.model_validate_json((paths.DEFAULT_RULES_DIR / "payroll.json").read_text(
            encoding="utf-8")).amount_tolerance == 1.0  # shipped file untouched
    finally:
        user_file.unlink()


def test_settings_templates_and_synonyms_saved_in_user_folder():
    config.save_app_settings({"x": 1})
    assert paths.APP_SETTINGS_FILE.exists() and config.load_app_settings() == {"x": 1}
    t = config.save_template(MappingTemplate(name="Path test", profile_name="payroll", fields=[]))
    assert t.parent == paths.TEMPLATES_DIR and "Path_test" in config.list_templates()
    syn = config.load_synonyms()
    config.save_synonyms(syn)
    assert paths.SYNONYMS_FILE.exists() and config.load_synonyms() == {k: sorted(set(v)) for k, v in syn.items()}
    for f in (paths.APP_SETTINGS_FILE, t, paths.SYNONYMS_FILE):
        f.unlink()


def test_ensure_dirs_creates_user_folders():
    paths.ensure_dirs()
    for d in (paths.USER_CONFIG_DIR, paths.TEMPLATES_DIR, paths.RULES_DIR, paths.DATA_DIR, paths.LOG_DIR):
        assert d.is_dir()
