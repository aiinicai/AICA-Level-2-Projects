"""
Generates the fictional demo cases used by Demo Mode.

All companies, banks, people, CINs and amounts below are invented. The form
PDFs imitate the layout of MCA V3 e-form downloads (labels on the left, value
boxes on the right, drawn checkboxes / radio buttons) so the same parser that
reads real forms reads these. Supporting documents are made to look scanned
(slight rotation, blur and noise) so the local OCR path is exercised too.

Run:  python demo/make_demo.py
"""
from __future__ import annotations

import io
import random
from pathlib import Path

from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parent / "cases"
W, H = A4
LX, BX, BW = 40, 430, 142          # label x, box x, box width


class FormWriter:
    """Tiny helper that draws MCA-style form rows."""

    def __init__(self, path: Path, title: str, subtitle: str, total_pages_hint: int = 4):
        self.c = canvas.Canvas(str(path), pagesize=A4)
        self.y = H - 60
        self.page = 1
        self.c.setFont("Helvetica-Bold", 12)
        self.c.drawString(LX, self.y, title)
        self.y -= 16
        self.c.setFont("Helvetica", 9)
        for ln in subtitle.split("\n"):
            self.c.drawString(LX, self.y, ln)
            self.y -= 12
        self.y -= 10

    def _need(self, h):
        if self.y - h < 60:
            self.c.setFont("Helvetica", 8)
            self.c.drawRightString(W - 40, 30, f"Page {self.page}")
            self.c.showPage()
            self.page += 1
            self.y = H - 50

    def heading(self, text):
        self._need(24)
        self.c.setFont("Helvetica-Bold", 10)
        self.c.drawString(LX, self.y, text)
        self.y -= 20

    def field(self, label, value, lines=1, wide=False):
        h = 14 * max(lines, 1) + 6
        self._need(h + 8)
        self.c.setFont("Helvetica", 9)
        top = self.y + 10
        if wide:
            self.c.drawString(LX, self.y, label)
            self.y -= 14
            top = self.y + 10
            self.c.rect(LX, top - h, W - 2 * LX, h, stroke=1, fill=0)
            self._box_text(LX + 4, top - 12, value, W - 2 * LX - 8)
        else:
            self._wrap_label(label, self.y)
            self.c.rect(BX, top - h, BW, h, stroke=1, fill=0)
            self._box_text(BX + 4, top - 12, value, BW - 8)
        self.y = top - h - 14

    def _wrap_label(self, label, y):
        words, line, out = label.split(), "", []
        for w in words:
            if self.c.stringWidth(line + " " + w, "Helvetica", 9) > BX - LX - 20:
                out.append(line); line = w
            else:
                line = (line + " " + w).strip()
        out.append(line)
        for i, ln in enumerate(out):
            self.c.drawString(LX, y - 11 * i, ln)

    def _box_text(self, x, y, text, width):
        self.c.setFont("Helvetica", 9)
        words, line = str(text).split(), ""
        for w in words:
            if self.c.stringWidth(line + " " + w, "Helvetica", 9) > width:
                self.c.drawString(x, y, line); y -= 13; line = w
            else:
                line = (line + " " + w).strip()
        if line:
            self.c.drawString(x, y, line)

    def radio(self, label, options, selected):
        self._need(26)
        self.c.setFont("Helvetica", 9)
        self._wrap_label(label, self.y)
        x = BX
        for opt in options:
            self.c.setFillColorRGB(1, 1, 1)
            self.c.circle(x + 4.5, self.y + 3, 4.5, stroke=1, fill=1)
            if opt == selected:
                self.c.setFillColorRGB(0, 0, 0)
                self.c.circle(x + 4.5, self.y + 3, 1.8, stroke=0, fill=1)
            self.c.setFillColorRGB(0, 0, 0)
            self.c.drawString(x + 13, self.y, opt)
            x += 20 + self.c.stringWidth(opt, "Helvetica", 9) + 18
        self.y -= 26

    def checks(self, label, options, ticked):
        self.c.setFont("Helvetica", 9)
        self._need(20)
        self._wrap_label(label, self.y)
        self.y -= 22
        col = 0
        for opt in options:
            self._need(20)
            x = LX + 8 + col * 270
            self.c.rect(x, self.y - 1, 10, 10, stroke=1, fill=0)
            if opt in ticked:
                p = self.c.beginPath()
                p.moveTo(x + 2, self.y + 4); p.lineTo(x + 4, self.y + 1.5); p.lineTo(x + 7.5, self.y + 8)
                p.lineTo(x + 6.5, self.y + 8.5); p.lineTo(x + 4, self.y + 3.5); p.lineTo(x + 2.8, self.y + 5)
                p.close()
                self.c.drawPath(p, stroke=0, fill=1)
            self.c.drawString(x + 16, self.y, opt)
            col = 1 - col
            if col == 0:
                self.y -= 22
        if col == 1:
            self.y -= 22
        self.y -= 6

    def table(self, headers, widths, rows, x0=22, row_h=None, font=7.5):
        """Draw a grid where every cell is its own rectangle (as MCA tables are)."""
        def draw_row(cells, h):
            self._need(h + 4)
            x = x0
            top = self.y + 10
            for txt, w in zip(cells, widths):
                self.c.rect(x, top - h, w, h, stroke=1, fill=0)
                self.c.setFont("Helvetica", font)
                yy = top - 9
                for ln in _wrap(self.c, str(txt), w - 4, font):
                    self.c.drawString(x + 2, yy, ln)
                    yy -= font + 1.5
                x += w
            self.y = top - h - 10
        hh = max(len(_wrap(self.c, h, w - 4, font)) for h, w in zip(headers, widths)) * (font + 1.5) + 6
        draw_row(headers, hh)
        for r in rows:
            h = row_h or max(len(_wrap(self.c, str(t), w - 4, font)) for t, w in zip(r, widths)) * (font + 1.5) + 6
            draw_row(r, max(h, 16))
        self.y -= 4

    def text(self, t, size=9, gap=12):
        self.c.setFont("Helvetica", size)
        for ln in t.split("\n"):
            self._need(gap)
            self.c.drawString(LX, self.y, ln)
            self.y -= gap

    def save(self):
        self.c.setFont("Helvetica", 8)
        self.c.drawRightString(W - 40, 30, f"Page {self.page}")
        self.c.save()


def _wrap(c, text, width, font):
    words, line, out = text.split(), "", []
    for w in words:
        if c.stringWidth((line + " " + w).strip(), "Helvetica", font) > width and line:
            out.append(line); line = w
        else:
            line = (line + " " + w).strip()
    out.append(line)
    return out


def letter_pdf(path: Path, paragraphs: list[str], heading: str):
    c = canvas.Canvas(str(path), pagesize=A4)
    y = H - 60
    c.setFont("Helvetica-Bold", 13)
    c.drawString(50, y, heading)
    y -= 28
    c.setFont("Times-Roman", 11)
    for para in paragraphs:
        for raw in para.split("\n"):
            words, line = raw.split(), ""
            for w in words:
                if c.stringWidth(line + " " + w, "Times-Roman", 11) > W - 100:
                    c.drawString(50, y, line); y -= 15; line = w
                    if y < 70:
                        c.showPage(); c.setFont("Times-Roman", 11); y = H - 60
                else:
                    line = (line + " " + w).strip()
            c.drawString(50, y, line); y -= 15
            if y < 70:
                c.showPage(); c.setFont("Times-Roman", 11); y = H - 60
        y -= 8
    c.save()


def make_scanned(src: Path, dst: Path, seed: int = 7):
    """Rasterise a PDF and add scanner artefacts so it has no text layer."""
    import pdfplumber
    rnd = random.Random(seed)
    images = []
    with pdfplumber.open(src) as pdf:
        for pg in pdf.pages:
            img = pg.to_image(resolution=200).original.convert("L")
            img = img.rotate(rnd.uniform(-0.8, 0.8), expand=False, fillcolor=255)
            img = img.filter(ImageFilter.GaussianBlur(0.6))
            px = img.load()
            for _ in range(int(img.width * img.height * 0.002)):
                x, y = rnd.randrange(img.width), rnd.randrange(img.height)
                px[x, y] = rnd.choice((0, 90, 180))
            images.append(img.convert("RGB"))
    images[0].save(dst, save_all=True, append_images=images[1:], resolution=200)


# ---------------------------------------------------------------- case data
PROPERTY_OPTIONS = [
    "Immovable property or any interest therein - Residential",
    "Immovable property or any interest therein - Commercial",
    "Movable property - Equipment and Machinery", "Movable property - Inventory",
    "Movable property - Inventory (incl. Receivables)", "Movable property - Motor Vehicle (Hypothecation)",
    "Movable property - Others", "Intangible - Goodwill", "Book debts", "Others",
]

CHG1_CASE = dict(
    cin="U15400WB2015PTC201234", company="MERIDIAN AGRO FOODS PRIVATE LIMITED",
    address="Plot 14, Sector V, Salt Lake Electronics Complex, Kolkata, West Bengal, India, 700091",
    email="*****nts@meridianagro.example", instrument_date="12/08/2026",
    instrument_desc="Deed of Hypothecation executed on 12th August 2026",
    holder="COASTAL UNION BANK LIMITED", holder_cin="L65110MH1998PLC112233",
    holder_addr="Union Towers, 22 Marine Drive", holder_city="Mumbai", holder_state="Maharashtra",
    holder_pin="400020", amount="55000000", amount_words="Rupees Five Crore Fifty Lakh",
    rate="9.25%", months="84", terms="Monthly instalments after 12 months moratorium",
    facility="Cash Credit Rs. 4.00 Cr and Term Loan Rs. 1.50 Cr",
    margin="25% on stock and book debts", extent="Loan amount plus interest, costs and charges thereon",
    property="Second charge by way of hypothecation of entire current assets and plant and machinery, "
             "present and future, of the company at its Dankuni food processing unit",
    resolution_date="05/08/2026", srn="AB1234567", filing_date="25/09/2026",
)


def build_chg1(case_dir: Path):
    c = CHG1_CASE
    case_dir.mkdir(parents=True, exist_ok=True)
    fw = FormWriter(case_dir / "Form_CHG-1_Meridian.pdf", "Form No. CHG-1",
                    "Application for registration of creation, modification of charge\n"
                    "[Pursuant to sections 77, 78 and 79 of the Companies Act, 2013]\n"
                    "DEMO DOCUMENT - FICTIONAL COMPANY - FOR AICA CAPSTONE DEMONSTRATION ONLY")
    fw.heading("Entity's Details")
    fw.field("1 *Corporate Identity Number (CIN) or Foreign Company Registration Number (FCRN)", c["cin"])
    fw.field("2(a) *Name of the Company", c["company"], 2)
    fw.field("(b) *Address of the registered office or principal place of business in India of the company",
             c["address"], 3)
    fw.field("(c) *e-mail ID of the company", c["email"])
    fw.radio("3 (a) *This form is for registration of", ["Creation of charge", "Modification of charge"],
             "Creation of charge")
    fw.field("(b) *Charge ID of the charge to be modified or rectified", "")
    fw.radio("4 *Whether the applicant is", ["Company", "Charge holder"], "Company")
    fw.heading("Details of charge instrument")
    fw.field("5(a) *Date of the instrument creating or modifying the charge (DD/MM/YYYY)", c["instrument_date"])
    fw.field("(b)*Nature, description and brief particulars of the instrument creating or modifying the charge",
             c["instrument_desc"], 3)
    fw.radio("(c)* Whether charge is created or modified outside India", ["Yes", "No"], "No")
    fw.text("7 Type of charge")
    fw.checks("(a) *Description of the property charged indicating whether it is a charge on",
              PROPERTY_OPTIONS, {"Movable property - Equipment and Machinery",
                                 "Movable property - Inventory (incl. Receivables)", "Book debts", "Others"})
    fw.field("(b) If others, please specify", "")          # deliberate gap: 'Others' ticked, 7(b) blank
    fw.heading("Details of charge holder")
    fw.radio("8(a) *Whether consortium finance is involved:", ["Yes", "No"], "No")
    fw.radio("(b) *Whether joint charge involved", ["Yes", "No"], "No")
    fw.field("(c) *Number of charge holder(s)", "1")
    fw.field("*Category (Nationalised bank/Scheduled bank/Private Sector Bank/Financial institution/Others)",
             "Scheduled bank")
    fw.field("CIN (if applicable)", c["holder_cin"])
    fw.field("*Name", c["holder"], 2)
    fw.field("*Address Line 1", c["holder_addr"])
    fw.field("*City", c["holder_city"])
    fw.field("*State/UT", c["holder_state"])
    fw.field("*Pin code/Zip Code", c["holder_pin"])
    fw.heading("Details of charge")
    fw.field("10 (a) *Maximum Amount secured by the charge", c["amount"])
    fw.field("(b) *Maximum Amount secured by the charge in words", c["amount_words"], 2)
    fw.field("(c)*Rate of interest", c["rate"])
    fw.field("(d) *Repayment term (in months)", c["months"])
    fw.field("(e) *Terms of Repayment", c["terms"], 2)
    fw.field("(f) Nature of facility", c["facility"], 2)
    fw.field("(i) *Margin", c["margin"], 2)
    fw.field("(j) *Extent and operation of the charge", c["extent"], 2)
    fw.field("13 (a) *Short particulars of the property or asset(s) charged (including complete address and "
             "location of the property)", c["property"], 3, wide=True)
    fw.text("Attachments")
    fw.text("(a) *Instrument(s) of creation or modification of charge   Meridian Hypothecation Deed.pdf")
    fw.text("(c) Optional attachment(s)- if any   Coastal Union Sanction Letter.pdf")
    fw.text("Declaration")
    fw.text(f"I am authorised by the Board of Directors of the Company vide resolution no 04 dated "
            f"{c['resolution_date']} to sign this form")
    fw.text("To be digitally signed by DIN1 09876543   Designation Director")
    fw.text("For office use only:")
    fw.text(f"eForm Service request number (SRN) {c['srn']}")
    fw.text(f"eForm filing date (DD/MM/YYYY) {c['filing_date']}")
    fw.save()

    # Hypothecation deed (made to look scanned)
    tmp = case_dir / "_deed_text.pdf"
    letter_pdf(tmp, [
        "THIS DEED OF HYPOTHECATION is made at Kolkata on this 12th day of August, 2026",
        "BY Meridian Agro Foods Pvt. Ltd., a company incorporated under the Companies Act, 2013 having its "
        "registered office at Plot 14, Sector V, Salt Lake Electronics Complex, Kolkata 700091 "
        "(hereinafter called the 'Borrower'), represented by its director Mr. Arjun Mehta,",
        "IN FAVOUR OF Coastal Union Bank Limited, a banking company having its registered office at Union "
        "Towers, 22 Marine Drive, Mumbai 400020 (hereinafter called the 'Bank').",
        "WHEREAS the Bank has, at the request of the Borrower, sanctioned credit facilities aggregating "
        "Rs. 5,00,00,000/- (Rupees Five Crore only) comprising Cash Credit of Rs. 3,50,00,000/- and "
        "Term Loan of Rs. 1,50,00,000/- vide sanction letter dated 28 July 2026.",
        "NOW THIS DEED WITNESSETH that in consideration of the above, the Borrower hereby hypothecates to "
        "the Bank by way of first and exclusive charge the whole of its current assets including stocks of "
        "raw materials, work in progress, finished goods, book debts and receivables, both present and "
        "future, and all plant and machinery installed at its food processing unit at Dankuni, Hooghly.",
        "The charge shall secure the facilities together with interest at the rate stipulated in the "
        "sanction letter, costs, charges and expenses.",
        "IN WITNESS WHEREOF the Borrower has executed this deed on the day and year first above written.",
        "For Meridian Agro Foods Pvt. Ltd.          Director",
    ], "DEED OF HYPOTHECATION")
    make_scanned(tmp, case_dir / "Meridian Hypothecation Deed (scanned).pdf")
    tmp.unlink()

    letter_pdf(case_dir / "Coastal Union Sanction Letter.pdf", [
        "Ref: CUB/KOL/CR/2026/0417                                   Date: 28-07-2026",
        "To, M/s Meridian Agro Foods Private Limited, Plot 14, Sector V, Salt Lake, Kolkata 700091",
        "Kind Attention: Mr. Arjun Mehta, Director",
        "Sub: Sanction of credit facilities",
        "We are pleased to sanction the following facilities, subject to the terms below:",
        "1. Cash Credit - Limit Rs. 3,50,00,000/-",
        "2. Term Loan - Limit Rs. 1,50,00,000/-",
        "Total limits: Rs. 5,00,00,000/- (Rupees Five Crore only)",
        "Rate of interest: 9.50% p.a. (Repo linked, presently Repo + 3.00%)",
        "Tenor of Term Loan: 84 months including moratorium of 12 months",
        "Margin: 25% on stocks and book debts",
        "Security: First charge by way of hypothecation of entire current assets and plant and machinery.",
        "Directors / Guarantors: ARJUN MEHTA\nNISHA MEHTA",
        "For Coastal Union Bank Limited          Branch Manager",
    ], "COASTAL UNION BANK LIMITED - SANCTION LETTER")


COMPANY = dict(cin="U15400WB2015PTC201234", name="MERIDIAN AGRO FOODS PRIVATE LIMITED",
               address="Plot 14, Sector V, Salt Lake Electronics Complex, Kolkata, West Bengal, India, 700091")
DEMO_NOTE = "DEMO DOCUMENT - FICTIONAL COMPANY - FOR AICA CAPSTONE DEMONSTRATION ONLY"


def footer(fw, srn, filing, resolution="05/08/2026"):
    fw.text(f"I am authorised by the Board of Directors of the Company vide resolution no 04 dated {resolution} to sign this form")
    fw.text("To be digitally signed by DIN1 09876543   Designation Director")
    fw.text("For office use only:")
    fw.text(f"eForm Service request number (SRN) {srn}")
    fw.text(f"eForm filing date (DD/MM/YYYY) {filing}")


# ------------------------------------------------------------------ CHG-4
def build_chg4(case_dir: Path):
    case_dir.mkdir(parents=True, exist_ok=True)
    fw = FormWriter(case_dir / "Form_CHG-4_Meridian.pdf", "Form No. CHG-4",
                    "Particulars for satisfaction of charge thereof\n[Pursuant to section 82(1) of the Companies Act, 2013]\n" + DEMO_NOTE)
    fw.heading("Entity's Details")
    fw.field("1 *Corporate Identity Number (CIN) or Foreign Company Registration Number (FCRN)", COMPANY["cin"])
    fw.field("2(a) *Name of the Company", COMPANY["name"], 2)
    fw.field("(b) *Address of the registered office or principal place of business in India of the company", COMPANY["address"], 3)
    fw.field("3 *Date of satisfaction of charge in full (DD/MM/YYYY)", "10/10/2026")
    fw.radio("(i) *Beyond 30 days but within 300 days from the date of satisfaction", ["Yes", "No"], "No")
    fw.field("If yes, give reasons for the delay and mention the duration of delay", "")
    fw.radio("(ii) *Beyond 300 days (if yes, an application to Central Government)", ["Yes", "No"], "No")
    fw.radio("(b) *Whether the applicant is", ["Company", "Charge Holder"], "Company")
    fw.radio("5(a) *Whether the charge is satisfied in favour of asset reconstruction company", ["Yes", "No"], "No")
    fw.field("(b) *Charge creation identification (ID) number", "100765432")
    fw.field("(a) *Name of the charge holder", "EASTERN PROGRESS BANK LIMITED", 2)
    fw.field("(i) *Charge creation date (DD/MM/YYYY)", "18/03/2022")
    fw.field("(ii) *Charge last modified date (DD/MM/YYYY)", "")
    fw.field("(iii) *Final amount secured (In case the amount is in foreign currency, rupee equivalent) (in INR)", "35000000")
    fw.field("(iv) *Amount secured by the charge in words", "Three Crore Fifty Lakh", 2)
    fw.field("(a)Optional attachment(s) - if any", "Eastern Progress NOC.pdf")
    footer(fw, "AB2345678", "22/11/2026", "02/11/2026")
    fw.save()
    tmp = case_dir / "_noc.pdf"
    letter_pdf(tmp, [
        "Ref: EPB/KOL/ADV/2026/889                                         Date: 15-10-2026",
        "To, Meridian Agro Foods Private Limited, Plot 14, Sector V, Salt Lake, Kolkata 700091",
        "Sub: No Objection Certificate - Term Loan account closure",
        "This is to certify that the Term Loan of Rs. 3,00,00,000/- (Rupees Three Crore only) sanctioned to "
        "Meridian Agro Foods Pvt. Ltd. has been repaid in full and the account was closed on 05/10/2026.",
        "We have no objection to the company filing the particulars of satisfaction of the charge created in "
        "our favour with the Registrar of Companies.",
        "For Eastern Progress Bank Limited          Branch Manager",
    ], "EASTERN PROGRESS BANK LIMITED")
    make_scanned(tmp, case_dir / "Eastern Progress NOC (scanned).pdf", seed=11)
    tmp.unlink()
    letter_pdf(case_dir / "Certificate of Registration of Charge.pdf", [
        "Certificate of Registration of Charge",
        "Pursuant to section 77(3) of the Companies Act, 2013",
        "I hereby certify that a charge with Charge ID 100765432 created on 18/03/2022 by Meridian Agro Foods "
        "Private Limited in favour of Eastern Progress Bank Limited for securing an amount of Rs. 3,00,00,000/- "
        "has been registered this day.",
        "Registrar of Companies, Kolkata",
    ], "MINISTRY OF CORPORATE AFFAIRS (DEMO)")


# ------------------------------------------------------------------ PAS-6
KESTREL = dict(cin="U45200WB2012PLC187654", name="KESTREL INFRA PROJECTS LIMITED",
               address="12 Camac Street, 4th Floor, Kolkata, West Bengal, India, 700017")


def build_pas6(case_dir: Path):
    case_dir.mkdir(parents=True, exist_ok=True)
    fw = FormWriter(case_dir / "Form_PAS-6_Kestrel.pdf", "Form No. PAS-6",
                    "Reconciliation of Share Capital Audit Report (Half-yearly)\n[Pursuant to rule 9A(8)]\n" + DEMO_NOTE)
    fw.heading("Company Details")
    fw.field("1 *Corporate Identity Number (CIN)", KESTREL["cin"])
    fw.field("2 (a) *Name of the company", KESTREL["name"], 2)
    fw.field("(b) *Address of Registered office of the company", KESTREL["address"], 3)
    fw.text("3 Period of Filing")
    fw.field("*From (DD/MM/YYYY)", "01/04/2026")
    fw.field("*To (DD/MM/YYYY)", "30/09/2026")
    fw.field("4 *Number of classes of shares / securities", "1")
    fw.field("(a) *Type of security", "Equity")
    fw.field("(b) *Class of shares", "Equity Shares")
    fw.field("(c) *ISIN", "INE9KS801017")
    fw.text("(d)")
    fw.table(["", "", "Number of shares", "Percentage of Total Issued Capital"], [33, 225, 121, 137], [
        ["(i)", "*Held in dematerialized form in CDSL", "120000", "2.4"],
        ["(ii)", "*Held in dematerialized form in NSDL", "4850000", "97"],
        ["(iii)", "*Held in physical form", "50000", "1"],
        ["(iv)", "*Total no. of issued shares", "5000000", "100"],
    ])
    fw.field("(e) Reasons for shares held in physical form", "Not Applicable")
    fw.text("(f) Details of changes in share capital during the half-year")
    fw.table(["Particulars", "Number of shares", "Whether intimated to NSDL", "Whether intimated to CDSL"], [129, 129, 129, 129], [
        ["(i) Number of shares at the beginning of the reporting period", "4500000", "", ""],
        ["(ii) Rights", "500000", "Yes", "Yes"], ["(iii) Bonus", "0", "", ""], ["(iv) Private Placement", "0", "", ""],
        ["(v) ESOPs", "0", "", ""], ["(vi) Amalgamation", "0", "", ""], ["(vii) Conversion", "0", "", ""],
        ["(viii) Buy back", "0", "", ""], ["(ix) Capital Reduction", "0", "", ""], ["(x) Forfeiture", "0", "", ""],
        ["(xi) Any Other (please specify)", "0", "", ""],
        ["(xii) Number of shares at the end of the reporting period", "5000000", "", ""],
    ])
    fw.text("(g) Details of Shares held by:")
    fw.table(["", "Demat", "Physical", "Total"], [129, 129, 129, 129], [
        ["(i) *Promoters", "3200000", "0", "3200000"], ["(ii)*Directors", "150000", "50000", "200000"],
        ["(iii)*KMPs", "0", "0", "0"]])
    fw.radio("6 (a) *Whether the Register of Members is updated", ["Yes", "No"], "Yes")
    fw.radio("8 (a) *Whether there is appointment of common agency for share registry work", ["Yes", "No"], "Yes")
    fw.field("(b) If yes, please provide the name of the said agency", "ALPHA REGISTRY SERVICES PVT LTD", 2)
    footer(fw, "AB3456789", "05/12/2026", "15/04/2026")
    fw.save()
    letter_pdf(case_dir / "Alpha Registry RTA Certificate.pdf", [
        "Date: 10-10-2026",
        "To, The Board of Directors, Kestrel Infra Projects Limited, 12 Camac Street, Kolkata 700017",
        "Sub: Reconciliation of share capital as on 30/09/2026 - ISIN INE9KS801017",
        "We certify the following position of equity shares of the company as on 30/09/2026:",
        "Held in NSDL: 48,50,000 shares",
        "Held in CDSL: 1,00,000 shares",
        "Held in physical form: 50,000 shares",
        "Total issued and listed capital: 50,00,000 shares",
        "For Alpha Registry Services Pvt Ltd          Authorised Signatory",
    ], "ALPHA REGISTRY SERVICES PVT LTD")


# ------------------------------------------------------------------ MSME-1
MSME_ROWS = [
    # sno, name, pan, treds_no, treds_amt, other_no, other_amt, a45_no, a45_amt, le45_no, le45_amt, gt45_no, gt45_amt, reason
    [1, "SUNRISE PACKAGING", "AAKFS4421P", 0, "0.00", 6, "240000.00", 2, "86000.00", 0, "0.00", 0, "0.00", "Invoices received late"],
    [2, "BENGAL GRAINS SUPPLY", "AACFB7712K", 0, "0.00", 4, "180000.00", 0, "0.00", 1, "52000.00", 2, "145000.00", "Quality dispute"],
    [3, "DELTA COLD STORAGE", "AADCD3399M", 0, "0.00", 3, "96000.00", 64500, "0.00", 0, "0.00", 0, "0.00", "Payment cycle"],
    [4, "OM TRANSPORT CO", "AJHPS5520Q", 0, "0.00", 8, "152000.00", 1, "38000.00", 0, "0.00", 0, "0.00", "0"],
]


def build_msme1(case_dir: Path):
    case_dir.mkdir(parents=True, exist_ok=True)
    fw = FormWriter(case_dir / "Form_MSME-1_Meridian.pdf", "MSME Form I",
                    "Half yearly return with the registrar in respect of outstanding payments to Micro or Small Enterprises\n" + DEMO_NOTE)
    fw.heading("Company Information")
    fw.field("1 (a)* Corporate Identity Number (CIN) / Foreign Company Registration Number (FCRN)", COMPANY["cin"])
    fw.field("(b) *Name of the Company", COMPANY["name"], 2)
    fw.field("(c) *Address of the registered office of the company", COMPANY["address"], 3)
    fw.field("(a) *Type of Return", "Periodic Half-yearly return")
    fw.field("Start Date (DD/MM/YYYY)", "01/04/2026")
    fw.field("End Date (DD/MM/YYYY)", "30/09/2026")
    fw.c.showPage(); fw.page += 1; fw.y = H - 50
    widths = [20, 60, 46, 26, 40, 26, 44, 26, 44, 26, 40, 26, 40, 76]
    heads = ["S.No.", "Name of MSE Supplier", "PAN of the Supplier", "No.", "Amount (Rs.) TReDS", "No.", "Amount (Rs.) Other",
             "No.", "Amount (Rs.) after 45 days", "No.", "Amount (Rs.) <=45 days", "No.", "Amount (Rs.) >45 days", "Reason for delay"]
    rows = [[str(x) for x in r] for r in MSME_ROWS]
    tot = ["Total", "", ""] + [str(sum(float(r[i]) for r in MSME_ROWS)) if i % 2 == 1 else
                               str(int(sum(float(r[i]) for r in MSME_ROWS))) for i in range(3, 13)] + [""]
    fw.table(heads, widths, rows + [tot], x0=18, font=6.2)
    fw.text("Attachments")
    fw.text("e-Form Service request number (SRN) AB4567890")
    fw.text("e-Form filing date (DD/MM/YYYY) 28/10/2026")
    fw.save()
    import pandas as pd
    led = [
        ("Sunrise Packaging", "AAKFS4421P", "UDYAM-WB-10-0012345", "2026-04-10", 240000, "2026-05-12"),
        ("Sunrise Packaging", "AAKFS4421P", "UDYAM-WB-10-0012345", "2026-05-02", 86000, "2026-07-20"),
        ("Bengal Grains Supply", "AACFB7712K", "UDYAM-WB-18-0045678", "2026-04-05", 180000, "2026-05-10"),
        ("Bengal Grains Supply", "AACFB7712K", "UDYAM-WB-18-0045678", "2026-07-01", 165000, ""),
        ("Bengal Grains Supply", "AACFB7712K", "UDYAM-WB-18-0045678", "2026-09-01", 52000, ""),
        ("Delta Cold Storage", "AADCD3399M", "UDYAM-WB-07-0099887", "2026-06-01", 96000, "2026-07-05"),
        ("Delta Cold Storage", "AADCD3399M", "UDYAM-WB-07-0099887", "2026-06-15", 64500, "2026-08-25"),
        ("Om Transport Co", "AJHPS5520Q", "UDYAM-WB-1-00777", "2026-04-20", 152000, "2026-05-25"),
        ("Om Transport Co", "AJHPS5520Q", "UDYAM-WB-1-00777", "2026-06-10", 38000, "2026-08-10"),
        ("Green Leaf Agro Inputs", "AAGFG6612L", "UDYAM-WB-05-0034455", "2026-06-20", 74000, ""),
    ]
    pd.DataFrame(led, columns=["Supplier", "PAN", "Udyam No", "Invoice date", "Amount", "Payment date"]).to_excel(
        case_dir / "MSE vendor ledger Apr-Sep 2026.xlsx", index=False)


# ------------------------------------------------------------------ DPT-3
DPT_ROWS = [
    ("(iv) Scheduled Banks as defined in the Reserve Bank of India Act,1934", [30000000, 20000000, 5000000, 0, 45000000, 20000000, 25000000, 0]),
    ("Any amount received by the company from any other company.", [10000000, 0, 2500000, 0, 7500000, 0, 7500000, 0]),
    ("Any amount received from a person who, at the time of the receipt of the amount, was a director of the company",
     [4000000, 1000000, 500000, 0, 5000000, 1000000, 4000000, 0]),
    ("Any amount received in course of, or for the purposes of the business of the company- (i) As an advance for "
     "supply of goods or provision of services", [800000, 1200000, 800000, 0, 1200000, 900000, 300000, 0]),
]


def build_dpt3(case_dir: Path):
    case_dir.mkdir(parents=True, exist_ok=True)
    fw = FormWriter(case_dir / "Form_DPT-3_Meridian.pdf", "Form No. DPT-3",
                    "Return of deposits\n[Pursuant to rule 16 and rule 16A of the Companies (Acceptance of Deposits) Rules, 2014]\n" + DEMO_NOTE)
    fw.heading("Company Information")
    fw.field("1 *Corporate identity number (CIN)", COMPANY["cin"])
    fw.field("2 (a) *Name of the Company", COMPANY["name"], 2)
    fw.field("(b) *Registered office address", COMPANY["address"], 3)
    fw.text("3 *Purpose of the Form")
    fw.checks("", ["Return of Deposit", "Particulars of transactions by a company not considered as deposit"],
              {"Particulars of transactions by a company not considered as deposit"})
    fw.radio("4 *Whether the company is", ["Public Company", "Private Company"], "Private Company")
    fw.radio("5 *Whether the company is a government company", ["Yes", "No"], "No")
    fw.field("6 *Objects of the company", "Processing and trading of agricultural food products", 2)
    fw.radio("7 Whether deposits have been accepted from public?", ["Yes", "No"], "No")
    fw.field("8(a) *Period for which return is being filed (DD/MM/YYYY)", "31/03/2026")
    fw.text("15 Particulars of receipt of money or loan not considered as deposits (Rule 2(1)(c))")
    heads = ["Particulars", "Opening balance (I)", "Additional loan (II)", "Repaid (III)", "Any other adjustment (IV)",
             "Closing balance (V)", "<=1 year (VI)", "1-3 years (VII)", ">3 years (VIII)"]
    fw.table(heads, [104] + [50] * 8, [[lab] + [str(v) for v in vals] for lab, vals in DPT_ROWS], x0=22, font=6.5)
    total = sum(v[4] for _, v in DPT_ROWS)
    fw.field("18 Total amounts of outstanding money or loan received by a company but not considered as deposits", str(total), 2)
    footer(fw, "AB5678901", "14/07/2026", "21/04/2026")
    fw.save()
    import pandas as pd
    pd.DataFrame([
        ("Long-term borrowings", "Term loan from Coastal Union Bank (scheduled bank)", 450.00),
        ("Long-term borrowings", "Inter-corporate loan - Delta Holdings Pvt Ltd", 75.00),
        ("Short-term borrowings", "Loan from director - Arjun Mehta", 45.00),
        ("Other current liabilities", "Advances from customers", 12.00),
    ], columns=["Note", "Particulars", "Amount (Rs. in lakhs) 31-03-2026"]).to_excel(
        case_dir / "Borrowings schedule FY 2025-26.xlsx", index=False)


if __name__ == "__main__":
    build_chg1(OUT / "CHG-1 Meridian Agro Foods")
    build_chg4(OUT / "CHG-4 Meridian Agro Foods")
    build_pas6(OUT / "PAS-6 Kestrel Infra Projects")
    build_msme1(OUT / "MSME-1 Meridian Agro Foods")
    build_dpt3(OUT / "DPT-3 Meridian Agro Foods")
    print("Demo cases written to", OUT)
