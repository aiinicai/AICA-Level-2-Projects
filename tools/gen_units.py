"""Generate data/units.json and data/critical_values.json.  Run: python tools/gen_units.py"""
from __future__ import annotations

import json
from pathlib import Path

# normalised key -> canonical unit.  Keys are lowercase with spaces . ^ * ( ) removed and µ/μ -> u.
ALIASES: dict[str, list[str]] = {
    "g/dL": ["g/dl", "gm/dl", "gms/dl", "gm%", "g%", "gm/100ml", "gram/dl"],
    "g/L": ["g/l", "gm/l"],
    "mg/dL": ["mg/dl", "mg%", "mg/100ml"],
    "mg/L": ["mg/l"],
    "mmol/L": ["mmol/l"],
    "µmol/L": ["umol/l", "micromol/l", "µmol/l"],
    "nmol/L": ["nmol/l"],
    "pmol/L": ["pmol/l"],
    "U/L": ["u/l", "iu/l", "units/l", "u/litre", "iu/litre"],
    "IU/mL": ["iu/ml"],
    "U/mL": ["u/ml"],
    "mIU/mL": ["miu/ml"],
    "µIU/mL": ["uiu/ml", "miu/l", "mu/l", "uu/ml", "µiu/ml", "microiu/ml"],
    "ng/mL": ["ng/ml"],
    "µg/L": ["ug/l", "µg/l", "mcg/l"],
    "ng/L": ["ng/l"],
    "pg/mL": ["pg/ml"],
    "ng/dL": ["ng/dl"],
    "µg/dL": ["ug/dl", "µg/dl", "mcg/dl", "microg/dl", "mcg%"],
    "mEq/L": ["meq/l", "meq/litre"],
    "fL": ["fl"],
    "pg": ["pg"],
    "%": ["%", "percent", "pct"],
    "ratio": ["ratio", "index"],
    "mm/hr": ["mm/hr", "mm/hour", "mm/h", "mm/1sthr", "mm/1sthour", "mm/1sthr", "mmin1sthour", "mm/1hr", "mm/firsthour", "mm/1stho", "mm/1sthou"],
    "sec": ["sec", "secs", "seconds", "second", "s", "sec/s"],
    "min": ["min", "mins", "minutes", "minute"],
    "mmHg": ["mmhg"],
    "mOsm/kg": ["mosm/kg", "mosmol/kg"],
    "mL/min/1.73m²": ["ml/min/1.73m2", "ml/min/1.73sqm", "ml/min/173m2", "ml/min/1.73m", "ml/min/1.73sq.m"],
    "mL/min": ["ml/min"],
    "mL": ["ml", "cc"],
    "mm": ["mm"],
    "L/L": ["l/l"],
    "/hpf": ["/hpf", "/hpf.", "hpf", "cells/hpf", "/hpf-", "/hp", "/hpfield", "/hpfs", "per hpf"],
    "/lpf": ["/lpf", "lpf"],
    "million/mL": ["million/ml", "mill/ml", "millions/ml", "10^6/ml", "106/ml", "x106/ml", "m/ml"],
    "mg/g": ["mg/g", "mg/gcreat", "mg/gm", "mg/gmcreat", "mg/gcr", "mg/gmcr"],
    "mg/24h": ["mg/24h", "mg/24hr", "mg/24hrs", "mg/day", "mg/24hours"],
    "µg/24h": ["ug/24h", "ug/24hr", "µg/24h", "µg/24hr", "ug/day"],
    "ng/mL/hr": ["ng/ml/hr", "ng/ml/h"],
    "U/g Hb": ["u/ghb", "u/gmhb", "iu/ghb", "u/gHb"],
    "GPL": ["gpl", "gpl-u/ml", "gpl u/ml"],
    "MPL": ["mpl", "mpl-u/ml"],
    "mg/g creat": ["mg/gcreatinine"],
    "µg/mL": ["ug/ml", "µg/ml", "mcg/ml"],
    "kU/L": ["ku/l", "kiu/l"],
    # cell counts
    "/cumm": ["/cumm", "/mm3", "cells/cumm", "cells/mm3", "/ul", "cells/ul", "percumm", "percmm", "/cmm", "cells/cmm",
              "/cumm.", "no./cumm", "/cu.mm", "/cumm", "cumm", "mm3", "/mm³", "/µl", "cells/µl", "cells/ul"],
    "10^3/µL": ["103/ul", "x103/ul", "10e3/ul", "x10e3/ul", "k/ul", "thou/mm3", "thou/ul", "thousand/ul", "thousand/cumm",
                "thousands/ul", "103/mm3", "x103/mm3", "109/l", "x109/l", "10e9/l", "x10e9/l", "103/µl", "x103/µl", "10(3)/ul",
                "10³/µl", "x10³/µl", "103/cumm", "x103/cumm", "10^3/cumm", "103/mcl", "1000/cumm", "thou/cumm", "k/µl"],
    "10^6/µL": ["106/ul", "x106/ul", "10e6/ul", "x10e6/ul", "million/ul", "mill/cumm", "mil/cumm", "million/cumm", "millions/cumm",
                "mill/mm3", "m/ul", "million/mm3", "1012/l", "x1012/l", "10e12/l", "x10e12/l", "t/l", "106/mm3", "x106/mm3", "106/cumm",
                "x106/cumm", "10^6/cumm", "10⁶/µl", "x10⁶/µl", "mill/ul", "millions/ul", "mil/ul", "106/mcl"],
    "lakhs/cumm": ["lakhs/cumm", "lakh/cumm", "lac/cumm", "lacs/cumm", "lakhs/mm3", "lakh/mm3", "lakhs/ul", "lakh/ul", "105/ul", "x105/ul",
                   "lakhs/cmm", "lakhs/cu.mm", "lac/mm3", "lacs/mm3", "105/cumm", "10^5/cumm"],
}

# canonical target unit -> {source unit: [factor, offset]}   (std = factor * x + offset)
BY_UNIT = {
    "10^3/µL": {"/cumm": [0.001, 0], "lakhs/cumm": [100, 0]},
    "10^6/µL": {"/cumm": [1e-6, 0]},
    "/cumm": {"10^3/µL": [1000, 0], "lakhs/cumm": [100000, 0]},
    "g/dL": {"g/L": [0.1, 0]},
    "%": {"L/L": [100, 0]},
    "ng/mL": {"µg/L": [1, 0], "µg/mL": [1000, 0]},
    "pg/mL": {"ng/L": [1, 0]},
    "ng/L": {"pg/mL": [1, 0]},
    "mg/L": {"mg/dL": [10, 0]},
    "mmol/L": {"mEq/L": [1, 0]},
    "mEq/L": {"mmol/L": [1, 0]},
    "µIU/mL": {"mIU/mL": [1, 0]},
    "mIU/mL": {"µIU/mL": [1, 0]},
    "U/L": {"IU/L": [1, 0]},
}

GLUCOSE = ["Fasting Glucose", "Post-Prandial Glucose", "Random Glucose", "Glucose", "Estimated Average Glucose",
           "Glucose 1 Hr (OGTT)", "Glucose 2 Hr (OGTT)", "Glucose Fasting (OGTT)", "Glucose (CSF)"]
CHOL = ["Total Cholesterol", "HDL Cholesterol", "LDL Cholesterol", "VLDL Cholesterol", "Non-HDL Cholesterol", "Remnant Cholesterol", "Small Dense LDL"]
BY_PARAM: dict[str, dict[str, list[float]]] = {}
for g in GLUCOSE:
    BY_PARAM[g] = {"mmol/L": [18.016, 0]}
for c in CHOL:
    BY_PARAM[c] = {"mmol/L": [38.67, 0]}
BY_PARAM.update({
    "Triglycerides": {"mmol/L": [88.57, 0]},
    "Creatinine": {"µmol/L": [0.011312, 0]},
    "Urea": {"mmol/L": [6.006, 0]},
    "BUN": {"mmol/L": [2.801, 0]},
    "Uric Acid": {"µmol/L": [0.016812, 0], "mmol/L": [16.812, 0]},
    "Total Bilirubin": {"µmol/L": [0.05848, 0]},
    "Direct Bilirubin": {"µmol/L": [0.05848, 0]},
    "Indirect Bilirubin": {"µmol/L": [0.05848, 0]},
    "Calcium": {"mmol/L": [4.008, 0]},
    "Ionised Calcium": {"mg/dL": [0.2495, 0]},
    "Phosphorus": {"mmol/L": [3.097, 0]},
    "Magnesium": {"mmol/L": [2.431, 0], "mEq/L": [1.2155, 0]},
    "Vitamin D (25-OH)": {"nmol/L": [0.4006, 0], "µg/L": [1, 0]},
    "Vitamin B12": {"pmol/L": [1.355, 0], "ng/L": [1, 0]},
    "Folate": {"nmol/L": [0.4414, 0], "µg/L": [1, 0]},
    "Total T4": {"nmol/L": [0.0777, 0], "ng/dL": [0.1, 0]},
    "Free T4": {"pmol/L": [0.0777, 0]},
    "Total T3": {"nmol/L": [65.1, 0], "ng/mL": [100, 0]},
    "Free T3": {"pmol/L": [0.651, 0], "ng/dL": [10, 0]},
    "Serum Iron": {"µmol/L": [5.587, 0]},
    "TIBC": {"µmol/L": [5.587, 0]},
    "Testosterone": {"nmol/L": [28.84, 0], "ng/mL": [100, 0]},
    "Estradiol": {"pmol/L": [0.2724, 0]},
    "Progesterone": {"nmol/L": [0.3145, 0]},
    "Cortisol": {"nmol/L": [0.03625, 0]},
    "HbA1c": {"mmol/mol": [0.0915, 2.15]},
    "Sodium": {"mmol/L": [1, 0]},
    "Potassium": {"mmol/L": [1, 0]},
    "Chloride": {"mmol/L": [1, 0]},
    "Bicarbonate": {"mmol/L": [1, 0]},
    "CRP": {"mg/dL": [10, 0]},
    "hs-CRP": {"mg/dL": [10, 0]},
    "Lactate": {"mg/dL": [0.111, 0]},
    "Fructosamine": {"mmol/L": [1000, 0]},
})

# PLACEHOLDER critical thresholds, canonical units. A doctor must review before any release.
CRITICAL = {
    "Haemoglobin": [7.0, 20.0, "g/dL"],
    "Platelet Count": [20, 1000, "10^3/µL"],
    "Total Leucocyte Count": [2.0, 30.0, "10^3/µL"],
    "Absolute Neutrophil Count": [0.5, None, "10^3/µL"],
    "Potassium": [2.8, 6.2, "mEq/L"],
    "Sodium": [120, 160, "mEq/L"],
    "Calcium": [6.5, 13.0, "mg/dL"],
    "Magnesium": [1.0, 4.7, "mg/dL"],
    "Phosphorus": [1.0, None, "mg/dL"],
    "Fasting Glucose": [40, 450, "mg/dL"],
    "Random Glucose": [40, 450, "mg/dL"],
    "Post-Prandial Glucose": [40, 450, "mg/dL"],
    "Glucose": [40, 450, "mg/dL"],
    "Creatinine": [None, 10.0, "mg/dL"],
    "Total Bilirubin": [None, 15.0, "mg/dL"],
    "INR": [None, 5.0, "ratio"],
    "Prothrombin Time": [None, 40.0, "sec"],
    "APTT": [None, 100.0, "sec"],
    "Troponin I": [None, 0.5, "ng/mL"],
    "Lactate": [None, 4.0, "mmol/L"],
    "pH (Blood)": [7.2, 7.6, "ratio"],
    "pCO2": [20, 70, "mmHg"],
    "pO2": [40, None, "mmHg"],
    "Triglycerides": [None, 1000, "mg/dL"],
    "Ammonia": [None, 200, "µg/dL"],
    "Total Cholesterol": [None, None, "mg/dL"],
    "Amylase": [None, 1000, "U/L"],
    "Lipase": [None, 1000, "U/L"],
}


def build() -> tuple[dict, dict]:
    aliases: dict[str, str] = {}
    for canon, keys in ALIASES.items():
        for k in keys + [canon]:
            key = k.lower().replace(" ", "").replace(".", "").replace("^", "").replace("*", "").replace("(", "").replace(")", "")
            key = key.replace("µ", "u").replace("μ", "u").replace("³", "3").replace("²", "2").replace("⁶", "6")
            aliases[key] = canon
    units = {"aliases": aliases, "by_unit": BY_UNIT, "by_param": BY_PARAM}
    crit = {
        "PLACEHOLDER_NOTICE": "PLACEHOLDER VALUES. These thresholds are NOT clinically validated. A doctor must review and approve every entry before any release of this software.",
        "placeholder": True,
        "thresholds": {k: {"low": v[0], "high": v[1], "unit": v[2]} for k, v in CRITICAL.items()},
    }
    return units, crit


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "data"
    u, c = build()
    (out / "units.json").write_text(json.dumps(u, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "critical_values.json").write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"unit aliases: {len(u['aliases'])}  param conversions: {len(u['by_param'])}  critical: {len(c['thresholds'])}")

