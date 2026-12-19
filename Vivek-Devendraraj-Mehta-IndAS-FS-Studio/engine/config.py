"""Loads all configuration files. Nothing is hardcoded in the engine; layouts, texts and rules live in /config."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_config(framework=None):
    settings = _read(CONFIG_DIR / "settings.json")
    frameworks = settings["framework_files"]
    if framework not in frameworks:
        framework = next(iter(frameworks))
    files = frameworks[framework]
    from .utils import GROUPING
    GROUPING["v"] = settings.get("number_grouping", "indian")
    situations = _read(CONFIG_DIR / settings.get("situations_file", "situations.json"))
    schema = _read(CONFIG_DIR / settings["input_schema_file"])
    schema["company_options"]["Starting Situation"] = [x["label"] for x in situations["situations"]]  # one list, kept in situations.json
    return {
        "root": ROOT,
        "situations": situations,
        "framework": framework,
        "settings": settings,
        "layout": _read(CONFIG_DIR / files["layout"]),
        "cashflow": _read(CONFIG_DIR / files["cashflow"]),
        "ratios": _read(CONFIG_DIR / files["ratios"]),
        "schema": schema,
        "texts": _read(CONFIG_DIR / settings["default_texts_file"]),
        "presets": _read(CONFIG_DIR / settings["import_presets_file"]),
        "guide": _read(CONFIG_DIR / settings["guide_file"]),
        "master": _read(CONFIG_DIR / settings["fs_master_file"]),
        "forms": _read(CONFIG_DIR / settings["note_forms_file"]),
        "tb_columns": _read(CONFIG_DIR / settings["tb_columns_file"]),
        "mapping_rules": _read(CONFIG_DIR / settings.get("mapping_rules_file", "mapping_rules.json")),
        "doc_texts": _read(CONFIG_DIR / settings.get("doc_texts_file", "doc_texts.json")),
        "doc_themes": _read(CONFIG_DIR / settings.get("doc_themes_file", "doc_themes.json")),
        "report_set": _read(CONFIG_DIR / settings.get("report_set_file", "report_set.json")),
        "flows": _read(CONFIG_DIR / settings["flows_file"]),
        "reclass": _read(CONFIG_DIR / settings["reclass_rules_file"]),
        "support": _read(CONFIG_DIR / settings.get("support_imports_file", "support_imports.json")),
        "checklist": _read(CONFIG_DIR / settings.get("disclosure_checklist_file", "disclosure_checklist.json")),
    }


def framework_names():
    return list(_read(CONFIG_DIR / "settings.json")["framework_files"].keys())
