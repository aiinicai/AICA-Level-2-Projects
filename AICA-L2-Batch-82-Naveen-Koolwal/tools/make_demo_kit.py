"""Builds a self-contained demo: fictional client files plus a separate app profile, so real client data never shows.

   python tools/make_demo_kit.py                 -> <home>/Downloads/CA Demo
   python tools/make_demo_kit.py <folder>        -> another location
   python tools/make_demo_kit.py --reset         -> puts an existing demo back to its starting state (for a retake)
Every name and number is invented. The .exe files are short text files that cannot run.
"""
import io, json, os, random, shutil, sys, time, zipfile
from email.message import EmailMessage
from pathlib import Path
import docx, openpyxl, pymupdf
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
EXE = ROOT / "dist" / "CAFileManager" / "CAFileManager.exe"
SCAN, DROP, INBOX, LISTS = "1 Messy files (scan this)", "2 Drop during demo", "3 Watched inbox", "4 Client list to import"
DEST, DATA, MARK = "Client Documents", "_demo app data", ".ca-demo-kit"
NOTE = "DEMO SAMPLE - NOT A REAL DOCUMENT"

# name, PAN, GSTIN, CIN, category, aliases, flags
CLIENTS = {
    "alpha": ("Alpha Demo Traders", "AAAPK1111A", "27AAAPK1111A1Z1", "", "Proprietorship", "M/s Alpha Demo Traders", "tax_audit"),
    "beta": ("Beta Demo Textiles Private Limited", "AAACS2222B", "27AAACS2222B1Z2", "U17110MH2015PTC000001", "Private Limited Company", "Beta Demo Textiles", "tax_audit, gstr9c, books"),
    "gamma": ("Gamma Demo Person", "AAAPV3333C", "", "", "Salaried Individual", "", ""),
    "delta": ("Delta Demo Consultants LLP", "AAAFM4444D", "24AAAFM4444D1Z4", "", "Partnership Firm / LLP", "Delta Demo Consultants", ""),
    "epsilon": ("Epsilon Demo HUF", "AAAHP5555E", "", "", "HUF", "", ""),
    "omega": ("Omega Demo Trust", "AAATA6666F", "", "", "Trust / NGO", "", "books"),
}


WORDS = ("office desk paper printer signed copy received checked client folder page stamp courier pending noted filed shelf "
         "marked blue green file register serial counter window branch visit phone letter cover sample entry posted verified").split()


def filler(seed, n=45):
    """Different neutral words per file. The app stores text only from 200 characters up, and similar text counts as a duplicate."""
    rnd = random.Random(str(seed)); w = [rnd.choice(WORDS) + str(rnd.randrange(100, 999)) for _ in range(n)]
    return "\n".join("  ".join(w[i:i + 8]) for i in range(0, n, 8))


def ident(c, gst=False):
    n, pan, g, cin, *_ = CLIENTS[c]
    return f"Name: {n}\nPAN: {pan}" + (f"\nGSTIN: {g}" if gst and g else "") + (f"\nCIN: {cin}" if cin else "")


def pdf(p, text, title="", password=None, pad=True):
    if pad:
        text += "\n\nOffice notes:\n" + filler(Path(p).name)
    d = pymupdf.open(); pg = d.new_page()
    pg.insert_text((50, 60), text.split("\n")[0], fontsize=15)
    pg.insert_text((50, 90), "\n".join(text.split("\n")[1:]), fontsize=10)
    pg.insert_text((50, 810), NOTE, fontsize=8, color=(.6, .6, .6))
    if title:
        d.set_metadata({"title": title})
    kw = dict(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password) if password else {}
    d.save(p, **kw); d.close()


def page_image(lines, size=(1240, 1000)):
    im = Image.new("RGB", size, "white"); dr = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype("arial.ttf", 34)
    except OSError:
        f = ImageFont.load_default(34)
    for i, t in enumerate([*lines, "", NOTE]):
        dr.text((80, 80 + i * 60), t, fill="black", font=f)
    return im


def scanned_pdf(p, lines):
    b = io.BytesIO(); page_image(lines).save(b, "PNG")
    d = pymupdf.open(); pg = d.new_page(); pg.insert_image(pg.rect, stream=b.getvalue()); d.save(p); d.close()


def sheet(p, rows, title="Sheet1"):
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = title
    for r in rows:
        ws.append(r)
    ws.append([NOTE]); wb.save(p)


def word(p, paras):
    d = docx.Document()
    for t in [*paras, NOTE]:
        d.add_paragraph(t)
    d.save(p)


def age(p, days):
    t = time.time() - days * 86400; os.utime(p, (t, t))


def bank(c, bankname, fy, extra=""):
    rnd = random.Random(f"{c}{bankname}{fy}{extra}")
    rows = "\n".join(f"{i:02d}-06  Narration: {rnd.choice(WORDS)} {rnd.choice(WORDS)} {rnd.randrange(10**5, 10**6)}   {rnd.randrange(100, 90000):,}.00" for i in range(1, 15))
    return f"{bankname} - Statement of Account\n{ident(c) if c else 'Customer ID 000111'}\nIFSC DEMO0000001\nFinancial Year {fy}\nOpening Balance 10,000.00\n{rows}\nClosing Balance 1,41,250.00\n{extra}"


def build_scan(s: Path):
    f = lambda n: s / n
    # ---- Alpha Demo Traders: nearly complete for 2025-26 (GSTR-9 stays missing, AIS arrives during the demo)
    pdf(f("download (1).pdf"), f"Indian Income Tax Return Verification Form\nITR-V\n{ident('alpha')}\nAssessment Year 2026-27\nAcknowledgement Number 000000000000001\n" +
        "\n".join(f"Schedule line {i}: income and deduction details as per return, amount {i * 4100:,}" for i in range(1, 9)))
    shutil.copy2(f("download (1).pdf"), f("download (1) - Copy.pdf"))
    shutil.copy2(f("download (1).pdf"), f("itr final alpha.pdf"))
    pdf(f("26as_2526.pdf"), f"Form 26AS - Annual Tax Statement\n{ident('alpha')}\nFinancial Year 2025-26\nTotal TDS 48,200")
    pdf(f("bank april to march.pdf"), bank("alpha", "Demo Bank", "2025-26"))
    pdf(f("comp sheet.pdf"), f"Computation of Total Income\n{ident('alpha')}\nAssessment Year 2026-27\nGross Total Income 12,40,000")
    pdf(f("document_0071.pdf"), f"Balance Sheet as at 31st March 2026\n{ident('alpha')}\nFinancial Year 2025-26\nCapital Account 18,50,000\nSundry Debtors 6,20,000")
    pdf(f("WhatsApp doc 12.pdf"), f"Tax Audit Report under section 44AB\n{ident('alpha')}\nFinancial Year 2025-26")
    pdf(f("3cd signed.pdf"), f"Form No. 3CD\nStatement of particulars required to be furnished\n{ident('alpha')}\nFinancial Year 2025-26")
    pdf(f("GSTR1_Apr.pdf"), f"FORM GSTR-1\nDetails of outward supplies\n{ident('alpha', True)}\nFinancial Year 2025-26\nPeriod April")
    pdf(f("return filed 3b.pdf"), f"FORM GSTR-3B\n{ident('alpha', True)}\nFinancial Year 2025-26\nPeriod April")
    # ---- Beta Demo Textiles
    pdf(f("audit rep beta.pdf"), f"Independent Auditor's Report\nReport on the Audit of the Standalone Financial Statements\n{ident('beta')}\nFinancial Year 2025-26")
    pdf(f("GSTR9C final copy.pdf"), f"FORM GSTR-9C\nReconciliation Statement\n{ident('beta', True)}\nFinancial Year 2024-25")
    pdf(f("26Q Q1.pdf"), f"Form No. 26Q\nQuarterly Statement of Deduction of Tax\n{ident('beta')}\nFinancial Year 2025-26\nQuarter 1")
    pdf(f("challan 280.pdf"), f"Challan ITNS 280\n{ident('beta')}\nFinancial Year 2025-26\nAmount 1,50,000")
    # ---- Gamma Demo Person
    pdf(f("Form16_employer.pdf"), f"Form No. 16\nCertificate under section 203\n{ident('gamma')}\nFinancial Year 2025-26\nGross Salary 14,00,000")
    pdf(f("my id proof.pdf"), f"Permanent Account Number Card\n{ident('gamma')}")
    scanned_pdf(f("scan0001.pdf"), ["Form 26AS", "Annual Tax Statement", "Name: Gamma Demo Person", "PAN: AAAPV3333C", "Financial Year 2025-26", *filler("scan", 30).split("\n")])
    # ---- Delta, Omega
    word(f("gst registration.docx"), ["FORM GST REG-06", "Registration Certificate", *ident("delta", True).split("\n"), "Financial Year 2025-26", filler("gstreg")])
    sheet(f("tax computation delta.xlsx"), [["Computation of Total Income"], ["Name", "Delta Demo Consultants LLP"], ["PAN", "AAAFM4444D"],
                                            ["Assessment Year 2026-27"], ["Business income", 2450000], ["Tax payable", 764400], [filler("delta")]])
    pdf(f("trust accounts.pdf"), f"Statement of Profit and Loss\n{ident('omega')}\nFinancial Year 2025-26\nDonations received 9,10,000")
    m = EmailMessage(); m["From"] = "accounts@example.com"; m["To"] = "office@example.com"; m["Subject"] = "Account Statement - Omega Demo Trust"
    m.set_content(bank("omega", "Demo Bank", "2025-26") + "\n" + NOTE); f("mail from trust.eml").write_bytes(bytes(m))
    # ---- Review queue: each waits for a different reason
    pdf(f("demo bank stmt 01.pdf"), bank(None, "Savings account one", "2025-26", "Branch Alpha"))
    pdf(f("demo bank stmt 02.pdf"), "Passbook pages\nStatement of Account\nFinancial Year 2024-25\nIFSC DEMO0000002\nClosing Balance 77,310")
    pdf(f("Gammaa Demo Person itr-v 2024-25.pdf"), "Indian Income Tax Return Verification Form\nITR-V\nName is spelt wrongly in the file name, and no PAN is given")
    pdf(f("joint statement.pdf"), f"Statement of Account\n{ident('alpha')}\n{ident('gamma')}\nFinancial Year 2025-26\nClosing Balance 5,000")
    pdf(f("Delta Demo Consultants agreement.pdf"), f"Office rent agreement\n{ident('delta')}\nNo document type or year can be recognised here")
    pdf(f("Gamma Demo Person bank statement 2025-26 locked.pdf"), bank("gamma", "Demo Bank", "2025-26"), password="demo")
    # ---- Unclassified
    pdf(f("notes.pdf"), "Handwritten notes\nNothing here identifies a client or a document")
    f("todo list.txt").write_text("Call printer\nBuy stamp paper\n" + NOTE, encoding="utf-8")
    # ---- Same text, different bytes
    body = "Office circular\n" + "\n".join(f"Point {i}: staff must submit document {i} for client file number {i * 7} before day {i + 3} of the month." for i in range(1, 16))
    pdf(f("circular.pdf"), body, pad=False); pdf(f("circular (resaved).pdf"), body, title="Saved again from a phone", pad=False)
    # ---- Excel and Word versions (latest by date is recommended)
    names = ["Ledger Final.xlsx", "Ledger Final (2).xlsx", "Ledger Final_new.xlsx", "Ledger Final_latest.xlsx"]
    for i, n in enumerate(names):
        sheet(f(n), [["Particulars", "Debit", "Credit"], *[[f"Ledger entry {r}", r * 110, r * 90] for r in range(40)], ["Revision", i]]); age(f(n), 8 - 2 * i)
    for i, n in enumerate(["Engagement letter draft.docx", "Engagement letter final.docx"]):
        word(f(n), [f"Clause {k}: the firm will carry out service {k} for the client within {k + 5} days." for k in range(1, 25)] + [f"Version {i + 1}"]); age(f(n), 5 - 3 * i)
    # ---- Similar photos
    rnd = random.Random(7); im = Image.new("RGB", (1600, 1200), "white"); dr = ImageDraw.Draw(im)
    for _ in range(45):
        x, y = rnd.randrange(1500), rnd.randrange(1100)
        dr.rectangle([x, y, x + rnd.randrange(60, 420), y + rnd.randrange(60, 320)], fill=tuple(rnd.randrange(256) for _ in range(3)))
    im = Image.blend(im, Image.effect_noise(im.size, 60).convert("RGB"), .12)      # grain, so the original is the larger file
    im.save(f("office photo.png")); im.resize((800, 600)).save(f("office photo whatsapp.jpg"), quality=50)
    # ---- Tally backups
    for n, seed in (("Tally Backup Alpha Demo Traders 30-06-2025.tbk", 1), ("Tally Backup Alpha Demo Traders 31-12-2025.tbk", 2), ("Tally Backup Alpha Demo Traders 31-03-2026.tbk", 3)):
        f(n).write_bytes(random.Random(seed).randbytes(250_000))
    f("Tally Backup Alpha Demo Traders 15-02-2026.tbk").write_bytes(b"")
    with zipfile.ZipFile(f("Tally data Beta Demo Textiles 31-03-2026.zip"), "w") as z:
        z.writestr("10001/Company.txt", NOTE * 50)
    # ---- Security
    for n in ("invoice.pdf.exe", "free_update_setup.exe"):
        f(n).write_text(f"{n}: harmless text file used to show the security warning. It is not a program.\n" + NOTE, encoding="utf-8")
    sheet(f("salary sheet.xlsm"), [["Employee", "Salary"], ["Demo One", 25000], ["Demo Two", 30000]])


def build_drop(d: Path):
    pdf(d / "A - ais alpha.pdf", f"Annual Information Statement\n{ident('alpha')}\nFinancial Year 2025-26\nInterest income 12,400")
    pdf(d / "B - unknown letter.pdf", "A letter\nNothing here identifies a client")
    shutil.copy2(d.parent / SCAN / "26as_2526.pdf", d / "C - same 26as again.pdf")
    pdf(d / "demo bank stmt 03.pdf", bank(None, "Savings account three", "2025-26", "Branch Gamma"))


def build_list(d: Path):
    from cafm.clients import COLUMNS
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Clients"; ws.append(COLUMNS)
    for i, (n, pan, g, cin, cat, al, fl) in enumerate(CLIENTS.values(), 1):
        ws.append([f"C{i:04d}", n, pan, g, cin, cat, "", "2024-25,2025-26", al, fl])
    for col, w in zip("ABCDEFGHIJ", (10, 34, 14, 20, 26, 26, 16, 20, 22, 26)):
        ws.column_dimensions[col].width = w
    wb.save(d / "demo clients.xlsx")


def build(kit: Path, reset=False):
    if kit.exists() and any(kit.iterdir()):
        if not (reset and (kit / MARK).exists()):
            sys.exit(f"Already exists: {kit}\nUse --reset to rebuild a demo made by this tool.")
        for n in (SCAN, DROP, INBOX, LISTS, DEST, DATA):
            if (kit / n).exists():
                shutil.rmtree(kit / n)      # stops with an error if the demo app is still open
    for n in (SCAN, DROP, INBOX, LISTS, DATA):
        (kit / n).mkdir(parents=True)
    (kit / MARK).write_text("made by tools/make_demo_kit.py", encoding="utf-8")
    build_scan(kit / SCAN); build_drop(kit / DROP); build_list(kit / LISTS)
    home = kit / DATA
    cfg = {"source_folders": [str(kit / SCAN)], "destination_root": str(kit / DEST), "database_path": str(home / "cafm.db"),
           "quarantine_path": str(home / "Quarantine"), "reports": {"output_dir": str(home / "Reports")},
           "watcher": {"folders": [str(kit / INBOX)]}}
    (home / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    # the packaged app if it has been built, otherwise the source code
    run = f'start "" "{EXE}"' if EXE.exists() else f'cd /d "{ROOT}"\nstart "" "{Path(sys.executable).with_name("pythonw.exe")}" main.py'
    (kit / "START DEMO APP.bat").write_text(f'@echo off\nset "CAFM_HOME=%~dp0{DATA}"\n{run}\n', encoding="utf-8")
    (kit / "RESET DEMO (close the app first).bat").write_text(
        f'@echo off\ncd /d "{ROOT}"\n"{sys.executable}" tools\\make_demo_kit.py "%~dp0." --reset\npause\n', encoding="utf-8")
    print(f"Demo ready: {kit}  ({len(list((kit / SCAN).iterdir()))} files to scan)")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--reset"]
    build(Path(os.path.abspath(a[0])) if a else Path.home() / "Downloads" / "CA Demo", "--reset" in sys.argv)
