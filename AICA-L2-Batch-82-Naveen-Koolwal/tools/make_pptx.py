"""Builds the 4-slide project presentation. Run: python tools/make_pptx.py"""
import os, sys
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from PIL import ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAVY, BLUE, LIGHT, WHITE = "14263D", "1F6FEB", "F4F6FA", "FFFFFF"
INK, MUTED, BORDER = "1B2430", "5B6778", "DCE2EB"
GREEN, AMBER, RED = "1E8E5A", "C77700", "C62F3E"
FONT = "Calibri"
_fonts = {}
problems = []


def rgb(h):
    return RGBColor.from_string(h)


def _font(pt, bold):
    k = (pt, bold)
    if k not in _fonts:
        try:
            _fonts[k] = ImageFont.truetype(r"C:\Windows\Fonts\calibrib.ttf" if bold else r"C:\Windows\Fonts\calibri.ttf", int(pt * 10))
        except Exception:
            _fonts[k] = None
    return _fonts[k]


def needed_height(text, pt, bold, width_in):
    """Estimate wrapped text height (inches) using real Calibri metrics (fonts scaled x10)."""
    f = _font(pt, bold)
    if f is None:
        return 0
    maxw = width_in * 72 * 10
    lines = 0
    for para in text.split("\n"):
        cur = ""
        n = 1
        for w in para.split(" "):
            t = (cur + " " + w).strip()
            if f.getlength(t) <= maxw:
                cur = t
            else:
                n += 1
                cur = w
        lines += n
    return lines * pt * 1.2 / 72


def rect(s, x, y, w, h, fill=WHITE, line=BORDER, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.06, lw=0.75):
    sh = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.shadow.inherit = False
    if fill:
        sh.fill.solid(); sh.fill.fore_color.rgb = rgb(fill)
    else:
        sh.fill.background()
    if line:
        sh.line.color.rgb = rgb(line); sh.line.width = Pt(lw)
    else:
        sh.line.fill.background()
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        sh.adjustments[0] = radius
    return sh


def text(s, x, y, w, h, t, pt=12, bold=False, color=INK, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, name="", pad=0.05):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(pad)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = anchor
    for i, para in enumerate(t.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run(); r.text = para
        r.font.size = Pt(pt); r.font.bold = bold; r.font.color.rgb = rgb(color); r.font.name = FONT
    need = needed_height(t, pt, bold, w - 2 * pad)
    if need > h + 0.02:
        problems.append(f"OVERFLOW {name or t[:40]!r}: needs {need:.2f}in, box {h:.2f}in")
    return tb


def header(s, n, title, sub):
    rect(s, 0, 0, 13.333, 1.35, fill=NAVY, line=None, shape=MSO_SHAPE.RECTANGLE)
    rect(s, 0.55, 0.38, 0.09, 0.62, fill=BLUE, line=None, shape=MSO_SHAPE.RECTANGLE)
    text(s, 0.78, 0.26, 11.2, 0.55, title, 28, True, WHITE, name="title")
    text(s, 0.78, 0.82, 11.6, 0.35, sub, 13, False, "B9C7DB", name="sub")
    text(s, 12.2, 0.4, 0.8, 0.5, f"{n}/4", 14, True, "B9C7DB", PP_ALIGN.RIGHT)


def card(s, x, y, w, h, head, body, accent=BLUE, hp=14, bp=11, num=None):
    rect(s, x, y, w, h, fill=WHITE)
    rect(s, x, y + 0.14, 0.06, h - 0.28, fill=accent, line=None, shape=MSO_SHAPE.RECTANGLE)
    off = 0.2
    if num:
        c = rect(s, x + 0.2, y + 0.16, 0.38, 0.38, fill=accent, line=None, shape=MSO_SHAPE.OVAL)
        text(s, x + 0.2, y + 0.19, 0.38, 0.32, str(num), 12, True, WHITE, PP_ALIGN.CENTER, name="num", pad=0)
        off = 0.68
    text(s, x + off, y + 0.12, w - off - 0.12, 0.45, head, hp, True, INK, anchor=MSO_ANCHOR.MIDDLE if num else MSO_ANCHOR.TOP, name=f"head:{head}")
    text(s, x + 0.2, y + 0.62, w - 0.32, h - 0.7, body, bp, False, MUTED, name=f"body:{head}")


def footer(s, msg):
    rect(s, 0.55, 6.78, 12.23, 0.52, fill="E8F0FE", line=None)
    text(s, 0.7, 6.8, 11.9, 0.48, msg, 13, True, NAVY, anchor=MSO_ANCHOR.MIDDLE, name="footer")


def notes(s, t):
    s.notes_slide.notes_text_frame.text = t


prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
blank = prs.slide_layouts[6]


def new():
    s = prs.slides.add_slide(blank)
    bg = s.background.fill; bg.solid(); bg.fore_color.rgb = rgb(LIGHT)
    return s


# ------------------------------------------------------------------ slide 1
s = new()
header(s, 1, "Problem Statement", "Client documents in a CA firm pile up faster than people can organise them")
items = [("Unstructured storage", "Years of client files sit across drives, Downloads and email attachments with no common folder logic.", RED),
         ("Manual classification", "Staff open each PDF to find the PAN, FY and form type, then rename and drag it into place.", AMBER),
         ("Duplicates eat storage", "The same ITR-V, 26AS or backup is saved again and again – as copies, re-scans and 'Final_new2' versions.", RED),
         ("Hard to find documents", "Locating one client's GSTR-3B or computation for a given year means searching folders by memory.", AMBER),
         ("Missing-document tracking", "There is no reliable view of which required documents are still pending for each client and FY.", RED),
         ("Risky manual file movement", "Dragging files by hand can overwrite, mis-file or lose documents – and nothing records what moved.", AMBER)]
cw, ch, gx, gy = 3.95, 2.25, 0.19, 0.25
for i, (h, b, c) in enumerate(items):
    card(s, 0.55 + (i % 3) * (cw + gx), 1.65 + (i // 3) * (ch + gy), cw, ch, h, b, c, 17, 14, num=i + 1)
footer(s, "Outcome: slow retrieval, wasted storage, missed compliance documents and avoidable risk to client records.")
notes(s, "Frame the pain: lakhs of files, several drives, manual filing. Each of the six problems maps to a module on the next slides.")

# ------------------------------------------------------------------ slide 2
s = new()
header(s, 2, "Proposed Solution", "An intelligent, safety-first desktop application that organises, classifies and monitors documents")
steps = [("Scan", "incremental, resumable"), ("Extract", "PDF text + OCR"), ("Identify", "PAN · GSTIN · CIN"), ("Classify", "client · FY · form"),
         ("De-duplicate", "4 detection layers"), ("Organise", "reversible moves")]
sw = 2.0
for i, (h, b) in enumerate(steps):
    x = 0.55 + i * (sw + 0.0)
    sh = rect(s, x, 1.62, sw + 0.12, 0.95, fill=BLUE if i % 2 == 0 else NAVY, line=None, shape=MSO_SHAPE.PENTAGON if i == 0 else MSO_SHAPE.CHEVRON)
    text(s, x + (0.2 if i == 0 else 0.42), 1.7, sw - 0.5, 0.4, h, 14, True, WHITE, name=f"step:{h}")
    text(s, x + (0.2 if i == 0 else 0.42), 2.07, sw - 0.5, 0.4, b, 10.5, False, "D6E4FA", name=f"stepsub:{h}")
caps = [("Intelligent classification", "Scores client, document type and FY from content, filename rules and corrections it learns from you.", BLUE),
        ("PAN / GSTIN client matching", "Exact PAN, GSTIN and CIN matches are trusted; fuzzy names only suggest – never auto-assign.", BLUE),
        ("OCR + PDF extraction", "PyMuPDF and pdfplumber read text; Tesseract handles scans, with confidence scores and review flags.", BLUE),
        ("Multi-layer duplicate detection", "Binary hash, content text, Excel/Word versions and image pHash – plus Tally backup retention.", GREEN),
        ("Automated folder organisation", "Client / FY / category folders, configurable. Never overwrites; conflicts get safe unique names.", GREEN),
        ("Missing-document checker", "A configurable matrix by client category, FY and GST applicability shows exactly what is pending.", GREEN),
        ("Centralised searchable SQLite index", "Instant filters by client, PAN/GSTIN, FY, type, extension, location, duplicate status and gaps.", AMBER)]
cw, ch = 2.9, 2.0
for i, (h, b, c) in enumerate(caps[:4]):
    card(s, 0.55 + i * (cw + 0.21), 2.85, cw, 1.8, h, b, c, 13.5, 12)
for i, (h, b, c) in enumerate(caps[4:]):
    card(s, 0.55 + i * (cw + 0.21), 4.85, cw, 1.75, h, b, c, 13.5, 12)
x = 0.55 + 3 * (cw + 0.21)
rect(s, x, 4.85, cw, 1.75, fill=NAVY, line=None)
text(s, x + 0.15, 4.95, cw - 0.3, 0.4, "Safety by design", 14, True, WHITE, name="safety head")
text(s, x + 0.15, 5.4, cw - 0.3, 1.15, "Undo log · 30-day quarantine · audit trail · no automatic deletion", 12.5, False, "D6E4FA", name="safety body")
footer(s, "One pipeline from raw drive to a classified, de-duplicated, searchable client library.")
notes(s, "Walk the flow left to right. Emphasise that automation only moves high-confidence files; everything uncertain goes to a review queue.")

# ------------------------------------------------------------------ slide 3
s = new()
header(s, 3, "Implementation", "Modular Python architecture: PySide6 interface over independent services and a SQLite index")
# layered architecture (left)
lx, lw = 0.55, 7.3
rect(s, lx, 1.62, lw, 0.95, fill=BLUE, line=None)
text(s, lx + 0.15, 1.66, lw - 0.3, 0.35, "Presentation  ·  PySide6 (Qt) desktop GUI", 14, True, WHITE, name="L1")
text(s, lx + 0.15, 2.02, lw - 0.3, 0.5, "Dashboard · Client Master · File Explorer · Classification · Duplicates · Missing Docs · Review · Downloads · Security · Reports · Settings · Undo Log", 10.5, False, "DDEAFD", name="L1b")
rect(s, lx, 2.72, lw, 2.5, fill=WHITE)
text(s, lx + 0.15, 2.76, lw - 0.3, 0.35, "Services  ·  background threads / processes, cancellable", 14, True, NAVY, name="L2")
mods = ["Scanner\nincremental · resumable", "Extraction & OCR\nPyMuPDF · pdfplumber · Tesseract", "Classifier\nPAN/GSTIN · rules · learning", "Hash & Dedup\npartial → SHA-256 · pHash",
        "File Ops\nmove · quarantine · undo", "Watcher\nwatchdog · Downloads", "Compliance\nrequirement matrix", "Reports\nExcel · PDF"]
mw, mh = 1.66, 0.98
for i, m in enumerate(mods):
    x = lx + 0.15 + (i % 4) * (mw + 0.1)
    y = 3.17 + (i // 4) * (mh + 0.1)
    rect(s, x, y, mw, mh, fill=LIGHT, line=BORDER)
    h, b = m.split("\n")
    text(s, x + 0.04, y + 0.06, mw - 0.08, 0.3, h, 11.5, True, INK, PP_ALIGN.CENTER, name=f"mod:{h}")
    text(s, x + 0.04, y + 0.38, mw - 0.08, 0.58, b, 9.5, False, MUTED, PP_ALIGN.CENTER, name=f"modb:{h}")
rect(s, lx, 5.37, lw, 1.25, fill=NAVY, line=None)
text(s, lx + 0.15, 5.41, lw - 0.3, 0.35, "Data  ·  SQLite (WAL, indexed, transactional)", 14, True, WHITE, name="L3")
text(s, lx + 0.15, 5.8, lw - 0.3, 0.8, "files · clients & GSTINs · duplicate groups · review queue · learned rules · operations log · quarantine · audit · retry queue · compliance overrides", 11, False, "D6E4FA", name="L3b")
# pipeline (right)
px, pw = 8.15, 4.63
text(s, px, 1.6, pw, 0.35, "Document pipeline", 15, True, NAVY, name="pipe head")
pipe = [("Discover + partial hash", BLUE), ("Extract text / OCR + metadata", BLUE), ("Find PAN · GSTIN · CIN · FY · form type", BLUE),
        ("Match client + score confidence", BLUE)]
y = 2.0
for h, c in pipe:
    rect(s, px, y, pw, 0.5, fill=WHITE, line=c, lw=1.25)
    text(s, px + 0.1, y + 0.02, pw - 0.2, 0.46, h, 12, True, INK, anchor=MSO_ANCHOR.MIDDLE, name=f"pipe:{h}")
    y += 0.62
rect(s, px, y, pw, 0.55, fill="FFF4E0", line=AMBER, shape=MSO_SHAPE.RECTANGLE, lw=1.25)
text(s, px + 0.1, y + 0.02, pw - 0.2, 0.5, "Confidence ≥ threshold and client + FY known?", 12, True, "7A4A00", PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE, name="decision")
y += 0.72
rect(s, px, y, pw / 2 - 0.08, 0.95, fill="E6F4EC", line=GREEN, lw=1.25)
text(s, px + 0.06, y + 0.04, pw / 2 - 0.2, 0.88, "Yes → move to Client / FY / Category folder (journalled, undoable)", 11, True, "0F5C3A", PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE, name="yes")
rect(s, px + pw / 2 + 0.08, y, pw / 2 - 0.08, 0.95, fill="FDEBEC", line=RED, lw=1.25)
text(s, px + pw / 2 + 0.14, y + 0.04, pw / 2 - 0.2, 0.88, "No → Review Queue; your correction becomes a learned rule", 11, True, "8F1F2B", PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE, name="no")
footer(s, "Safety chain: journal → move (never overwrite) → undo log → 30-day quarantine → purge only on explicit approval.")
notes(s, "Technical overview. Background work uses thread and process pools; the GUI never blocks. Incremental scanning re-hashes only changed files.")

# ------------------------------------------------------------------ slide 4
s = new()
header(s, 4, "Conclusion & Business Impact", "From manual filing to controlled, searchable and auditable client records")
imp = [("Reduced manual work", "Classification, renaming and filing run automatically; staff only handle exceptions.", BLUE),
       ("Faster document retrieval", "Filter the SQLite index by client, PAN/GSTIN, FY and document type in seconds.", BLUE),
       ("Less storage duplication", "Exact, content and image duplicates are found and recoverable space is shown.", GREEN),
       ("Client-wise document control", "Every document sits in a predictable Client / FY / Category structure.", GREEN),
       ("Improved compliance tracking", "Pending documents per client and FY are visible, exportable and overridable with remarks.", AMBER),
       ("Safer document management", "Undo log, quarantine and audit trail mean nothing is lost or silently overwritten.", AMBER),
       ("Scalable automation", "Incremental scanning and background processing designed for lakhs of files.", BLUE)]
cw, ch = 3.95, 1.6
for i, (h, b, c) in enumerate(imp[:6]):
    card(s, 0.55 + (i % 3) * (cw + 0.19), 1.65 + (i // 3) * (ch + 0.18), cw, ch, h, b, c, 15, 13)
rect(s, 0.55, 5.2, 7.2, 1.43, fill=WHITE)
rect(s, 0.55, 5.34, 0.06, 1.15, fill=BLUE, line=None, shape=MSO_SHAPE.RECTANGLE)
text(s, 0.75, 5.26, 6.9, 0.4, "Scalable automation for CA firms", 14, True, INK, name="scal head")
text(s, 0.75, 5.66, 6.9, 0.95, imp[6][1] + " Packaged as a standalone Windows executable.", 13, False, MUTED, name="scal body")
rect(s, 7.95, 5.2, 4.83, 1.43, fill=NAVY, line=None)
text(s, 8.15, 5.28, 4.45, 0.4, "Recommended next steps", 14, True, WHITE, name="next head")
text(s, 8.15, 5.68, 4.45, 0.95, "1  Import the client master\n2  Pilot on one drive and tune thresholds\n3  Review, organise, then roll out firm-wide", 13, False, "D6E4FA", name="next body")
footer(s, "Less time filing, fewer errors, and a complete, auditable view of every client's documents.")
notes(s, "Close on business value. Impact claims are qualitative – measure time saved and storage recovered during the pilot.")

out = os.path.join(ROOT, "CA_File_Manager_Presentation.pptx")
prs.save(out)
print("saved", out)
for p in problems:
    print(p)
print("layout problems:", len(problems))
