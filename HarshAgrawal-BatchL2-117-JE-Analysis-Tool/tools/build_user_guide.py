"""Builds docs/JE_Analysis_Tool_User_Guide.pdf  (python tools/build_user_guide.py)"""

from datetime import date
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, Image, KeepTogether, ListFlowable, ListItem, PageBreak,
                                Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs" / "img"
OUT = ROOT / "docs" / "JE_Analysis_Tool_User_Guide.pdf"

F = "/usr/share/fonts/truetype/dejavu/"
pdfmetrics.registerFont(TTFont("DV", F + "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("DVB", F + "DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("DVI", "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf"))
pdfmetrics.registerFont(TTFont("DVM", F + "DejaVuSansMono.ttf"))
from reportlab.pdfbase.pdfmetrics import registerFontFamily  # noqa: E402
registerFontFamily("DV", normal="DV", bold="DVB", italic="DVI", boldItalic="DVB")

NAVY = colors.HexColor("#1F3864")
BLUE = colors.HexColor("#2F6FDB")
LIGHT = colors.HexColor("#EEF3FB")
GREY = colors.HexColor("#5F6B7A")
LINE = colors.HexColor("#C9D3E0")
AMBER = colors.HexColor("#FFF4D6")
GREEN = colors.HexColor("#E6F4EA")

PAGE_W, PAGE_H = A4
MARGIN = 18 * mm
CW = PAGE_W - 2 * MARGIN

S = {
    "body": ParagraphStyle("body", fontName="DV", fontSize=9.6, leading=14, spaceAfter=5),
    "small": ParagraphStyle("small", fontName="DV", fontSize=8.2, leading=11, textColor=GREY),
    "cell": ParagraphStyle("cell", fontName="DV", fontSize=8.3, leading=11),
    "cellb": ParagraphStyle("cellb", fontName="DVB", fontSize=8.3, leading=11, textColor=colors.white),
    "h1": ParagraphStyle("h1", fontName="DVB", fontSize=17, leading=22, textColor=NAVY, spaceBefore=4, spaceAfter=8),
    "h2": ParagraphStyle("h2", fontName="DVB", fontSize=12, leading=16, textColor=NAVY, spaceBefore=10, spaceAfter=5),
    "cap": ParagraphStyle("cap", fontName="DVI", fontSize=8, leading=10, textColor=GREY, alignment=TA_CENTER, spaceAfter=8),
    "code": ParagraphStyle("code", fontName="DVM", fontSize=8.3, leading=11, backColor=colors.HexColor("#F3F5F8"),
                           borderPadding=5, spaceBefore=3, spaceAfter=8, leftIndent=4),
    "note": ParagraphStyle("note", fontName="DV", fontSize=9, leading=13),
}


class Doc(SimpleDocTemplate):
    def afterFlowable(self, f):
        if isinstance(f, Paragraph) and f.style.name in ("h1", "h2"):
            lvl = 0 if f.style.name == "h1" else 1
            key = f"h{id(f)}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(f.getPlainText(), key, level=lvl, closed=lvl > 0)
            self.notify("TOCEntry", (lvl, f.getPlainText(), self.page, key))


def P(t, s="body"):
    return Paragraph(t, S[s])


def H1(t):
    return [CondPageBreak(60 * mm), P(t, "h1")]


def H2(t):
    return [CondPageBreak(35 * mm), P(t, "h2")]


def bullets(items, style="body"):
    return ListFlowable([ListItem(P(i, style), leftIndent=12, bulletColor=BLUE) for i in items],
                        bulletType="bullet", start="•", leftIndent=12, bulletFontName="DV")


def steps(items):
    return ListFlowable([ListItem(P(i), leftIndent=16) for i in items], bulletType="1",
                        leftIndent=16, bulletFontName="DVB", bulletColor=NAVY)


def table(rows, widths, header=True, zebra=True, font=None):
    data = [[c if not isinstance(c, str) else P(c, "cellb" if (header and i == 0) else "cell") for c in r]
            for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * CW for w in widths], repeatRows=1 if header else 0)
    st = [("GRID", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        st.append(("BACKGROUND", (0, 0), (-1, 0), NAVY))
    if zebra:
        for i in range(1 if header else 0, len(rows)):
            if i % 2 == 0:
                st.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F6F8FB")))
    t.setStyle(TableStyle(st))
    return [t, Spacer(1, 7)]


def box(text, bg=LIGHT, edge=BLUE):
    t = Table([[P(text, "note")]], colWidths=[CW])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LINEBEFORE", (0, 0), (0, -1), 3, edge),
                           ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return [t, Spacer(1, 8)]


def tip(t):
    return box("<b>Tip:</b> " + t, GREEN, colors.HexColor("#2E7D32"))


def warn(t):
    return box("<b>Note:</b> " + t, AMBER, colors.HexColor("#C98A00"))


def shot(name, caption, width=1.0, max_h=None):
    path = IMG / name
    w, h = PILImage.open(path).size
    dw = CW * width
    dh = dw * h / w
    max_h = max_h or (PAGE_H - 2 * MARGIN - 40 * mm)
    if dh > max_h:
        dh, dw = max_h, max_h * w / h
    img = Image(str(path), width=dw, height=dh)
    frame = Table([[img]], colWidths=[dw + 2])
    frame.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return [KeepTogether([frame, Spacer(1, 3), P(caption, "cap")])]


def code(t):
    return P(t.replace("\n", "<br/>"), "code")


# ---------------------------------------------------------------------------------------------
def page_deco(c, doc):
    c.saveState()
    c.setStrokeColor(LINE)
    c.setLineWidth(0.5)
    c.line(MARGIN, PAGE_H - 12 * mm, PAGE_W - MARGIN, PAGE_H - 12 * mm)
    c.setFont("DV", 7.5)
    c.setFillColor(GREY)
    c.drawString(MARGIN, PAGE_H - 10 * mm, "JE Analysis Tool · User Guide")
    c.drawRightString(PAGE_W - MARGIN, PAGE_H - 10 * mm, "Journal Entry Testing & TB Reconciliation")
    c.line(MARGIN, 12 * mm, PAGE_W - MARGIN, 12 * mm)
    c.drawRightString(PAGE_W - MARGIN, 8 * mm, f"Page {doc.page}")
    c.drawString(MARGIN, 8 * mm, "Offline tool · your data never leaves your computer")
    c.restoreState()


def cover(c, doc):
    c.saveState()
    c.setFillColor(NAVY)
    c.rect(0, PAGE_H * 0.42, PAGE_W, PAGE_H * 0.58, fill=1, stroke=0)
    ico = ROOT / "assets" / "app.ico"
    try:
        im = PILImage.open(ico)
        im.size = max(im.info.get("sizes", [(256, 256)]))
        png = IMG / "_icon.png"
        im.convert("RGBA").save(png)
        c.drawImage(str(png), MARGIN, PAGE_H - 70 * mm, 30 * mm, 30 * mm, mask="auto")
    except Exception:
        pass
    c.setFillColor(colors.white)
    c.setFont("DVB", 34)
    c.drawString(MARGIN, PAGE_H - 100 * mm, "JE Analysis Tool")
    c.setFont("DV", 15)
    c.drawString(MARGIN, PAGE_H - 112 * mm, "Journal Entry Testing & Trial Balance Reconciliation")
    c.setFont("DVB", 20)
    c.setFillColor(colors.HexColor("#9DC1FF"))
    c.drawString(MARGIN, PAGE_H - 135 * mm, "User Guide")
    c.setFont("DV", 10.5)
    c.setFillColor(colors.HexColor("#D6E2F5"))
    c.drawString(MARGIN, PAGE_H - 145 * mm, "Installation · Input format · Parameters · Criteria · Reconciliation · Demo")
    c.setFillColor(NAVY)
    c.setFont("DVB", 11)
    y = PAGE_H * 0.42 - 22 * mm
    for head, text in [("What it does", "Runs 19 journal-entry tests (C01-C18, X01), Benford's Law analysis and a full"),
                       ("", "trial-balance roll-forward, then produces a risk-ranked Excel workpaper."),
                       ("Where it runs", "Completely offline on your Windows PC - no internet, no upload, no install of Python"),
                       ("", "needed when you use the .exe / installer."),
                       ("Inputs", "Opening TB, Closing TB and GL entry dump (CSV or Excel)."),
                       ]:
        if head:
            y -= 4 * mm
            c.setFont("DVB", 10.5)
            c.setFillColor(NAVY)
            c.drawString(MARGIN, y, head)
        c.setFont("DV", 10)
        c.setFillColor(colors.HexColor("#333F4F"))
        c.drawString(MARGIN + 34 * mm, y, text)
        y -= 6 * mm
    c.setFont("DV", 8.5)
    c.setFillColor(GREY)
    c.drawString(MARGIN, 18 * mm, f"Version 1.0 · {date.today():%d %B %Y}")
    c.restoreState()


# ---------------------------------------------------------------------------------------------
def build():
    story = [Spacer(1, 1), PageBreak()]

    toc = TableOfContents()
    toc.levelStyles = [ParagraphStyle("t0", fontName="DVB", fontSize=10, leading=15, leftIndent=0, textColor=NAVY),
                       ParagraphStyle("t1", fontName="DV", fontSize=8.8, leading=12, leftIndent=14)]
    story += [P("Contents", "h1"), toc, PageBreak()]

    # 1 ------------------------------------------------------------------------------------------
    story += H1("1. What the tool does")
    story += [P("The <b>JE Analysis Tool</b> is an offline application for auditors and finance teams. You give it three "
                "files - the <b>opening trial balance</b>, the <b>closing trial balance</b> and the <b>general ledger (GL) "
                "entry dump</b> for the year - and in a few seconds it:")]
    story += [bullets([
        "<b>Reconciles the trial balance</b> account by account: Opening + GL movement must equal Closing. Every "
        "difference is listed with its likely cause.",
        "<b>Runs 19 journal-entry tests</b> (C01-C18 and X01) modelled on the IDEA Smart Analyser JE conditions: "
        "late-night postings, round amounts, large amounts, weekends, holidays, missing voucher numbers, suspicious "
        "narrations, unbalanced vouchers, amounts ending in 999, duplicates, rare account combinations, cut-off and more.",
        "<b>Applies Benford's Law</b> (first digit and first-two digits) to spot unnatural number patterns.",
        "<b>Ranks the flagged journals</b> in an <i>Exceptions Master</i> by a risk score, so you know what to sample first.",
        "<b>Produces an Excel workpaper</b> with a summary, the reconciliation, the exceptions master and one sheet per test "
        "- ready to file as audit evidence.",
    ])]
    story += H2("Key features")
    story += table([
        ["Feature", "What it means for you"],
        ["Fully offline", "Runs on your own PC. No internet connection, no cloud, no data upload. Client data stays on your machine."],
        ["Minimal input format", "Only 3 columns for a TB and 5 for the GL are compulsory. Common ERP/Tally headers "
                                 "(Voucher No, Date, Ledger, Dr, Cr ...) are recognised automatically."],
        ["CSV or Excel", "Load .csv, .xlsx or .xls files. Indian (dd-mm-yyyy) and ISO (yyyy-mm-dd) dates both work."],
        ["Adjustable parameters", "Business hours, materiality, weekend days, holidays, keywords etc. can be set per engagement."],
        ["Large data", "Handles about 10 lakh GL lines on a normal laptop (see section 10)."],
        ["Own window", "Opens as an application window, with an Exit button. Closes itself automatically when you close the window."],
        ["Secure by design", "Listens only on your own computer (127.0.0.1) and protects every request with a one-time session key."],
    ], [0.25, 0.75])

    # 2 ------------------------------------------------------------------------------------------
    story += H1("2. Installing and starting the tool")
    story += [P("There are three ways to run the tool. Choose the one that suits you - the screens and results are identical.")]
    story += table([
        ["Option", "Best for", "What you need"],
        ["A. Installer<br/><font name='DVM' size='7.5'>JE_Analysis_Tool_Setup.exe</font>",
         "Most users. Installs like any Windows program with a Start-menu and desktop shortcut.",
         "Windows 10/11. No admin rights, no Python."],
        ["B. Single file<br/><font name='DVM' size='7.5'>JE_Analysis_Tool.exe</font>",
         "Portable use - copy to a laptop or USB stick and double-click.", "Windows 10/11. No Python."],
        ["C. Python source<br/><font name='DVM' size='7.5'>run_app.bat</font>",
         "IT / power users, or to build the .exe yourself.", "Python 3.10+ installed (python.org)."],
    ], [0.26, 0.44, 0.30])

    story += H2("Option A - Installer")
    story += [steps([
        "Double-click <b>JE_Analysis_Tool_Setup.exe</b>. If Windows SmartScreen shows <i>Windows protected your PC</i>, "
        "click <b>More info</b> then <b>Run anyway</b> (the file is not code-signed).",
        "Click <b>Next</b> through the wizard. Tick <i>Create a desktop shortcut</i> if you want one.",
        "Start <b>JE Analysis Tool</b> from the Start menu or the desktop icon.",
    ])]
    story += H2("Option B - Single .exe")
    story += [steps([
        "Copy <b>JE_Analysis_Tool.exe</b> to any folder (for example Desktop or a USB drive).",
        "Double-click it. The first start takes 5-15 seconds while Windows unpacks it; later starts are faster.",
        "The tool opens in its own window. There is no black console window.",
    ])]
    story += H2("Option C - From the Python source folder")
    story += [steps([
        "Install Python 3.10 or later from python.org - tick <b>Add Python to PATH</b> during setup.",
        "Unzip <b>JE_Analysis_Tool.zip</b> and open the <b>je_analysis_tool</b> folder.",
        "Double-click <b>run_app.bat</b>. The first time it installs the required packages (needs internet once). "
        "After that it works offline.",
    ])]
    story += [P("To build the .exe and installer yourself (IT only):")]
    story += [code("build_exe.bat          → dist\\JE_Analysis_Tool.exe\n"
                   "build_installer.bat    → installer_output\\JE_Analysis_Tool_Setup.exe   (needs Inno Setup 6)")]
    story += H2("Closing the tool")
    story += [P("Click the <b>Exit</b> button at the top right, or simply close the window. The background engine shuts "
                "itself down about 20 seconds after the window is closed, and also after 5 minutes of no activity.")]
    story += warn("The tool uses local port 8765. If you start it twice, the second start simply opens the already-running "
                  "copy. Your antivirus or firewall may ask once about this - it only listens on your own computer "
                  "(127.0.0.1) and can safely be allowed.")
    story += shot("01_home.png", "Figure 1 - The start screen: (1) Load your data, (2) Parameters, (3) Results", max_h=120 * mm)

    # 3 ------------------------------------------------------------------------------------------
    story += H1("3. Preparing the input files")
    story += [P("The tool needs three files. Column names are not case-sensitive and spaces/underscores are ignored. "
                "Extra columns are ignored. Blank template files are available from the <b>Templates</b> buttons on screen "
                "and in the <font name='DVM'>templates</font> folder.")]
    story += H2("Opening and Closing Trial Balance")
    story += table([
        ["Column", "Required", "Notes"],
        ["Account_Code", "Yes", "The ledger / GL code. Must be the same code used in the GL dump."],
        ["Account_Name", "No", "For display only."],
        ["Debit", "Yes", "Debit balance. Balance = Debit - Credit."],
        ["Credit", "Yes", "Credit balance. (Instead of Debit/Credit you may give one signed <b>Amount</b> column: Dr +, Cr -.)"],
    ], [0.2, 0.12, 0.68])
    story += [P("<b>Combined TB:</b> you can instead supply one file with Opening_Debit, Opening_Credit, Closing_Debit and "
                "Closing_Credit columns. Load it in the Opening TB box and leave the Closing TB box empty.")]
    story += H2("GL entry dump (one row per journal line)")
    story += table([
        ["Column", "Required", "Used by"],
        ["Journal_No", "Yes", "Out-of-balance, duplicates, missing numbers, account combinations (C06, C09, C12, C13)"],
        ["Posting_Date", "Yes", "Weekends, holidays, period, cut-off (C04, C05, C08, X01). dd-mm-yyyy or yyyy-mm-dd; may include a time."],
        ["Account_Code", "Yes", "Reconciliation and all account summaries"],
        ["Debit / Credit", "Yes", "All amount tests (or one signed Amount column)"],
        ["Entry_Time", "No", "Posting time HH:MM for C01. Without it, C01 is skipped (unless Posting_Date contains a time)."],
        ["Account_Name", "No", "Display"],
        ["Narration", "No", "Keyword and blank-narration test (C07)"],
        ["Source", "No", "Journal source / voucher type (C11, C15, C18)"],
        ["User", "No", "Who posted the entry (C17)"],
        ["Period", "No", "Derived as YYYY-MM from Posting_Date when blank"],
    ], [0.2, 0.12, 0.68])
    story += tip("Exports from Tally, SAP, Oracle, Busy and most ERPs work directly: headers such as <i>Voucher No, Voucher "
                 "Date, Ledger, Dr Amount, Cr Amount, Voucher Type, Created By, Particulars</i> are mapped automatically.")
    story += H2("Checklist before you load")
    story += [bullets([
        "Opening TB is the balance on the first day of the period; Closing TB is the balance on the last day.",
        "The GL dump covers exactly the same period and <b>all</b> vouchers (including system and closing entries).",
        "Account codes are written the same way in all three files (e.g. not '1001' in one and '1001.0' in another - "
        "the tool cleans the most common differences such as trailing '.0' and spaces).",
        "Amounts are numbers; commas and brackets for negatives (1,234.00) are accepted.",
    ])]

    # 4 ------------------------------------------------------------------------------------------
    story += H1("4. Using the tool step by step")
    story += H2("Step 1 - Load your data")
    story += [P("Click <b>Select my files</b> and select all three files together (hold <b>Ctrl</b> and click each file). "
                "The tool recognises the GL dump from its columns, and the Opening and Closing TB from the words "
                "<b>opening</b> and <b>closing</b> in the file names. Or use the <b>Choose file</b> button in each box. "
                "Each box turns green and shows the row count, journal count and date range. Warnings (such as zero-value lines) "
                "appear in amber.")]
    story += shot("02_loaded.png", "Figure 2 - All three files loaded. The GL box shows 51 rows, 25 journals and one warning.")
    story += [P("Click the <b>×</b> in a box to remove a file and load another one.")]
    story += H2("Step 2 - Check the parameters")
    story += [P("The defaults suit most Indian engagements (financial year April-March). Change only what is different for "
                "your client - typically the <b>large amount threshold</b> (your materiality) and the <b>audit period</b>. "
                "Each parameter is explained in section 5.")]
    story += shot("03_params.png", "Figure 3 - Parameters, with the large amount threshold set to 10,00,000")
    story += H2("Step 3 - Run and review")
    story += [P("Click <b>Run analysis</b>. Results appear below within seconds (around a minute for 10 lakh lines):")]
    story += table([
        ["Tab", "What you see"],
        ["Overview", "Headline figures (journals, lines, total value, reconciliation status, journals flagged) and one card per "
                     "test. A red number means exceptions were found."],
        ["TB Reconciliation", "Formula, four control checks and the account-by-account roll-forward. Differences are listed first."],
        ["Criteria detail", "Pick any test on the left to see the exact lines it flagged, with search and paging."],
        ["Exceptions Master", "One row per flagged journal, ranked by risk score - your sampling list."],
        ["Benford's Law", "First-digit and first-two-digit charts with conformity rating."],
        ["Data validation", "Problems found in the input file (blank codes, bad dates, zero lines ...) with the row number."],
    ], [0.22, 0.78])
    story += [P("Click <b>Download Excel workpaper</b> to save the full report.")]
    story += shot("04_overview.png", "Figure 4 - Overview tab. Every exception test has found its planted issue (demo data).",
                  max_h=175 * mm)

    # 5 ------------------------------------------------------------------------------------------
    story += H1("5. Parameters explained in simple language")
    story += table([
        ["Parameter", "Default", "What it means"],
        ["Audit period start / end", "blank", "The financial year being audited. Blank = the April-March year that contains most "
                                              "of the GL dates. Entries outside it are flagged by X01."],
        ["Business hours start / end (C01)", "09:00 / 19:00", "Office hours. Entries posted before 9 am or after 7 pm are flagged."],
        ["Rounded amount: multiple of (C02)", "1000", "What counts as 'round'. 1000 means amounts like 25,000 or 1,50,000."],
        ["Rounded amount: minimum (C02)", "10000", "Ignore small round amounts. Only round amounts of at least 10,000 are flagged. "
                                                  "<br/><i>Both conditions must be true: 50,000 is flagged; 5,000 (too small) and "
                                                  "50,250 (not round) are not.</i>"],
        ["Large amount threshold (C03)", "0 = auto", "Lines at or above this amount are flagged. Enter your materiality or "
                                                     "performance materiality. 0 = the tool uses the top 1% of line amounts."],
        ["Weekend days (C04)", "Sat,Sun", "Non-working days. For a six-day week enter just Sun."],
        ["Amount ends in (C10)", "999", "Flags amounts like 49,999 or 99,999 - just below a round approval limit."],
        ["Rare account combination (C13)", "2", "A debit/credit account pair that appears in 2 journals or fewer during the year "
                                                "is unusual and is flagged."],
        ["Missing JEs: min journals per series (C06)", "10", "A voucher series (for example JV/24-25/) is checked for missing numbers only "
                                                             "if it has at least 10 vouchers, so tiny series do not create false gaps."],
        ["Tolerance", "1.00", "Differences up to this amount are treated as rounding (for out-of-balance and reconciliation)."],
        ["Financial year end (MM-DD)", "03-31", "Used to add the year-end date to C05 and to work out the default period."],
        ["Specific dates (C05)", "blank", "Any extra dates to test, e.g. board meeting date or a strike day. Comma separated."],
        ["Narration keywords (C07)", "reversal, adjust, error, suspense, misc, per cfo ...", "Words that suggest a manual or "
                                                                                              "unusual entry. Whole words only, not case-sensitive."],
        ["Include 26-Jan, 15-Aug, 2-Oct (C05)", "On", "Adds the national holidays to C05."],
        ["Include financial year-end date (C05)", "On", "Adds 31 March (or your FY end) to C05."],
        ["Flag blank narrations (C07)", "On", "Entries with no narration are flagged."],
    ], [0.3, 0.17, 0.53])

    # 6 ------------------------------------------------------------------------------------------
    story += H1("6. Trial balance reconciliation")
    story += [P("The tool rolls every account forward from the opening TB through the GL to the closing TB:")]
    story += table([
        ["Step", "Formula"],
        ["Opening GL balance", "Opening Debit - Opening Credit"],
        ["GL movement", "GL Debit - GL Credit (sum of all journal lines for the account)"],
        ["Derived closing", "Opening balance + GL movement"],
        ["Difference", "Derived closing - Closing TB balance  →  <b>expected 0</b>"],
    ], [0.3, 0.7])
    story += [P("The result is <b>RECONCILED</b> only when every account's difference is within the tolerance <b>and</b> all four "
                "control checks pass:")]
    story += table([
        ["Control check", "If it fails, it usually means"],
        ["Opening TB is balanced (Dr = Cr)", "The opening TB file is incomplete or has a missing account."],
        ["Closing TB is balanced (Dr = Cr)", "An account is missing from the closing TB export (e.g. a suspense account)."],
        ["GL dump is balanced (Dr = Cr)", "One or more journals do not balance (see C09) or lines are missing from the dump."],
        ["Net TB movement = Net GL movement", "The GL dump and the TB do not cover the same transactions."],
    ], [0.38, 0.62])
    story += H2("Account status")
    story += table([
        ["Status", "Meaning and typical cause"],
        ["Matched", "Opening + movement = closing."],
        ["Matched (no balance, no movement)", "Account is in the TB with zero balance and no entries."],
        ["Difference", "Account moved in both, but the amounts do not agree. Typical causes: journal missing from the GL "
                       "dump, entry from another period included, unbalanced journal, adjustment made in the TB only."],
        ["Difference - TB moved but no GL entries", "The TB balance changed but the GL has no lines for it - a top-side "
                                                    "adjustment or a missing GL extract."],
        ["In GL only - not in TB", "The GL uses an account that is not in the TB (for example a suspense account dropped from "
                                   "the TB report)."],
    ], [0.34, 0.66])
    story += shot("05_recon.png", "Figure 5 - TB Reconciliation tab (demo Before data): NOT RECONCILED, 8 accounts with difference",
                  max_h=150 * mm)

    # 7 ------------------------------------------------------------------------------------------
    story += H1("7. The journal-entry tests (criteria)")
    story += [P("<b>Exception tests</b> flag individual journals and feed the Exceptions Master. <b>Summary reports</b> "
                "give an analytical view of the whole ledger (no pass/fail) - use them to spot unusual patterns.")]
    story += table([
        ["ID", "Test", "What it flags", "Why it matters"],
        ["C01", "Specific times", "Entries posted outside business hours", "Late-night entries avoid supervision"],
        ["C02", "Rounded amounts", "Round amounts ≥ the minimum", "Estimates, provisions, manual plugs"],
        ["C03", "Large amounts", "Lines ≥ the large amount threshold", "Material items need support"],
        ["C04", "Weekends", "Entries posted on weekend days", "Unusual posting days"],
        ["C05", "Specific dates", "National holidays, FY end, your dates", "Holiday / year-end manipulation"],
        ["C06", "Missing JEs", "Gaps in journal number series", "Deleted or hidden vouchers; incomplete dump"],
        ["C07", "Specific comments", "Narration keywords or blank narration", "Manual, unexplained or 'instructed' entries"],
        ["C09", "Out of balance", "Journals where Debit ≠ Credit", "Data integrity; incomplete extraction"],
        ["C10", "Ends in 999", "Amounts like 49,999", "Splitting to stay below approval limits"],
        ["C12", "Duplicates", "Same account + amount + date in two journals, or identical journals", "Double booking / double payment"],
        ["C13", "Account combinations", "Debit/credit pairs used rarely", "Unusual postings (e.g. reserves to income)"],
        ["X01", "Outside audit period", "Dates before start or after end of period", "Cut-off errors; causes recon differences"],
    ], [0.07, 0.17, 0.4, 0.36])
    story += table([
        ["ID", "Summary report", "Use it to"],
        ["C08", "Journal entries by period", "See monthly volumes and value; look for spikes (e.g. March)"],
        ["C11", "By period & journal source", "See manual vs system postings per month"],
        ["C14", "Summary by account number", "Total debits, credits and movement per account"],
        ["C15", "Account balances by source", "Which sources move each account"],
        ["C16", "Account balances by period", "Monthly movement of each account"],
        ["C17", "Journal entries by user", "Who posted what - unusual or temporary users"],
        ["C18", "Journal entries by source", "Volume and value by voucher type"],
    ], [0.07, 0.33, 0.6])
    story += shot("06_criteria.png", "Figure 6 - Criteria detail: choose a test on the left, the flagged lines appear on the right",
                  max_h=110 * mm)

    # 8 ------------------------------------------------------------------------------------------
    story += H1("8. Exceptions Master and risk score")
    story += [P("Every journal flagged by at least one exception test gets one row in the <b>Exceptions Master</b>. Its "
                "<b>risk score</b> is the sum of the weights of the tests it failed (maximum 100). Journals failing several "
                "tests rise to the top.")]
    story += table([
        ["Test", "C09", "C03", "C12", "X01", "C01", "C04", "C05", "C07", "C10", "C13", "C02"],
        ["Weight", "25", "15", "15", "15", "10", "10", "10", "10", "10", "10", "5"],
    ], [0.12] + [0.08] * 11, zebra=False)
    story += table([
        ["Risk band", "Score", "Suggested action"],
        ["High", "40 or more", "Examine every journal - obtain support and approval."],
        ["Medium", "20 - 39", "Examine; include in the sample."],
        ["Low", "below 20", "Review by judgement or sample."],
    ], [0.2, 0.2, 0.6])
    story += shot("07_master.png", "Figure 7 - Exceptions Master: 14 flagged journals ranked by risk score (demo data)")

    # 9 ------------------------------------------------------------------------------------------
    story += H1("9. Benford's Law and data validation")
    story += [P("In natural financial data, the first digit 1 appears about 30% of the time and 9 less than 5%. Large deviations "
                "can point to invented, rounded or repeatedly split amounts. The tool compares the actual distribution with "
                "Benford's expected curve and grades the <b>Mean Absolute Deviation (MAD)</b> using Nigrini's thresholds:")]
    story += table([
        ["Conformity", "First digit (MAD)", "First-two digits (MAD)"],
        ["Close conformity", "up to 0.006", "up to 0.0012"],
        ["Acceptable conformity", "0.006 - 0.012", "0.0012 - 0.0018"],
        ["Marginally acceptable", "0.012 - 0.015", "0.0018 - 0.0022"],
        ["Non-conformity", "above 0.015", "above 0.0022"],
    ], [0.34, 0.33, 0.33])
    story += warn("Benford's Law is meaningful only for large populations (roughly 1,000+ lines). On small files such as the "
                  "demo data it will usually show <i>Non-conformity</i> - that is expected and is not an exception.")
    story += shot("08_benford.png", "Figure 8 - Benford's Law charts. Bars well above the line are digit spikes worth drilling into.",
                  max_h=115 * mm)
    story += H2("Data validation")
    story += [P("The <b>Data validation</b> tab lists rows that could not be read cleanly - blank account codes or journal "
                "numbers, dates that could not be understood, non-numeric amounts, lines with both debit and credit, and "
                "zero-value lines. The row number refers to the row in your GL file (header = row 1), so you can fix the "
                "source and reload.")]
    story += shot("09_validation.png", "Figure 9 - Data validation: one zero-value line found at row 22")

    # 10 ------------------------------------------------------------------------------------------
    story += H1("10. The Excel workpaper")
    story += [P("<b>Download Excel workpaper</b> saves <font name='DVM'>JE_Analysis_Report.xlsx</font> with these sheets:")]
    story += table([
        ["Sheet", "Contents"],
        ["Summary", "Inputs, parameters, reconciliation result and a table of every test with counts - each name links to its sheet."],
        ["TB Reconciliation", "Account-by-account roll-forward with status, plus the control checks."],
        ["Exceptions Master", "Risk-ranked list of flagged journals."],
        ["C01 ... C18, X01", "One sheet per test with the flagged lines or summary table."],
        ["Benford", "Digit tables and charts with MAD rating."],
        ["Data Validation", "Input problems with row numbers."],
    ], [0.25, 0.75])
    story += tip("Text in the workpaper is never turned into formulas or links, so narrations that start with '=' or contain "
                 "web addresses cannot run anything when the file is opened.")
    story += H2("Large files")
    story += table([
        ["GL size", "Typical time (normal laptop)", "Advice"],
        ["Up to 1 lakh lines", "a few seconds", "Excel or CSV"],
        ["1 - 5 lakh lines", "10 - 40 seconds", "Excel or CSV"],
        ["About 10 lakh lines", "about 1.5 - 2 minutes in total; about 2 GB RAM", "Prefer CSV - it loads 2-3 times faster than .xlsx. "
                                                                               "Close other heavy programs."],
        ["Above 10.4 lakh lines", "-", "An .xlsx sheet holds at most 10,48,576 rows. Use CSV."],
    ], [0.22, 0.38, 0.40])
    story += [P("The upload limit is 750 MB per file. IT can change it with the environment variable "
                "<font name='DVM'>JE_MAX_UPLOAD_MB</font>.")]

    # 11 ------------------------------------------------------------------------------------------
    story += H1("11. Demonstration with the demo data set")
    story += [P("The folder <font name='DVM'>demo_data</font> contains a small, ready-made case that shows every feature of "
                "the tool. Folder <b>1_Before</b> has files with planted issues; folder <b>2_After_Remediated</b> has the same "
                "files after the issues were corrected. The workbook <b>Demo_Issues_and_Remediation.xlsx</b> highlights each "
                "issue in red (Before) and each correction in yellow, with added rows in green (After).")]
    story += box("<b>One setting for both runs:</b> Parameters → <b>Large amount threshold = 1000000</b>. Leave everything else at the "
                 "default. (With the default 0 = auto, the top 1% of a small file is always flagged.)")
    story += H2("Run 1 - show the problems")
    story += [steps([
        "Select my files → choose the 3 files in <b>1_Before</b>. Set the threshold and click <b>Run analysis</b>.",
        "Overview: <b>Not reconciled</b>, 8 accounts with difference, 14 journals flagged; every exception test shows a red count.",
        "TB Reconciliation: 3 of the 4 control checks FAIL (Figure 5).",
        "Exceptions Master: JV 0019 (out of balance) at the top (Figure 7). Data validation: 1 zero-value line.",
    ])]
    story += table([
        ["Ref", "Test", "Journal", "Planted issue", "Correction in the After file"],
        ["DV1", "Data validation", "0010", "Zero-value line", "Line deleted"],
        ["E01", "C01", "0011", "Posted at 23:40", "Posted at 15:40"],
        ["E02", "C02", "0012", "Rent of round 50,000", "Invoice amount 43,560.40"],
        ["E03", "C03", "0013", "Sale of 24,83,154 (decimal error)", "2,48,315.40"],
        ["E04", "C04", "0014", "Saturday 07-09-2024", "Friday 06-09-2024"],
        ["E05", "C05", "0015", "15-Aug-2024 (Independence Day)", "16-08-2024"],
        ["E06", "C06", "0016", "Journal missing from GL dump", "GL re-extracted with JV 0016"],
        ["E07", "C07", "0017", "'Adjusted per CFO instruction'", "Proper narration"],
        ["E08", "C07", "0018", "Blank narration", "Narration completed"],
        ["E09", "C09", "0019", "Dr 15,200 / Cr 14,700", "Debit corrected to 14,700"],
        ["E10", "C10", "0020", "Payment of 49,999", "Actual bill 49,876.45"],
        ["E11", "C13", "0021", "Retained earnings → Other income by temp_user01", "Receivables → Sales, correct user"],
        ["E12", "C07 / C13", "0023", "Suspense 9999, 'Misc transfer'", "Reclassified to Repairs"],
        ["E13", "C12", "0024 / 0025", "JV 0025 duplicates JV 0024", "Duplicate removed"],
        ["E14", "X01", "0026", "Dated 03-04-2025 (next year)", "Removed from FY 2024-25 extract"],
        ["R1-R5", "TB recon", "-", "Suspense missing from TB, 500 imbalance, JV 0016 in TB only, JV 0026 in GL only, "
                                   "9,000 top-side TB adjustment", "Cleared by the fixes above; TB adjustment removed"],
    ], [0.08, 0.13, 0.12, 0.37, 0.30])
    story += H2("Run 2 - show the remediation")
    story += [steps([
        "Remove the three files (× in each box), then load the 3 files in <b>2_After_Remediated</b>. Keep the threshold and run again.",
        "Result: <b>Reconciled</b>, 0 accounts with difference, all 4 checks OK, 0 journals flagged, no gaps, no validation issues.",
        "Open <b>Demo_Issues_and_Remediation.xlsx</b>: sheets <i>After_GL</i> and <i>After_TB_Closing</i> show every change in yellow "
        "(hover for the old value). <i>Recon_Proof_After</i> proves the reconciliation with live Excel formulas.",
    ])]
    story += shot("10_after_top.png", "Figure 10 - After remediation: Reconciled, 0 differences, all control checks OK, 0 journals flagged")

    # 12 ------------------------------------------------------------------------------------------
    story += H1("12. Security and privacy")
    story += [bullets([
        "<b>Offline:</b> the tool makes no internet connections. The analysis engine runs inside the program on your PC.",
        "<b>Local only:</b> it listens on 127.0.0.1 (your own computer). Other computers on the network cannot reach it.",
        "<b>Session key:</b> each start creates a random secret key. Requests without it are refused, so web pages open in "
        "your browser cannot read or delete your data.",
        "<b>No data kept:</b> files are held in memory only while the tool runs and are discarded when it closes. The only "
        "file written is the Excel report you choose to download (and a small technical log in "
        "<font name='DVM'>%LOCALAPPDATA%\\JE_Analysis_Tool</font> that contains no client data).",
        "<b>Safe Excel output:</b> formula and link injection in the workpaper is disabled.",
    ])]

    # 13 ------------------------------------------------------------------------------------------
    story += H1("13. Troubleshooting")
    story += table([
        ["Problem", "Solution"],
        ["'Windows protected your PC' when starting", "Click More info → Run anyway. The program is not code-signed."],
        ["Nothing seems to happen after double-clicking the .exe", "Wait 10-15 seconds on first start. If it still does not open, "
                                                                   "check the log in %LOCALAPPDATA%\\JE_Analysis_Tool."],
        ["'Missing required column'", "Rename the column in your file to the standard name (section 3) or use the template."],
        ["Opening / Closing TB loaded in the wrong box", "Include the word opening or closing in the file name, or use the "
                                                         "Choose file button in the correct box."],
        ["Many accounts show a difference", "Check that the GL covers the same period as the TBs and includes all vouchers, and "
                                            "that account codes are written the same way in all files."],
        ["X01 flags many journals", "Set the audit period start and end dates explicitly."],
        ["C03 flags too many / too few", "Enter your materiality in Large amount threshold instead of 0 (auto)."],
        ["C01 shows 'Not performed'", "The GL has no Entry_Time column and the posting date has no time."],
        ["'pip is not recognised' / python not found (Option C)", "Reinstall Python with Add Python to PATH ticked, or use the .exe."],
        ["Port 8765 is in use", "Another copy is already open - the tool opens that copy. Otherwise close the other program "
                                "or start from source with: python run_app.py --port 8800"],
    ], [0.36, 0.64])

    # Appendix -----------------------------------------------------------------------------------
    story += H1("Appendix - command line and folder contents")
    story += [P("The same analysis can be run without the screen, for automation or batch work (Option C):")]
    story += [code("python jv_cli.py --tb-open TB_Opening.csv --tb-close TB_Closing.csv --gl GL_Dump.csv \\\n"
                   "                 --param large_amount_threshold=1000000 --out Report.xlsx\n\n"
                   "python jv_cli.py --tb TB_Combined.csv --gl GL_Dump.csv")]
    story += table([
        ["Folder / file", "Contents"],
        ["JE_Analysis_Tool.exe / Setup.exe", "The ready-to-run application and its installer"],
        ["run_app.bat, run_app.py", "Start the tool from the Python source"],
        ["jvtool/", "The analysis engine and the screen"],
        ["templates/", "Blank input templates"],
        ["demo_data/", "Demonstration set: Before, After, highlighted workbook and reports"],
        ["sample_data/, sample_data_30/, test_data_35/", "Additional sample files (large, 30-line reconciled, 35-line all-criteria)"],
        ["build_exe.bat, build_installer.bat", "Build the .exe and installer (IT)"],
        ["README.md, SECURITY.md", "Technical notes"],
    ], [0.38, 0.62])

    doc = Doc(str(OUT), pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=18 * mm, bottomMargin=17 * mm,
              title="JE Analysis Tool - User Guide", author="JE Analysis Tool", subject="User guide")
    doc.multiBuild(story, onFirstPage=cover, onLaterPages=page_deco)
    (IMG / "_icon.png").unlink(missing_ok=True)
    print("written", OUT)


if __name__ == "__main__":
    build()
