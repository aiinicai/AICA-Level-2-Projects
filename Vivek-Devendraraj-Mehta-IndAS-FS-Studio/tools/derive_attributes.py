"""Fills the attributes stored on every mapping row from config/attribute_rules.json (run once after adding rows; values stay editable)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine.coa import suggest_tax_class  # noqa: E402
from engine.config import load_config  # noqa: E402


def main(overwrite=False):
    cfg = load_config()
    rules = json.loads((ROOT / "config" / "attribute_rules.json").read_text())
    lay = cfg["layout"]
    wc = {it["code"] for s in lay["statements"].values() for it in s["items"] if it.get("cf_wc")}
    p = ROOT / "config" / "fs_master.json"
    m = json.loads(p.read_text())
    c = rules["cnc"]
    for x in m["leaves"]:
        lc = x["line_code"]
        def put(k, v):
            if overwrite or not x.get(k):
                x[k] = v
        if lc.startswith("PL_"):
            put("cnc", c["pl"])
        elif lc in c["equity"]:
            put("cnc", "Equity")
        elif any(lc.startswith(q) for q in c["non_current_prefixes"]):
            put("cnc", "Non-current")
        elif any(lc.startswith(q) for q in c["current_prefixes"]):
            put("cnc", "Current")
        else:
            put("cnc", c["other_bs"])
        cs = rules["cf_section"]
        put("cf_section", cs["pl"] if lc.startswith("PL_") else (cs["working_capital"] if lc in wc else cs["by_line"].get(lc, "Operating")))
        put("tax_class", suggest_tax_class(cfg, x["row"] + " " + x.get("keywords", ""), lc) or "Not applicable")
        so = rules["socie"]
        if lc in so["columns_from_rows_of"]:
            put("socie_column", x["row"])
            put("socie_movement", x.get("detail") or "Balance")
        elif lc == so["share_capital_line"]:
            put("socie_column", "Equity share capital")
            put("socie_movement", "Balance")
        elif lc == so["iee_line"]:
            put("socie_column", "Instruments entirely equity in nature")
            put("socie_movement", "Balance")
        else:
            put("socie_column", "Not in SOCIE" if lc.startswith("BS_") else "Through total comprehensive income")
            put("socie_movement", "")
        x["label"] = f"{x['id']} · {x['row']}" + (f" › {x['detail']}" if x.get("detail") else "") + f"  ·  {x['note']}"
    p.write_text(json.dumps(m, indent=1, ensure_ascii=False))
    print(len(m["leaves"]), "rows updated")


if __name__ == "__main__":
    main("--overwrite" in sys.argv)
