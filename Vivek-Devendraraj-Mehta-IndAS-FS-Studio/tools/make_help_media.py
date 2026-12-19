"""Developer tool: makes the help pictures and videos (config/help/media) from the demo company, so they always match the
current screens. Start the app on an EMPTY data folder first (python ui/main.py --headless), then run this.
Needs playwright (+ chromium) and ffmpeg. Videos: 1366x768, a moving pointer with highlights, captions and spoken narration, H.264 MP4.
Narration (optional, developer PC only - the app never needs it): pip install kokoro-onnx soundfile, and put kokoro.onnx + voices.bin
(model files from the kokoro-onnx GitHub releases) in KOKORO_DIR. Without them the videos have captions only."""
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "sample_data" / "Test kit - Bharat Steelworks Limited (comprehensive)"
MEDIA = ROOT / "config" / "help" / "media"
B = "http://127.0.0.1:" + (ROOT / "data" / "app.lock").read_text().strip()
VIEW = {"width": 1366, "height": 768}
TMP = Path("/tmp/help_video")
CAP_JS = """t => { let c = document.getElementById('fs-cap');
 if (!c) { c = document.createElement('div'); c.id = 'fs-cap'; document.body.appendChild(c);
   c.style.cssText = 'position:fixed;left:50%;bottom:26px;transform:translateX(-50%);z-index:99999;background:rgba(11,31,58,.92);color:#fff;' +
   'font:600 17px Segoe UI,system-ui,sans-serif;padding:10px 20px;border-radius:12px;max-width:80%;text-align:center;box-shadow:0 6px 20px rgba(0,0,0,.25)'; }
 c.textContent = t; }"""
# a visible mouse pointer that glides to each control, a spotlight on the control, and a ripple on each click
FX_JS = """([op, x, y, w, h]) => {
 const mk = (id, css, html) => { let e = document.getElementById(id); if (!e) { e = document.createElement('div'); e.id = id;
   e.style.cssText = css; if (html) e.innerHTML = html; document.body.appendChild(e); } return e; };
 const cur = mk('fs-cur', 'position:fixed;left:683px;top:420px;width:26px;height:26px;z-index:100001;pointer-events:none;' +
   'transition:left .75s cubic-bezier(.4,0,.2,1),top .75s cubic-bezier(.4,0,.2,1);filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))',
   '<svg viewBox="0 0 24 24" width="26" height="26"><path d="M3 2l7 19 2.6-7.4L20 11z" fill="#fff" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></svg>');
 const spot = mk('fs-spot', 'position:fixed;z-index:100000;pointer-events:none;border:3px solid #F59E0B;border-radius:10px;opacity:0;' +
   'box-shadow:0 0 0 9999px rgba(15,23,42,.28);transition:all .45s ease');
 if (op === 'move') { cur.style.left = x + 'px'; cur.style.top = y + 'px'; }
 if (op === 'spot') { Object.assign(spot.style, {left: (x - 6) + 'px', top: (y - 6) + 'px', width: (w + 12) + 'px', height: (h + 12) + 'px', opacity: 1}); }
 if (op === 'unspot') { spot.style.opacity = 0; }
 if (op === 'click') { const r = document.createElement('div');
   r.style.cssText = 'position:fixed;z-index:100002;pointer-events:none;border-radius:50%;border:3px solid #F59E0B;width:10px;height:10px;' +
     'left:' + (x - 5) + 'px;top:' + (y - 5) + 'px;transition:all .55s ease-out;opacity:1';
   document.body.appendChild(r); requestAnimationFrame(() => Object.assign(r.style, {left: (x - 28) + 'px', top: (y - 28) + 'px', width: '56px', height: '56px', opacity: 0}));
   setTimeout(() => r.remove(), 700); } }"""


def fx(pg, op, x=0, y=0, w=0, h=0):
    pg.evaluate(FX_JS, [op, x, y, w, h])


def _aim(pg, loc, spot=True):
    loc = loc.filter(visible=True).first
    loc.scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    bx = loc.bounding_box()
    x, y = bx["x"] + min(bx["width"] / 2, 60), bx["y"] + bx["height"] / 2
    fx(pg, "move", x, y)
    pg.wait_for_timeout(850)
    if spot:
        fx(pg, "spot", bx["x"], bx["y"], bx["width"], bx["height"])
        pg.wait_for_timeout(500)
    return loc, x, y


def C(pg, loc, wait=1200):
    """Glide the pointer to a control, highlight it, click it."""
    loc, x, y = _aim(pg, loc)
    fx(pg, "click", x, y)
    pg.wait_for_timeout(250)
    fx(pg, "unspot")
    loc.click()
    pg.wait_for_timeout(wait)


def H(pg, loc, wait=900):
    """Point at a control and highlight it (no click)."""
    loc, _, _ = _aim(pg, loc)
    loc.hover()
    pg.wait_for_timeout(wait)


def T(pg, loc, text, wait=900):
    """Click into a box and type, letter by letter."""
    C(pg, loc, 300)
    pg.keyboard.type(text, delay=70)
    pg.wait_for_timeout(wait)


def tab(pg, name):
    C(pg, pg.get_by_role("tab", name=name))


def btn(pg, name, wait=1200):
    C(pg, pg.get_by_role("button", name=name), wait)


def cap(pg, text, wait=2600):
    pg.evaluate(CAP_JS, text)
    pg.wait_for_timeout(wait)


def go(pg, url, wait=2600):
    pg.goto(B + url)
    pg.wait_for_timeout(wait)


def esc(pg):
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(500)


G = lambda pg, t: pg.get_by_text(t, exact=False)  # noqa: E731
R_ = lambda pg, role, n: pg.get_by_role(role, name=n)  # noqa: E731

# each step: (page to open or None, caption on screen, action or None, narration or None = the caption)
SCRIPTS = {
    "home": [("/home", "Home: key figures, progress and what is left to do",
              None, "This is Home. At the top are the key figures, and below, the progress of each step."),
             (None, "Each to-do item opens the screen where you fix it", lambda pg: H(pg, R_(pg, "button", "Open")),
              "The to-do list shows only what still needs you. Each item has an Open button that takes you straight to the fix."),
             (None, "'Next' always opens the next step that needs you", lambda pg: H(pg, pg.locator("header button", has_text="Next")),
              "The Next button at the top always opens the next step that needs your attention."),
             (None, "The menu ⋯ has Appearance, Help, shortcuts and Close company", lambda pg: C(pg, pg.locator("header button").last),
              "The three-dot menu holds Appearance, Help and self-test, keyboard shortcuts, and Close company."),
             (None, "Close company: back to the start screen, the app stays open", lambda pg: (esc(pg), H(pg, R_(pg, "button", "Close company"))),
              "Close company returns you to the start screen without closing the app.")],
    "company": [("/company", "Company details: name, CIN, reporting unit, dates, auditor", None,
                 "Company and people holds the company master. Every field saves when you leave it."),
                (None, "Starting situation: new company, first time in this app, or next year", lambda pg: H(pg, pg.get_by_label("Starting Situation")),
                 "The starting situation tells the app whether this is a new company, a company new to the app, or the next year of a company already here."),
                (None, "Reporting unit and decimals drive every figure", lambda pg: H(pg, pg.get_by_label("Reporting Unit")),
                 "The reporting unit and decimals control every figure in the statements and in Excel."),
                (None, "People & signatories: who signs the statements and the Board's Report", lambda pg: tab(pg, "People & signatories"),
                 "People and signatories lists the directors, company secretary and others who sign.")],
    "import": [("/import", "Import data: one master Excel template, or the trial balance from your ERP", None,
                "Import data. You can bring in everything through one Excel template, or the trial balance straight from your E R P."),
               (None, "To update figures: download the template pre-filled with this year", lambda pg: C(pg, G(pg, "Pre-filled with this year")),
                "To update your figures, choose pre-filled. The template comes with this year's numbers."),
               (None, "Each sheet has a 'How to update this sheet' box; change only the yellow cells", lambda pg: H(pg, R_(pg, "button", "Download template")),
                "Download it. Every sheet has a box on the right explaining how to update it. Change only the yellow cells."),
               (None, "Upload it back: every changed value is listed before → after", lambda pg: H(pg, pg.locator(".q-uploader").first),
                "Upload it here. Every value that will change is listed before and after, and nothing changes until you accept."),
               (None, "ERP file: drop any SAP, Tally, Excel or CSV export", lambda pg: tab(pg, "Trial balance from ERP file"),
                "For a trial balance from your E R P, drop the file here."),
               (None, "Every column is recognised - opening, debits, credits, closing, both years",
                lambda pg: (pg.locator("input[type=file]").last.set_input_files(str(KIT / "3 TB FY2025-26 (current year).xlsx")), pg.wait_for_timeout(3500)),
                "The app recognises each column: opening, period debits and credits, and closing, for both years."),
               (None, "Check: totals, arithmetic and issues before anything is imported", lambda pg: btn(pg, "Check", 2500),
                "Check shows the totals, the arithmetic and any issues, before anything is imported.")],
    "tb": [("/tb", "Trial balance: both years, every arithmetic and continuity check", None,
            "The trial balance screen shows both years, with every arithmetic and continuity check."),
           (None, "Filters: with issues, not mapped, presentation GLs", lambda pg: C(pg, R_(pg, "button", "Not mapped")),
            "Use the filters to see only GLs with issues, not yet mapped, or used for presentation."),
           (None, "'+ where it flows': statement, note, row, schedule and cash flow", lambda pg: (C(pg, R_(pg, "button", "All GLs")), C(pg, G(pg, "+ where it flows"))),
            "Where it flows adds the statement, note, row, schedule and cash flow line for every GL.")],
    "pycheck": [("/pycheck", "Previous-year check: comparatives against last year's reported figures", None,
                 "The previous-year check compares this year's comparatives with last year's reported figures."),
                (None, "Run the check, then decide each difference", lambda pg: H(pg, R_(pg, "button", "Run the check")),
                 "Run the check, and decide for each difference whether to keep the app's figure or last year's.")],
    "map": [("/map", "Map TB: every GL to one row of the master", None, "Map T B links every GL to one row of the universal financial statement master."),
            (None, "Run auto-mapping: saved mapping, your rules, keywords, similar names", lambda pg: H(pg, R_(pg, "button", "Run auto-mapping")),
             "Auto-mapping uses your saved mapping, your rules, keywords and similar names."),
            (None, "Search the master by any word", lambda pg: T(pg, pg.get_by_label("Type a word: gratuity, GST, debenture..."), "gratuity", 1500),
             "Search the master by any word. Each row shows what goes there and where it flows."),
            (None, "Tick GLs and make a rule from them", lambda pg: (esc(pg), H(pg, R_(pg, "button", "Make a rule from ticked GLs"))),
             "Tick some GLs and make a rule from them, so the app learns your mapping.")],
    "adjustments": [("/adjustments", "Adjustments: audit, reclassification, management and previous-year entries", None,
                     "Adjustments holds audit, reclassification, management and previous-year entries."),
                    (None, "New entry: lines must balance before saving", lambda pg: btn(pg, "New entry", 1500),
                     "A new entry opens a journal. Its lines must balance before it can be saved."),
                    (None, "Split a GL and presentation GLs", lambda pg: (esc(pg), tab(pg, "Split & presentation")),
                     "Split and presentation lets one GL appear on more than one line."),
                    (None, "TB trail: from the ERP balance to the final figure", lambda pg: tab(pg, "TB trail"),
                     "The T B trail shows every GL from the E R P balance to the final figure.")],
    "checklist": [("/checklist", "Checklist: answer the questions - the right notes switch on", None,
                   "Answer the disclosure checklist. Each yes switches on the notes it needs."),
                  (None, "Each question shows its Ind AS / Schedule III reference", lambda pg: H(pg, pg.locator(".todo-row").first),
                   "Every question shows its Ind AS or Schedule Three reference."),
                  (None, "For a 'No', type why it does not apply", lambda pg: T(pg, pg.get_by_placeholder("Why not applicable"), "Not applicable this year", 900),
                   "For a no, type why it does not apply. It is kept for the auditor."),
                  (None, "Note forms: the tables behind each note", lambda pg: tab(pg, "Note forms"),
                   "Note forms hold the tables behind each note."),
                  (None, "Schedules: PPE, equity, ageing, shareholding", lambda pg: tab(pg, "Schedules"),
                   "Schedules hold the movements and ageing that the trial balance cannot give.")],
    "studio": [("/studio", "Document Studio: the whole set, report by report", None,
                "Document Studio shows the whole set of financial statements. Click anything to change it."),
               (None, "Click any sentence to change its wording", lambda pg: C(pg, G(pg, "The accompanying notes form"), 1600),
                "Click any sentence to change its wording."),
               (None, "Fields show as chips with plain names - 'Insert field' adds one", lambda pg: H(pg, R_(pg, "button", "Insert field")),
                "Live values show as chips with plain names. Insert field adds one, from a list in plain words."),
               (None, "Click a number to see the GLs behind it", lambda pg: (btn(pg, "Cancel", 500), C(pg, pg.locator("td.R", has_text="437.77"), 1600)),
                "Click a number to see the GLs behind it."),
               (None, "Ratios: type the reason for a large change", lambda pg: (esc(pg), C(pg, R_(pg, "button", "Ratios"), 1500)),
                "In Ratios, type the reason for any ratio that changed by more than twenty-five percent.")],
    "layout": [("/layout", "Report set & pages: which reports, in what order, and page numbers", None,
                "Report set and pages decides which reports are in the set, their order and page numbers."),
               (None, "Reserve pages or attach the signed auditor's report; then calculate page numbers",
                lambda pg: btn(pg, "Calculate page numbers", 6000),
                "Reserve pages for the auditor's report, or attach the signed one. Then calculate the page numbers."),
               (None, "Look: themes, fonts, colours, lines, logo - with a live preview", lambda pg: tab(pg, "Look"),
                "Look sets the theme, fonts, colours and logo, with a live preview."),
               (None, "Wording: every fixed sentence and title, editable", lambda pg: tab(pg, "Wording"),
                "Wording lists every fixed sentence and title, all editable.")],
    "review": [("/review", "Review & cast: every tie-out, with drill-down", None, "Review and cast lists every tie-out, with a drill-down to the GLs."),
               (None, "'Not OK' shows only what needs attention", lambda pg: C(pg, pg.get_by_text("Not OK", exact=True)),
                "Not OK shows only what needs your attention."),
               (None, "Variance review: every line against last year", lambda pg: tab(pg, "Variance review"),
                "Variance review compares every line with last year and flags the large changes."),
               (None, "Double-click 'Comment' to type the reason", lambda pg: H(pg, pg.locator(".ag-row .ag-cell[col-id=Comment]")),
                "Double-click the comment cell to type the reason. Comments go to the Excel output."),
               (None, "Wording check: fields, old year-end dates, amounts that do not agree", lambda pg: tab(pg, "Wording check"),
                "The wording check finds unknown fields, year-end dates from another year, and amounts in the text that do not agree."),
               (None, "Review notes: raise, reply, clear - with supporting files", lambda pg: tab(pg, "Review notes"),
                "Review notes let a reviewer raise points, and the preparer reply, attach evidence and clear them.")],
    "export": [("/export", "Export: Excel with live formulas, Word and PDF", None, "Export makes Excel with live formulas, Word and P D F."),
               (None, "Each export is a numbered version; the file name carries version, date and time", lambda pg: H(pg, G(pg, "PDF")),
                "Each export saves a numbered version, and the file name carries the version, date and time.")],
    "years": [("/years", "Versions & backups: years, status and the Final lock", None, "Versions and backups shows each year, its status and the final lock."),
              (None, "Versions: v0.x drafts, v1.0 first issue - restore, compare, files", lambda pg: tab(pg, "Versions"),
               "Versions are numbered: zero point x for drafts, one point zero for the first issue."),
              (None, "Compare two versions - and a Word changes document", lambda pg: (tab(pg, "Compare"), btn(pg, "Compare", 5000)),
               "Compare any two versions. The changes document shows every edit, struck through and underlined."),
              (None, "Backups: everything in one file", lambda pg: tab(pg, "Backups"), "Backups keep everything in one file, and can be restored."),
              (None, "Audit trail: who, when, before → after - sealed", lambda pg: tab(pg, "Audit trail"),
               "The audit trail records who changed what, and when, sealed against changes.")],
    "library": [("/library", "Library: your own notes, disclosures, face lines and mapping rows", None,
                 "The library keeps your own notes, disclosures, face lines and mapping rows, for every company.")],
    "settings": [("/settings", "Settings: Appearance - colours and text size", None, "Settings opens on Appearance: the app colours and the text size."),
                 (None, "Pick a colour scheme", lambda pg: C(pg, G(pg, "Indigo"), 1500), "Pick a colour scheme. It applies at once."),
                 (None, "Mapping rules: IF conditions THEN map to", lambda pg: (C(pg, G(pg, "Navy blue"), 1200), tab(pg, "Mapping rules")),
                  "Mapping rules map GLs by conditions, with a live count of matching GLs."),
                 (None, "Files & versions: your file-name pattern with a preview", lambda pg: tab(pg, "Files & versions"),
                  "Files and versions sets your file-name pattern, with a preview.")],
    "help": [("/help", "Help: every screen with its picture and video", None, "Help explains every screen, with a picture and a video."),
             (None, "Fields: every {code} in plain words", lambda pg: tab(pg, "Fields"), "Fields lists every code in plain words, with today's value."),
             (None, "Self-test: checks this PC in about a minute", lambda pg: tab(pg, "Self-test"), "The self-test checks this computer in about a minute.")],
}


def open_demo(pg):
    go(pg, "/")
    if pg.get_by_text("Bharat Steelworks").count():
        pg.get_by_role("button", name="Open").first.click()
    else:
        pg.get_by_text("Open a demo").first.click()
        pg.wait_for_timeout(800)
        pg.get_by_role("button", name="Open").first.click()
    pg.wait_for_timeout(6000)
    if pg.get_by_role("button", name="Skip").count():
        pg.get_by_role("button", name="Skip").click()


def voice():
    """Offline narration (kokoro-onnx + model files in KOKORO_DIR). None = captions only."""
    import os
    d = Path(os.environ.get("KOKORO_DIR", "/tmp/kok"))
    try:
        from kokoro_onnx import Kokoro
        return Kokoro(str(d / "kokoro.onnx"), str(d / "voices.bin"))
    except Exception as e:  # noqa: BLE001
        print("narration off:", type(e).__name__)
        return None


def speak(k, text):
    s, sr = k.create(text, voice="bf_emma", speed=1.0, lang="en-gb")
    return s, sr


def main(keys):
    import time

    import numpy as np
    import soundfile as sf
    MEDIA.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(exist_ok=True)
    kk = voice()
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport=VIEW)
        pg = ctx.new_page()
        open_demo(pg)
        for k in keys:  # pictures
            go(pg, SCRIPTS[k][0][0], 3000)
            pg.screenshot(path=str(MEDIA / f"{k}.jpg"), type="jpeg", quality=82)
        ctx.close()
        for k in keys:  # videos
            for f in TMP.glob("*.webm"):
                f.unlink()
            clips = [speak(kk, say or text) if kk else None for _, text, _, say in SCRIPTS[k]]
            ctx = br.new_context(viewport=VIEW, record_video_dir=str(TMP), record_video_size=VIEW)
            t0 = time.monotonic()
            pg = ctx.new_page()
            marks = []
            for (url, text, act, _), clip in zip(SCRIPTS[k], clips):
                if url:
                    go(pg, url, 2200)
                cap(pg, text, 200)
                start = time.monotonic()
                marks.append(start - t0)
                try:
                    if act:
                        act(pg)
                except Exception as e:  # noqa: BLE001
                    print("  step skipped:", k, text[:40], type(e).__name__, str(e)[:80])
                dur = len(clip[0]) / clip[1] if clip else 2.6
                left = dur + 0.8 - (time.monotonic() - start)
                pg.wait_for_timeout(max(int(left * 1000), 900))
            pg.wait_for_timeout(800)
            total = time.monotonic() - t0
            ctx.close()
            src = next(TMP.glob("*.webm"))
            out = MEDIA / f"{k}.mp4"
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src)]
            if kk:
                sr = clips[0][1]
                track = np.zeros(int((total + 2) * sr), dtype=np.float32)
                for m, (a_, _) in zip(marks, clips):
                    i = int(m * sr)
                    track[i:i + len(a_)] += a_[: len(track) - i]
                wav = TMP / f"{k}.wav"
                sf.write(str(wav), np.clip(track, -1, 1), sr)
                cmd += ["-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "64k", "-shortest"]
            else:
                cmd += ["-an"]
            cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
            subprocess.run(cmd, check=True)
            print(k, f"{out.stat().st_size // 1024} KB", f"{total:.0f}s", "with narration" if kk else "captions only")
        br.close()
    for k in keys:  # picture at the top of each help page
        md = ROOT / "config" / "help" / f"{k}.md"
        if md.exists():
            s = md.read_text(encoding="utf-8")
            tag = f"![{k}](/help-media/{k}.jpg)"
            if tag not in s:
                lines = s.split("\n")
                md.write_text("\n".join(lines[:1] + ["", tag, ""] + lines[1:]), encoding="utf-8")
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1:] or list(SCRIPTS))
