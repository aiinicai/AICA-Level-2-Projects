"""portal_pdfs.py - dummy PDFs laid out like the e-filing portal's downloads and the ICAI UDIN page.

For the capstone demo only. The layout (title block, field order, wording, fonts, tables) follows the real
downloads, but there is NO Income Tax Department or ICAI logo or emblem: every page carries a diagonal
"Form 146 Desk Demo file" watermark instead. All values come from the dummy demo records.

The watermark is drawn as a picture, not text, so the app reads these files exactly as it reads real ones.

  filed_146(path, rec, ack, ...)      Form No. 146 as filed (6 pages, plain rows)
  filed_145(path, rec, ack145, ack146) Form No. 145 Part C as filed (boxed rows)
  arn(path, ...)                      Acknowledgement Receipt of Income Tax Forms (146 or 145)
  udin_page(path, ...)                UDIN page as saved from the ICAI UDIN portal
"""
import datetime as _dt
import os

from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

WATERMARK = "Form 146 Desk Demo file"
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
GREY = HexColor("#555555")
LINE = HexColor("#9a9a9a")
W, H = A4
_WM = {}


def _fonts():
    if "Sans" in pdfmetrics.getRegisteredFontNames():
        return
    for name, f in (("Sans", "arial.ttf"), ("Sans-Bold", "arialbd.ttf"), ("Serif", "times.ttf"),
                    ("Serif-Bold", "timesbd.ttf")):
        pdfmetrics.registerFont(TTFont(name, os.path.join(FONTS, f)))


def _watermark():
    """Diagonal grey 'Form 146 Desk Demo file' as a transparent picture (no extractable text)."""
    if "img" not in _WM:
        from PIL import Image, ImageDraw, ImageFont
        f = ImageFont.truetype(os.path.join(FONTS, "arialbd.ttf"), 120)
        x0, y0, x1, y1 = f.getbbox(WATERMARK)
        im = Image.new("RGBA", (x1 - x0 + 40, y1 - y0 + 40), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((20 - x0, 20 - y0), WATERMARK, font=f, fill=(140, 140, 140, 70))
        im = im.rotate(40, expand=True, resample=Image.BICUBIC)
        _WM["img"], _WM["size"] = ImageReader(im), im.size
    return _WM["img"], _WM["size"]


# ---------------- value formats as the portal prints them ------------------------------------------
def inr(v):
    """'₹ 1,34,400' (Indian grouping), '-' when blank."""
    try:
        n = round(float(str(v).replace(",", "")))
    except (TypeError, ValueError):
        return "-"
    s, neg = str(abs(n)), n < 0
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail, head = head[-2:] + "," + tail, head[:-2]
    s = (head + "," + tail) if head else tail
    return "₹ " + ("-" if neg else "") + s


def day(v):
    try:
        return _dt.date.fromisoformat(str(v)[:10]).strftime("%d-%b-%Y")
    except ValueError:
        return str(v or "-")


def dash(v):
    v = str(v if v is not None else "").strip()
    return v or "-"


# ---------------- page writer ----------------------------------------------------------------------
class Doc:
    def __init__(self, path, serif=False):
        _fonts()
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        self.c = canvas.Canvas(path, pagesize=A4)
        self.c.setTitle(os.path.splitext(os.path.basename(path))[0])
        self.c.setAuthor("Form 146 Desk demo (dummy data)")
        self.font, self.bold = ("Serif", "Serif-Bold") if serif else ("Sans", "Sans-Bold")
        self.y = H - 40
        self.page = 1
        self._start()

    def _start(self):
        img, (iw, ih) = _watermark()
        w = 470.0
        h = w * ih / iw
        self.c.drawImage(img, (W - w) / 2, (H - h) / 2, w, h, mask="auto")

    def new_page(self):
        self.c.showPage()
        self.page += 1
        self.y = H - 45
        self._start()

    def need(self, h, bottom=45):
        if self.y - h < bottom:
            self.new_page()

    def lines(self, text, width, size, bold=False):
        return simpleSplit(str(text), self.bold if bold else self.font, size, width) or [""]

    def put(self, x, y, s, size, bold=False, color=black, centre=False, right=False):
        self.c.setFillColor(color)
        self.c.setFont(self.bold if bold else self.font, size)
        if centre:
            self.c.drawCentredString(x, y, s)
        elif right:
            self.c.drawRightString(x, y, s)
        else:
            self.c.drawString(x, y, s)

    def save(self):
        self.c.save()


# ---------------- Form No. 146 (filed) -------------------------------------------------------------
class _Rows(Doc):
    """Plain two-column rows as on the filed Form 146: label at left, value at right."""
    LX, LW, VX, VW, SIZE, LEAD = 62, 270, 345, 205, 8.5, 11

    def row(self, label, value="", indent=0, gap=9):
        ll = self.lines(label, self.LW - indent, self.SIZE)
        vl = self.lines(value, self.VW, self.SIZE) if value != "" else []
        h = max(len(ll), len(vl), 1) * self.LEAD
        self.need(h + gap)
        y = self.y
        for i, s in enumerate(ll):
            self.put(self.LX + indent, y - i * self.LEAD, s, self.SIZE)
        for i, s in enumerate(vl):
            self.put(self.VX, y - i * self.LEAD, s, self.SIZE)
        self.y -= h + gap

    def heading(self, text, size=12.5, x=None, gap_before=16, gap_after=8):
        ll = self.lines(text, W - 2 * 55, size)
        self.need(gap_before + len(ll) * (size + 3) + 30)
        self.y -= gap_before
        for s in ll:
            self.put(x or 55, self.y, s, size)
            self.y -= size + 3
        self.y -= gap_after

    def para(self, text, size=8.5, x=None, width=None, gap=8, bold=False):
        ll = self.lines(text, width or (W - 2 * 62), size, bold)
        self.need(len(ll) * (size + 2.5) + gap)
        for s in ll:
            self.put(x or self.LX, self.y, s, size, bold)
            self.y -= size + 2.5
        self.y -= gap


def _title(d, big, rule, sub, ack):
    d.put(40, d.y - 8, big, 16, bold=True)
    d.put(40 + pdfmetrics.stringWidth(big, d.bold, 16) + 4, d.y - 8, rule, 11)
    y = d.y - 26
    for s in d.lines(sub, 330, 8.5, bold=True):
        d.put(40, y, s, 8.5, bold=True)
        y -= 11
    d.put(40, y - 2, f"Acknowledgement Number -{ack}", 8.5, bold=True)
    d.c.setStrokeColor(LINE)
    d.c.setLineWidth(0.6)
    d.c.line(0, y - 12, W, y - 12)
    d.y = y - 40


def filed_146(path, rec, ack, filed_on, ip="203.0.113.10", time="10:15:42 AM"):
    R, E, M = rec["remitter"], rec["remittee"], rec["remittance"]
    T, DR, D, S, A = rec["taxability_act"], rec["dtaa_relief"], rec["dtaa"], rec["tds"], rec["accountant"]
    bank, ad = M.get("bank") or {}, M.get("authorised_dealer") or {}
    d = _Rows(path)
    _title(d, "Form No. 146", "[See rule 220]",
           "Certificate of an accountant for payments to a non-resident, not being a company or to a foreign company",
           ack)
    d.heading("Particulars of the Remitter (Sender)", gap_before=0)
    d.row("Tax Year", rec.get("tax_year") or "2026-27", indent=14)
    for lab, v in (("1. Name", R["name"]), ("2. Address", R["address"]), ("3. Permanent Account Number", R["pan"]),
                   ("4. Status", R["status"]), ("5. Residential Status", R["residential_status"]),
                   ("6. Tax Deduction and Collection Account Number ( if available )", dash(R["tan"])),
                   ("7. Email id", R["email"]), ("8. Contact number", R["phone"])):
        d.row(lab, v)
    d.heading("Particulars of the Remittee (Recipient)")
    for lab, v in (("9. Name", E["name"]), ("10. Permanent Account Number, if available", dash(E["pan"])),
                   ("11. Tax Identification Number (TIN) in country of residence", E["tin"]),
                   ("12. Country/Region of residence", E["country"]),
                   ("13. Complete address in country of residence", E["address"]),
                   ("14. Principal place of business", E["principal_place_of_business"]),
                   ("15. Email ID", E["email"]), ("16. Contact number", E["phone"])):
        d.row(lab, v)
    d.heading("Particulars of the Remittance (Fund Transfer)")
    d.row("17. Country/Region to which remittance is made", M["country"])
    d.row("18. Currency", M["currency"])
    d.row("19. Amount to be remitted (before deduction of tax at source)")
    d.row("In foreign currency", str(M["amount_foreign"]), indent=14)
    d.row("In ₹", inr(M["amount_inr"]), indent=14)
    d.row("20. Particulars of bank")
    d.row("(a). IFSC Code", bank.get("ifsc", ""))
    d.row("(b). Name", bank.get("name", ""))
    d.row("(c). Branch", bank.get("branch", ""))
    d.row("(d) BSR Code of the branch (7 digit)", bank.get("bsr", ""))
    d.row("21. Particulars of authorized Dealer")
    d.row("(a). Is the bank and authorized dealer the same", ad.get("same_as_bank", ""))
    d.row("(b). Name of the authorized dealer", ad.get("name", ""))
    d.row("(c). ITDREIN", ad.get("itdrein", ""))
    d.row("22. Proposed date of remittance", day(M["proposed_date"]))
    d.row("23. Nature of remittance", M["nature"])
    d.row("24. Purpose code as per Reserve Bank of India", M["purpose_code"])
    d.row("25. Sub-code as per Reserve Bank of India", M["sub_code"])
    d.row("26. Whether tax payable has been grossed up as per section 393(10) of the Act", M["grossed_up"])
    d.heading("Taxability under the provisions of Income-tax Act [without considering Double Taxation "
              "Avoidance Agreement (“DTAA”)]")
    d.para("Details in respect of taxability", x=75)
    d.row("27. Taxability under the provisions of Income-tax Act [without considering Double Taxation "
          "Avoidance Agreement (\"DTAA\")]")
    yes = str(T.get("chargeable", "")).lower().startswith("y")
    d.row("a) is remittance chargeable to tax in India", T.get("chargeable", ""))
    d.row("b) if no, give reasons", "" if yes else T.get("reasons", ""))
    d.row("(c) if yes")
    d.row("(i) section under which remittance is chargeable to tax", T.get("section", ""))
    d.row("(ii) amount of income chargeable to tax", inr(T.get("taxable_income")))
    d.row("(iii) tax liability", inr(T.get("tax_liability")))
    d.row("(iv) basis of determining taxable income and tax liability", T.get("basis", ""))
    d.row("(v) rate of deduction of tax at source (%)", T.get("rate", ""))
    d.row("28. If relief is claimed under DTAA", DR.get("claimed", ""))
    d.row("(a). has Tax Residency Certificate is obtained from the remittee", DR.get("trc_obtained", ""))
    d.row("(b). Tax Residency Certificate number", DR.get("trc_number", ""))
    d.row("(c). relevant DTAA", DR.get("dtaa", ""))
    d.row("(d). article of DTAA", DR.get("article", ""))
    d.row("(e). nature of payment as per DTAA", DR.get("nature", ""))
    d.row("(f). taxable income as per DTAA", inr(DR.get("taxable_income")))
    d.row("(g). tax liability as per DTAA", inr(DR.get("tax_liability")))
    d.heading("Taxability under the Double Taxation Avoidance Agreement (“DTAA”)")
    d.row("29. Taxability under the Double Taxation Avoidance Agreement (\"DTAA\")")
    a, b, cg, o = D["A"], D["B"], D["C"], D["D"]
    d.para("A) If the remittance is on account of royalties, fee for technical services, interest, dividend, "
           "(not connected with permanent establishment), please indicate-", x=75, width=430)
    d.row("(a). is such remittance taxable in india as per DTAA", a.get("taxable", ""))
    d.row("(i) article of DTAA", a.get("article", ""))
    d.row("(ii) amount taxable in India as per DTAA", inr(a.get("amount")))
    d.row("(iii) rate of deduction of tax at source as per DTAA (%)", a.get("rate", ""))
    d.row("(c) if no, furnish brief reasons, specifying article of DTAA", a.get("reasons", ""))
    d.para("B) If remittance is on account of business income (including business income where royalty, fee for "
           "technical services or interestis connected with permament establishment),", x=75, width=430)
    d.row("(a) is such remittance taxable in India as per DTAA", b.get("taxable") or "No")
    d.row("(i) article of DTAA", b.get("article", ""))
    d.row("(ii) amount taxable in India as per DTAA", inr(b.get("amount")))
    d.row("(iii) rate of deduction of tax at source as per DTAA (%)", b.get("rate", ""))
    d.row("(c) if no, furnish brief reasons, specifying article of DTAA",
          b.get("reasons") or "Remittance is not business income.")
    d.para("C) If remittance is on account of capital gains, please indicate: -", x=75, width=430)
    d.row("(a) is such remittance taxable in India as per DTAA", cg.get("taxable") or "No")
    d.row("(i) article of DTAA", cg.get("article", ""))
    d.row("(ii) long-term capital gains", cg.get("ltcg", ""))
    d.row("(iii) short-term capital gains", cg.get("stcg", ""))
    d.row("(iv) rate of deduction of tax at source as per DTAA (%)", cg.get("rate", ""))
    d.row("(c) if no, furnish brief reasons, specifying article of DTAA",
          cg.get("reasons") or "Income is not related to capital gains.")
    d.para("D. If remittance not covered by sub-items A, B and C", x=62)
    d.row("(a) nature of remittance", o.get("nature", ""))
    d.row("(b) is such remittance taxable in india as per DTAA", o.get("taxable") or "No")
    d.row("(i) article of DTAA", o.get("article", ""))
    d.row("(ii) amount taxable in India as per DTAA", inr(o.get("amount")))
    d.row("(iii) rate of deduction of tax at source as per DTAA (%)", o.get("rate", ""))
    d.row("(c) if no, furnish brief reasons, specifying article of DTAA", o.get("reasons") or "Covered under A above.")
    d.heading("Details of Tax Deducted at Source", size=9.5, x=75, gap_before=8)
    d.row("30. Amount of Tax deducted at source", inr(S.get("amount")))
    per_act = str(S.get("deducted_per_act", "")).lower().startswith("y")
    d.row("31. Whether tax is deducted at source-", "as per the Act" if per_act else "as per DTAA")
    d.row("32. Rate at which tax is deducted", S.get("rate", ""))
    d.row("33. Actual amount of remittance after Tax deduction at source")
    d.row("In foreign currency", str(S.get("net_foreign", "")), indent=14)
    d.row("In ₹", inr(S.get("net_inr")), indent=14)
    d.row("34. Date of deduction of tax at source, if any", day(S.get("date")) if S.get("date") else "-")
    d.need(260)
    d.y -= 14
    d.put(W / 2, d.y, "Verification", 10, centre=True)
    d.y -= 16
    d.para(f"I {A['name']} having Permanent Account Number {A['pan']} have examined the agreement (wherever "
           f"applicable) between M/s.{R['name']} (Remitters) and M/s.{E['name']} (Remittee) requiring the above "
           "remittance; and the relevant documents and books of account required for ascertaining the nature of "
           "remittance and for determining the rate of deduction of tax at source as per provisions of Chapter- "
           "XIX-B. I hereby certify the that the above details are true and correct.", x=45, width=W - 90, gap=16)
    d.para("Details of Accountant", size=9.5, x=45, gap=8)
    addr = A.get("address") or ""
    d.LX = 45
    for lab, v in (("Name", A["name"]), ("Permanent Account Number", A["pan"]), ("Member Registration Number", A["mrn"]),
                   ("Unique document identification Number (UDIN)", A.get("udin") or "Not Updated"),
                   ("Name of the proprietorship/firm", A["firm"]), ("Firm Registration Number", A["frn"]),
                   ("Address", addr), ("Place", A["place"]), ("Date", day(filed_on)), ("IP Address", ip)):
        d.row(lab, v)
    # signature box
    d.need(70)
    top = d.y + 4
    d.c.setStrokeColor(black)
    d.c.setLineWidth(0.7)
    d.put(W / 2, top - 12, f"Acknowledgement Number - {ack}", 9.5, centre=True)
    d.c.line(30, top - 17, W - 30, top - 17)
    y = top - 27
    for s in d.lines(f"This form has been digitally signed by {A['name']} having PAN {A['pan']} from IP Address {ip} "
                     f"on {day(filed_on)} {time}", W - 70, 7.5):
        d.put(35, y, s, 7.5)
        y -= 9.5
    for s in d.lines("Dsc Sl No and issuer DEMO000001 (Form 146 Desk demo file, no digital signature)", W - 70, 7.5):
        d.put(35, y, s, 7.5)
        y -= 9.5
    d.c.rect(30, y - 2, W - 60, top - y + 2)
    d.save()
    return path


# ---------------- Form No. 145 Part C (filed) ------------------------------------------------------
class _Boxed(_Rows):
    """Boxed rows as on the filed Form 145: each row in a bordered cell, label | value."""
    LX, LW, VX, VW, SIZE, LEAD = 40, 290, 345, 205, 8.5, 11

    def row(self, label, value="", indent=0, gap=0):
        ll = self.lines(label, self.LW - indent, self.SIZE)
        vl = self.lines(value, self.VW, self.SIZE) if value != "" else []
        h = max(len(ll), len(vl), 1) * self.LEAD + 12
        self.need(h)
        top = self.y
        for i, s in enumerate(ll):
            self.put(self.LX + indent, top - 14 - i * self.LEAD, s, self.SIZE)
        for i, s in enumerate(vl):
            self.put(self.VX, top - 14 - i * self.LEAD, s, self.SIZE)
        self.c.setStrokeColor(LINE)
        self.c.setLineWidth(0.5)
        self.c.rect(32, top - h, W - 64, h)
        self.y -= h

    def heading(self, text, size=12, x=None, gap_before=14, gap_after=6):
        ll = self.lines(text, W - 80, size)
        self.need(gap_before + len(ll) * (size + 3) + 40)
        self.y -= gap_before
        for s in ll:
            self.put(W / 2, self.y - size, s, size, centre=True)
            self.y -= size + 3
        self.y -= gap_after + 6


def filed_145(path, rec, ack145, ack146, filed_on, signatory, sig_pan, capacity="Company", ip="203.0.113.20"):
    R, E, M = rec["remitter"], rec["remittee"], rec["remittance"]
    T, DR, D, S, A = rec["taxability_act"], rec["dtaa_relief"], rec["dtaa"], rec["tds"], rec["accountant"]
    bank, ad = M.get("bank") or {}, M.get("authorised_dealer") or {}
    d = _Boxed(path)
    _title(d, "FORM NO. 145", "[See rule 220]",
           "Information to be furnished for payments to a non-resident not being a company, or to a foreign company",
           ack145)
    d.y += 18
    d.put(W / 2, d.y, "Part C", 10.5, centre=True)
    d.y -= 14
    d.para("To be filled up if the remittance is taxable under Act, (\"IT Act\") and the remittance or the aggregate "
           "of such remittances, as the case may be, exceeds ₹ 5,00,000 during the tax year and a certificate in "
           "Form No. 146 from an accountant as defined in the Section 515(3)(b) of the Act, has been obtained.",
           x=32, width=W - 64, size=9)
    d.heading("Particulars of the Remitter (Sender)", gap_before=4)
    for lab, v in (("Tax Year", "2026-27"), ("1. Name", R["name"]), ("2. Address", R["address"]),
                   ("3. Permanent Account Number", R["pan"]), ("4. Status", R["status"]),
                   ("5. Residential status", R["residential_status"]),
                   ("6. Tax Deduction and Collection Account Number (if available)", dash(R["tan"])),
                   ("7. Email Id", R["email"]), ("8. Contact Number", dash(R["phone"]))):
        d.row(lab, v)
    d.heading("Particulars of the Remittee (Recipient)")
    for lab, v in (("9. Name", E["name"]), ("10. Permanent Account Number, if available", dash(E["pan"])),
                   ("11. Tax Identification Number (TIN) in country of residence", E["tin"]),
                   ("12. Country/Region of residence", E["country"]),
                   ("13. Complete address in the country of residence", E["address"]),
                   ("14. Principal place of business", E["principal_place_of_business"]),
                   ("15. Email id", E["email"]), ("16. Contact number", dash(E["phone"]))):
        d.row(lab, v)
    d.heading("Details of Accountant")
    for lab, v in (("17. Name", A["name"]), ("18. Permanent Account Number", A["pan"]), ("19. Address", A["address"]),
                   ("20. Member Registration Number", A["mrn"]), ("21. Date of certificate", day(A.get("date"))),
                   ("22. Unique Document Identification Number (UDIN)", A.get("udin") or "-"),
                   ("23. Form 146 Acknowledgement Receipt Number", ack146),
                   ("24. Name of the proprietorship/firm", A["firm"]), ("25. Firm Registration Number(FRN)", A["frn"])):
        d.row(lab, v)
    d.heading("Particulars of the Remittance (Fund Transfer)")
    for lab, v in (("26. Country/Region of residence", M["country"]), ("27. Currency", M["currency"]),
                   ("28. Amount to be remitted (before deduction of tax at source)", ""),
                   ("a. In foreign currency", f"{float(M['amount_foreign']):,.0f}"),
                   ("b. In Indian (₹)", inr(M["amount_inr"])), ("29. Particulars of Bank", ""),
                   ("a. IFSC Code", bank.get("ifsc", "")), ("b. Name of Bank", bank.get("name", "")),
                   ("c. Branch of the bank", bank.get("branch", "")),
                   ("d. BSR Code of the bank branch (7 digit)", bank.get("bsr", "")),
                   ("30. Particulars of authorized dealer", ""),
                   ("a. Is the bank and authorized dealer the same", ad.get("same_as_bank", "")),
                   ("(b) Name of the Authorized Dealer", ad.get("name", "")), ("c. ITDREIN", dash(ad.get("itdrein"))),
                   ("31. Proposed date of remittance", day(M["proposed_date"])),
                   ("32. Nature of remittance as per agreement/document", M["nature"]),
                   ("33. Purpose code as per Reserve Bank of India", M["purpose_code"]),
                   ("34. Sub-code as per Reserve Bank of India", M["sub_code"]),
                   ("35. Whether tax payable has been grossed up as per section 393(10) of the Act", M["grossed_up"])):
        d.row(lab, v)
    d.heading("Taxability under the provisions of the Act [without considering Double Taxation Avoidance "
              "Agreement (“DTAA”)]")
    yes = str(T.get("chargeable", "")).lower().startswith("y")
    for lab, v in (("36. Taxability under the provisions of the Act [without considering Double Taxation Avoidance "
                    "Agreement (“DTAA”)]", ""),
                   ("a. is remittance chargeable to tax in India", T.get("chargeable", "")),
                   ("b. if no, give reasons", "" if yes else T.get("reasons", "")), ("c. If yes,", ""),
                   ("i. section under which remittance is chargeable to tax", T.get("section", "")),
                   ("ii. amount of income chargeable to tax", inr(T.get("taxable_income"))),
                   ("iii. Tax liability", inr(T.get("tax_liability"))),
                   ("iv. Basis of determining taxable income and tax liability", T.get("basis", "")),
                   ("v. rate of deduction of tax at source (%)", T.get("rate", "")),
                   ("37. If relief is claimed under DTAA", DR.get("claimed", "")),
                   ("a. has Tax Residency Certificate is obtained from the remittee", DR.get("trc_obtained", "")),
                   ("b. if yes, Tax Residency Certificate number", DR.get("trc_number", "")),
                   ("c. relevant DTAA", DR.get("dtaa", "")), ("d. article of DTAA", DR.get("article", "")),
                   ("e. nature of payment as per DTAA", DR.get("nature", "")),
                   ("f. taxable income as per DTAA", inr(DR.get("taxable_income"))),
                   ("g. tax liability as per DTAA", inr(DR.get("tax_liability")))):
        d.row(lab, v)
    a, b, cg, o = D["A"], D["B"], D["C"], D["D"]
    d.heading("Taxability under the Double Taxation Avoidance Agreement (“DTAA”)")
    rows = [("38. Taxability under the Double Taxation Avoidance Agreement (“DTAA”)", ""),
            ("38(A). If the remittance is on account of royalties, fee for technical services, interest, dividend, "
             "etc., (not connected with permanent establishment) please indicate: -", ""),
            ("38(A)(a). is such remittance taxable in India as per DTAA", a.get("taxable", "")), ("38(A)(b). If yes,", ""),
            ("i. article of DTAA", dash(a.get("article"))), ("ii. amount taxable in India as per DTAA", inr(a.get("amount"))),
            ("iii. rate of deduction of tax at source as per DTAA (%)", a.get("rate", "")),
            ("38(A)(c). if no, furnish brief reasons, specifying article of DTAA", a.get("reasons", "")),
            ("38(B). If remittance is on account of business income (including business income where royalty, fee "
             "for technical services or interestis connected with permament establishment), please indicate-", ""),
            ("38(B)(a). is such remittance taxable in India as per DTAA", b.get("taxable") or "No"), ("38(B)(b). If yes", ""),
            ("i. article of DTAA", dash(b.get("article"))), ("ii. amount taxable in India as per DTAA", ""),
            ("iii. rate of deduction of tax at source as per DTAA (%)", ""),
            ("38(B)(c). if no, furnish brief reasons, specifying article of DTAA",
             b.get("reasons") or "Remittance is not business income."),
            ("38(C). If remittance is on account of capital gains, please indicate: -", ""),
            ("38(C)(a). is such remittance taxable in India as per DTAA", cg.get("taxable") or "No"), ("38(C)(b). If yes,", ""),
            ("i. article of DTAA", "-"), ("ii. long-term capital gain", ""), ("iii. short-term capital gains", ""),
            ("iv. rate of deduction of tax at source as per DTAA (%)", ""),
            ("38(C)(c). if no, furnish brief reasons, specifying article of DTAA",
             cg.get("reasons") or "Income is not related to capital gains."),
            ("38(D). If remittance not covered by sub-items A, B and C", ""),
            ("38(D)(a). nature of remittance", dash(o.get("nature"))),
            ("38(D)(b). is such remittance taxable in India as per DTAA", o.get("taxable") or "No"), ("38(D)(c). If yes,", ""),
            ("i. article of DTAA", "-"), ("ii. amount taxable in India as per DTAA", "-"),
            ("iii. rate of deduction of tax at source as per DTAA (%)", ""),
            ("38(D)(d). if no, furnish brief reasons, specifying article of DTAA", o.get("reasons") or "Covered under A above.")]
    for lab, v in rows:
        d.row(lab, v)
    per_act = str(S.get("deducted_per_act", "")).lower().startswith("y")
    d.heading("Details of Tax deducted at source")
    for lab, v in (("39. Amount of tax deducted at source", inr(S.get("amount"))),
                   ("40. Whether tax is deducted at source-", "as per the Act" if per_act else "as per DTAA"),
                   ("41. Rate at which tax is deducted", S.get("rate", "")),
                   ("42. Actual amount of remittance after Tax deduction at source", ""),
                   ("In foreign currency", str(S.get("net_foreign", ""))), ("In ₹", inr(S.get("net_inr"))),
                   ("43. Date of deduction of tax at source, if any", day(S.get("date")) if S.get("date") else "-")):
        d.row(lab, v)
    d.heading("Declaration")
    d.para(f"I, {signatory} (name of the person responsible for paying to non-resident), having Permanent Account "
           f"Number {sig_pan} in the capacity of {capacity} declare that the information given above is true and "
           "correct and no relevant information has been concealed", x=32, width=W - 64)
    for t in ("2. I certify that a certificate has been obtained from an accountant, particulars of which are given "
              "in this Form, certifying the amount, nature and correctness of deduction of tax at source.",
              "3. In case where it is found that the tax actually deductible on the amount of remittance has not been "
              "deducted or after deduction has not been paid or not paid in full, I undertake to pay the amount of tax "
              "not deducted or not paid, as the case may be, along with interest due.",
              "4. I shall also be subject to the provisions of penalty for the said default as per the provisions of "
              "the Act,",
              "5. I further undertake to submit the requisite documents for : (a) enabling the income-tax authorities "
              "to determine the nature and amount of income of the recipient (b) determining my/our liability under "
              "the Act as a person responsible for deduction of tax at source."):
        d.para(t, x=32, width=W - 64, gap=4)
    d.LX = 32
    for lab, v in (("Place", "Panaji"), ("Date", day(filed_on)), ("IP Address", ip)):
        d.row(lab, v)
    d.y -= 10
    d.need(60)
    d.put(W / 2, d.y - 10, f"Acknowledgement Number - {ack145}", 9.5, centre=True)
    y = d.y - 28
    for s in d.lines(f"This form has been digitally signed by {signatory} having PAN {sig_pan} from IP Address {ip} "
                     f"on {day(filed_on)} 11:05:10 AM", W - 70, 7.5) + \
            ["Dsc Sl No and issuer DEMO000002 (Form 146 Desk demo file, no digital signature)"]:
        d.put(35, y, s, 7.5)
        y -= 9.5
    d.save()
    return path


# ---------------- Acknowledgement Receipt (ARN) ----------------------------------------------------
def arn(path, form_no, description, ack, filed_on, name, pan, address, capacity, signatory, verifier, udin=None):
    d = Doc(path)
    d.put(40, H - 75, "Acknowledgement Receipt of", 22, bold=True)
    d.put(40, H - 101, "Income Tax Forms", 22, bold=True)
    d.put(40, H - 130, "(Other Than Income Tax Return)", 13)
    top = H - 150
    d.c.setFillColor(black)
    d.c.rect(0, top - 38, W, 38, stroke=0, fill=1)
    d.put(40, top - 14, "e-Filing Acknowledgement Number / Quarterly Statement Receipt Number", 8, color=white)
    d.put(W - 40, top - 14, "Date of e-Filing", 8, color=white, right=True)
    d.put(40, top - 31, ack, 11, color=white)
    d.put(W - 40, top - 31, day(filed_on), 11, color=white, right=True)
    rows = [("Name", name), ("PAN/TAN/Other ID", pan), ("Address of the assessee", address), ("Form No.", form_no),
            ("Form Description", description), ("Tax Year", "2026-27"), ("Financial Year", "-"), ("Quarter", "-"),
            ("Month", "-"), ("Filing Type", "Original"), ("Capacity", capacity), ("Name of the Signatory/CA", signatory),
            ("Verifier Id", verifier)]
    if udin is not None:
        rows.append(("UDIN", udin or "-"))
    y = top - 58
    d.c.setStrokeColor(LINE)
    d.c.setLineWidth(0.6)
    x0, x1, xc, xv = 25, W - 25, 205, 220
    for lab, v in rows:
        vl = d.lines(v, x1 - xv - 8, 8.5, bold=True)
        h = max(1, len(vl)) * 11 + 14
        d.c.rect(x0, y - h, x1 - x0, h)
        d.put(x0 + 8, y - 15, lab, 8.5)
        d.put(xc, y - 15, ":", 8.5)
        for i, s in enumerate(vl):
            d.put(xv, y - 15 - i * 11, s, 8.5, bold=True)
        y -= h
    d.put(x0 + 8, y - 60, "Note: This is a computer generated Acknowledgement Receipt and needs no signature", 8.5)
    d.save()
    return path


# ---------------- ICAI UDIN page -------------------------------------------------------------------
def udin_page(path, udin, mrn, ca_name, frn, firm, pan, signed_on, tds, net_foreign, description,
              created=None):
    d = Doc(path, serif=True)
    x0, x1, xv = 30, W - 30, 222
    y = H - 22
    d.c.setStrokeColor(LINE)
    d.c.setLineWidth(0.6)
    d.c.line(x0, y, x1, y)

    def row(label, value, bold_value=False):
        nonlocal y
        vl = d.lines(value, x1 - xv - 6, 9.5)
        h = max(1, len(vl)) * 12 + 16
        d.put(x0 + 4, y - 18, label, 9.5, bold=True)
        for i, s in enumerate(vl):
            d.put(xv, y - 18 - i * 12, s, 9.5, bold=bold_value)
        y -= h
        d.c.line(x0, y, x1, y)

    created = created or f"{signed_on} | 10:02:31"
    for lab, v in (("UDIN:", udin), ("MRN/Name:", f"{mrn} / {ca_name}"), ("Firm Registration No.:", f"{frn} - {firm}"),
                   ("Document Type:", "Certificates and Other Reports"),
                   ("Type of certificate:", "Form 146 - Certificate of an accountant for payments to a non-resident"),
                   ("PAN of the Assessee/Auditee:", pan), ("Tax Year:", "2026-27"),
                   ("Date of Signing of Document:", signed_on), ("Created Date/Time:", created), ("Status:", "Active")):
        row(lab, v)
    d.put(x0 + 4, y - 18, "Particulars: Figures/Values:", 9.5, bold=True)
    y -= 30
    cols = (x0 + 14, 196, 330, 456)
    d.c.line(x0 + 14, y, x1, y)
    for x, t in zip(cols, ("Particulars", "Figures/Values", "Denomination", "Converted Value")):
        d.put(x, y - 16, t, 9.5, bold=True)
    y -= 26
    d.c.line(x0 + 14, y, x1, y)
    for lab, v in (("1. Tax deducted at source (INR)", tds),
                   ("2. Amount remitted after TDS (INR)", net_foreign)):
        ll = d.lines(lab, 140, 9.5)
        h = len(ll) * 12 + 18
        for i, s in enumerate(ll):
            d.put(cols[0], y - 16 - i * 12, s, 9.5)
        mid = y - h / 2 - 3
        d.put(cols[1], mid, str(v), 9.5)
        d.put(cols[2], mid, "(Actual)", 9.5)
        try:
            conv = f"{float(str(v).replace(',', '')):,.0f}"
        except ValueError:
            conv = str(v)
        d.put(cols[3], mid, conv, 9.5)
        y -= h
        d.c.line(x0 + 14, y, x1, y)
    y -= 6
    row("Document Description:", description)
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    q = QrCodeWidget(f"{WATERMARK}: dummy UDIN {udin}, not a real document")
    bx = q.getBounds()
    s = 170.0
    dr = Drawing(s, s, transform=[s / (bx[2] - bx[0]), 0, 0, s / (bx[3] - bx[1]), 0, 0])
    dr.add(q)
    renderPDF.draw(dr, d.c, x0 + 8, y - s - 12)
    d.put(x1, 30, "Page 1", 8.5, right=True)
    d.save()
    return path
