"""Builds AuditPrism AI as ONE self-contained offline HTML file: build/AuditPrism_AI.html

Before building, it checks the source:
  1. every SIA / QSIA number cited is one of the 20 standards in the ICAI Compendium, February 2026;
  2. no Standard on Auditing (SA) is cited - the tool is internal audit only;
  3. no forensic or conclusive wording is used outside the boundary statement;
  4. no test, report or note cites a standard that the tool marks as not addressed.
The build stops if any check fails.
"""
import datetime, json, os, re, sys
H = os.path.dirname(os.path.abspath(__file__))
rd = lambda p: open(os.path.join(H, p), encoding="utf-8").read()

SRC = ["src/index.html", "src/app.js", "src/stage2.js", "src/stage2_ui.js", "src/stage3.js", "src/stage3_ui.js", "src/stage4.js",
       "src/stage5.js", "src/stage6.js", "src/stage7.js", "src/standards.js", "src/letter.js", "src/stage8.js", "src/expert.js", "src/milestones.js", "src/ml.js", "src/team.js", "src/followup.js", "config/documents.json", "config/fields.json", "config/thresholds.json"]
ALLOWED = {"QSIA 1", "QSIA 2"} | {f"SIA {n}" for n in (110, 120, 130, 140, 150, 160, 210, 220, 230, 240, 250, 260, 270, 280, 290, 310, 320, 330)}
BANNED = [r"ghost vendor", r"ghost account", r"fraudster", r"forensic investigation", r"fraud (?:was )?(?:found|detected|proved|committed)", r"committed fraud", r"\bstatutory audit\b"]

problems = []
for p in SRC:
    for i, line in enumerate(rd(p).splitlines(), 1):
        for m in re.finditer(r"\b(Q?SIA) (\d+)\b", line):
            if f"{m.group(1)} {m.group(2)}" not in ALLOWED:
                problems.append(f"{p}:{i}: {m.group(0)} is not in the February 2026 compendium")
        for m in re.finditer(r"(?<![QI])\bSAs?\s?\d{3}\b", line):
            problems.append(f"{p}:{i}: Standard on Auditing cited ({m.group(0)}); the tool is internal audit only")
        if "// BOUNDARY" in line or "SIA 280 para 1.3" in line:
            continue
        for b in BANNED:
            if re.search(b, line, re.I):
                problems.append(f"{p}:{i}: banned wording '{b}'")
# 4. a standard the tool does not address may be named only in the standards table and the statements explaining why
NOT_ADDRESSED = re.findall(r'id: "(Q?SIA \d+)", title: "[^"]*", support: null', rd("src/standards.js"))
for p in SRC:
    for i, line in enumerate(rd(p).splitlines(), 1):
        if p == "src/standards.js" and ("support: null" in line or "CONTROLS_TEXT" in line or line.lstrip().startswith("//")):
            continue
        for sid in NOT_ADDRESSED:
            if re.search(re.escape(sid) + r"\b", line):
                problems.append(f"{p}:{i}: cites {sid}, which the tool does not address")
if problems:
    print("BUILD STOPPED - standards / wording check failed:")
    print("\n".join(problems[:60]))
    sys.exit(1)
print("Standards and wording check passed.")

val_path = os.path.join(H, "tests", "validation.json")
validation = rd("tests/validation.json") if os.path.exists(val_path) else "null"
build_info = f"built {datetime.date.today().isoformat()}"

html = rd("src/index.html")
libs = ["lib/xlsx.full.min.js", "lib/jszip.min.js", "lib/pdf.min.js", "lib/pdf.worker.min.js", "lib/jspdf.umd.min.js", "lib/jspdf.plugin.autotable.min.js"]
lib_tags = "\n".join(f"<script>/* {os.path.basename(l)} */\n{rd(l).replace('</script', '<\\/script')}\n</script>" for l in libs)
cfg = json.loads(rd("config/documents.json"))
html = (html.replace("/*STYLE*/", rd("src/style.css"))
            .replace("<!--LIBS-->", lib_tags)
            .replace("/*CONFIG*/", "window.AP_DEFAULT_CONFIG = " + json.dumps(cfg, ensure_ascii=False) + ";")
            .replace("/*APP*/", rd("src/app.js").replace("</script", "<\\/script"))
            .replace("/*STAGE2*/", "window.AP_FIELDS = " + json.dumps(json.loads(rd("config/fields.json")), ensure_ascii=False) + ";\n" + rd("src/stage2.js"))
            .replace("/*STAGE2UI*/", rd("src/stage2_ui.js"))
            .replace("/*STAGE3*/", "window.AP_THRESHOLDS = " + json.dumps(json.loads(rd("config/thresholds.json")), ensure_ascii=False) + ";\n" + rd("src/stage3.js"))
            .replace("/*STAGE3UI*/", rd("src/stage3_ui.js"))
            .replace("/*STAGE4*/", rd("src/stage4.js"))
            .replace("/*STAGE5*/", rd("src/stage5.js"))
            .replace("/*STAGE6*/", rd("src/stage6.js"))
            .replace("/*STAGE7*/", rd("src/stage7.js"))
            .replace("/*STANDARDS*/", f"const BUILD_INFO = {json.dumps(build_info)};\n" + rd("src/standards.js").replace("/*VALIDATION*/null", validation.strip()))
            .replace("/*LETTER*/", rd("src/letter.js"))
            .replace("/*STAGE8*/", rd("src/stage8.js"))
            .replace("/*EXPERT*/", rd("src/expert.js"))
            .replace("/*MILESTONES*/", rd("src/milestones.js"))
            .replace("/*ML*/", rd("src/ml.js"))
            .replace("/*TEAM*/", rd("src/team.js"))
            .replace("/*FOLLOWUP*/", rd("src/followup.js")))
os.makedirs(os.path.join(H, "build"), exist_ok=True)
out = os.path.join(H, "build", "AuditPrism_AI.html")
open(out, "w", encoding="utf-8").write(html)
print(out, round(os.path.getsize(out) / 1e6, 2), "MB", "(validation bundled)" if validation != "null" else "(no validation file)")
