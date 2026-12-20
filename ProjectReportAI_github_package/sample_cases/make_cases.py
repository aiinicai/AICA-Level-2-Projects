"""Builds two fictional case studies with PDF documents. All names and figures are invented."""
import os, calendar
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak

SS = getSampleStyleSheet()
NAVY = colors.HexColor('#0B1F3A')


def inr(x, dec=0):
    """Indian digit grouping."""
    neg, s = x < 0, f'{abs(x):.{dec}f}'
    whole, _, frac = s.partition('.')
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ','.join(parts + [tail])
    return ('-' if neg else '') + whole + ('.' + frac if frac else '')


def L(x):
    return x * 1e5


def build(path, flow):
    SimpleDocTemplate(path, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36).build(flow)


def table(rows, widths, bold_rows=(), head=False):
    t = Table(rows, colWidths=widths)
    st = [('FONTSIZE', (0, 0), (-1, -1), 9), ('ALIGN', (-2, 0), (-1, -1), 'RIGHT'), ('BOTTOMPADDING', (0, 0), (-1, -1), 3), ('TOPPADDING', (0, 0), (-1, -1), 3)]
    for r in bold_rows:
        st += [('FONTNAME', (0, r), (-1, r), 'Helvetica-Bold'), ('LINEABOVE', (0, r), (-1, r), 0.5, colors.grey)]
    if head:
        st += [('BACKGROUND', (0, 0), (-1, 0), NAVY), ('TEXTCOLOR', (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(st))
    return t


def statements(path, c):
    f = c['fs']
    pat = f['revenue'] + f['other_income'] - sum(f[k] for k in ('materials', 'employee', 'other_exp', 'depreciation', 'interest', 'tax'))
    f2 = {k: v * c['prev_ratio'] for k, v in f.items()}

    def amt(v):
        return inr(L(v)), inr(L(v * c['prev_ratio']))

    hdr = [Paragraph(f'<b>{c["entity"]} (FICTIONAL)</b>', SS['Title'])]
    sub = Paragraph(f'{c["id_line"]}<br/>Fictional sample prepared for software testing. Not an audited statement.', SS['Normal'])
    W = [310, 40, 90, 90]
    E = 'Amounts in INR'
    cap_label = c['cap_label']
    liab = [['', 'Note', 'As at 31 Mar 2026', 'As at 31 Mar 2025'],
            [cap_label, '2', *amt(f['capital'])]]
    if f['reserves']:
        liab.append(['Reserves & Surplus', '3', *amt(f['reserves'])])
    liab += [['Long-Term Borrowings (Term loans, non-current portion)', '4', *amt(f['term_loans'] - c['curr_mat'])],
             ['Short-Term Borrowings (Cash Credit)', '5', *amt(f['cc'])]]
    if f['unsecured']:
        liab.append(['Unsecured loans from relatives and friends', '6', *amt(f['unsecured'])])
    liab += [['Current Maturities of Long-Term Debt', '4', *amt(c['curr_mat'])],
             ['Trade Payables', '7', *amt(f['creditors'])],
             ['Other Current Liabilities and Provisions', '8', *amt(f['other_liab'])]]
    tl = sum(f[k] for k in ('capital', 'reserves', 'term_loans', 'cc', 'unsecured', 'creditors', 'other_liab'))
    liab.append(['TOTAL EQUITY AND LIABILITIES', '', *amt(tl)])
    asset = [['Property, Plant and Equipment (Net Block)', '9', *amt(f['fixed_assets'])],
             ['Security Deposits and Long-Term Advances', '10', *amt(f['other_nca'])],
             ['Inventories', '11', *amt(f['inventory'])],
             ['Trade Receivables', '12', *amt(f['debtors'])],
             ['Cash and Bank Balances', '13', *amt(f['cash'])],
             ['Other Current Assets (prepaid expenses, advances)', '14', *amt(f['other_ca'])]]
    ta = sum(f[k] for k in ('fixed_assets', 'other_nca', 'inventory', 'debtors', 'cash', 'other_ca'))
    assert abs(ta - tl) < 0.005, (c['entity'], ta, tl)
    asset.append(['TOTAL ASSETS', '', *amt(ta)])
    exp_rows = [['Cost of materials consumed', '15', *amt(f['materials'])],
                ['Employee benefits expense', '16', *amt(f['employee'])],
                ['Finance costs', '17', *amt(f['interest'])],
                ['Depreciation and amortisation', '9', *amt(f['depreciation'])],
                ['Other expenses', '18', *amt(f['other_exp'])]]
    totexp = sum(f[k] for k in ('materials', 'employee', 'interest', 'depreciation', 'other_exp'))
    pbt = f['revenue'] + f['other_income'] - totexp
    pl = [['', 'Note', 'FY 2025-26', 'FY 2024-25'],
          ['I. Revenue from Operations', '1', *amt(f['revenue'])],
          ['II. Other Income', '1', *amt(f['other_income'])],
          ['III. Total Income (I + II)', '', *amt(f['revenue'] + f['other_income'])],
          ['IV. Expenses', '', '', ''], *exp_rows,
          ['Total Expenses', '', *amt(totexp)],
          ['V. Profit Before Tax (III - IV)', '', *amt(pbt)],
          ['VI. Tax Expense (Current Tax)', '', *amt(f['tax'])],
          ['VII. Profit After Tax (V - VI)', '', *amt(pbt - f['tax'])]]
    flow = hdr + [sub, Spacer(1, 10), Paragraph(f'<b>Balance Sheet as at 31 March 2026 ({E})</b>', SS['Heading2']),
                  Paragraph('<b>EQUITY AND LIABILITIES</b>', SS['Normal']), table(liab, W, [len(liab) - 1], True),
                  Spacer(1, 8), Paragraph('<b>ASSETS</b>', SS['Normal']), table(asset, W, [len(asset) - 1]),
                  Spacer(1, 6), Paragraph(c['bs_note'], SS['Italic']), PageBreak()]
    flow += hdr + [sub, Spacer(1, 10), Paragraph(f'<b>Statement of Profit and Loss for the year ended 31 March 2026 ({E})</b>', SS['Heading2']),
                   table(pl, W, [3, 10, 11, 12], True), Spacer(1, 10), Paragraph(c['pl_note'], SS['Italic'])]
    build(path, flow)


def gstr3b(path, c, month_idx, value_lakh):
    m = month_idx
    taxable = L(value_lakh)
    rate = c['gst_rate']
    tax = taxable * rate / 2
    rows = [['Nature of Supplies', 'Total Taxable value', 'Integrated Tax', 'Central Tax', 'State/UT Tax', 'Cess'],
            ['(a) Outward taxable supplies (other than zero rated, nil rated and exempted)', f'{taxable:.2f}', '0.00', f'{tax:.2f}', f'{tax:.2f}', '0.00'],
            ['(b) Outward taxable supplies (zero rated)', '0.00', '0.00', '0.00', '0.00', '0.00'],
            ['(c) Other outward supplies (nil rated, exempted)', f'{c["gst_exempt"]:.2f}', '', '', '', ''],
            ['(d) Inward supplies (liable to reverse charge)', '0.00', '0.00', '0.00', '0.00', '0.00'],
            ['(e) Non-GST outward supplies', '0.00', '', '', '', '']]
    t = Table(rows, colWidths=[200, 70, 55, 55, 55, 40])
    t.setStyle(TableStyle([('FONTSIZE', (0, 0), (-1, -1), 7.5), ('GRID', (0, 0), (-1, -1), 0.4, colors.grey), ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#DCE6F5')),
                           ('ALIGN', (1, 0), (-1, -1), 'RIGHT')]))
    flow = [Paragraph('<b>Form GSTR-3B</b>', SS['Title']), Paragraph('[See rule 61(5)] (FICTIONAL SAMPLE - NOT A REAL RETURN)', SS['Normal']), Spacer(1, 6),
            table([['Year', f'2026-27'], ['Period', calendar.month_name[m]], ['GSTIN of the supplier', c['gstin']], ['Legal name of the registered person', c['entity']]], [200, 300]),
            Spacer(1, 8), Paragraph('<b>3.1 Details of Outward Supplies and inward supplies liable to reverse charge</b>', SS['Normal']), Spacer(1, 4), t,
            Spacer(1, 10), Paragraph('Verification: I hereby solemnly affirm and declare that the information given herein above is true and correct (sample).', SS['Italic'])]
    build(path, flow)


def loan_stmt(path, c, ln):
    rows = [['Date', 'Particulars', 'Debit', 'Credit', 'Balance']]
    bal = ln['outstanding'] + ln['emi_p'] * 3
    for i, (d, p) in enumerate([('01-Jan-2026', 'EMI'), ('01-Feb-2026', 'EMI'), ('01-Mar-2026', 'EMI')]):
        interest = bal * ln['rate'] / 1200
        rows.append([d, f'{p} - principal Rs {inr(ln["emi_p"])} interest Rs {inr(interest)}', inr(ln['emi_p'] + interest), '', inr(bal - ln['emi_p'])])
        bal -= ln['emi_p']
    flow = [Paragraph(f'<b>{ln["bank"]} - Loan Account Statement</b>', SS['Title']), Paragraph('FICTIONAL SAMPLE FOR TESTING - NOT A REAL STATEMENT', SS['Normal']), Spacer(1, 8),
            Paragraph(f'Borrower: {c["entity"]}<br/>Bank: {ln["bank"]}<br/>Facility: {ln["facility"]}<br/>Loan account no: {ln["acct"]}<br/>'
                      f'Sanctioned amount: Rs {inr(ln["sanctioned"])}<br/>Rate of interest: {ln["rate"]}% p.a. (floating)<br/>'
                      f'Original tenor: {ln["orig"]} months<br/>Remaining tenor: {ln["months"]} months<br/>'
                      f'Outstanding principal as on 31-Mar-2026: Rs {inr(ln["outstanding"])}<br/>Security: {ln["security"]}', SS['Normal']),
            Spacer(1, 10), table(rows, [70, 220, 70, 60, 80], head=True)]
    build(path, flow)


CASES = {
 'Case1_Zuari_Coastal_Foods_Pvt_Ltd': dict(
    entity='Zuari Coastal Foods Private Limited', constitution='Private limited company',
    id_line='CIN: U15490GA2014PTC008877 | Industrial Estate, Verna, Goa - 403722', gstin='30AAFCZ1234F1Z5', gst_rate=0.05, gst_exempt=0.0,
    cap_label="Share Capital (6,00,000 equity shares of Rs.10 each)", prev_ratio=0.9, curr_mat=24.0,
    bs_note='Term loans include current maturities of Rs 24.00 lakh. Cash credit limit is secured by hypothecation of stock and debtors.',
    pl_note='Fictional sample figures for software testing only.',
    fs=dict(revenue=1240.0, other_income=8.5, materials=812.0, employee=118.0, other_exp=96.5, depreciation=31.0, interest=19.0, tax=43.29,
            capital=60.0, reserves=407.0, term_loans=96.0, cc=90.0, unsecured=0.0, creditors=105.0, other_liab=62.0,
            fixed_assets=340.0, other_nca=22.0, inventory=160.0, debtors=215.0, cash=55.0, other_ca=28.0),
    gst=[101.2, 104.8, 98.6, 102.3, 109.5, 112.4, 108.9],
    loans=[dict(bank='Goa Mercantile Bank', facility='Term Loan - Plant and machinery', acct='XXXX4471', sanctioned=L(110), outstanding=L(62), rate=10.25, orig=84, months=42, emi_p=L(1.48), security='Hypothecation of machinery'),
           dict(bank='Konkan Cooperative Bank', facility='Term Loan - Cold storage', acct='XXXX9023', sanctioned=L(50), outstanding=L(34), rate=9.75, orig=60, months=28, emi_p=L(1.21), security='Mortgage of cold storage building')],
    ),
 'Case2_Pereira_Bakery_and_Cafe_Proprietorship': dict(
    entity='Pereira Bakery and Cafe (Proprietor: A. Pereira)', constitution='Proprietorship',
    id_line='Proprietary concern | Margao, Goa - 403601', gstin='30AAAPP5678K1Z9', gst_rate=0.05, gst_exempt=0.0,
    cap_label="Proprietor's Capital Account", prev_ratio=0.88, curr_mat=7.0,
    bs_note="Capital account is after drawings for the year. Term loan includes current maturities of Rs 7.00 lakh.",
    pl_note='Fictional sample figures for software testing only.',
    fs=dict(revenue=214.0, other_income=1.2, materials=118.0, employee=32.0, other_exp=21.0, depreciation=6.5, interest=3.8, tax=4.1,
            capital=58.0, reserves=0.0, term_loans=28.0, cc=15.0, unsecured=8.0, creditors=12.0, other_liab=6.0,
            fixed_assets=72.0, other_nca=5.0, inventory=14.0, debtors=18.0, cash=14.0, other_ca=4.0),
    gst=[18.6, 19.1, 18.2, 19.4, 20.3, 21.5, 20.8],
    loans=[dict(bank='Margao Urban Co-operative Bank', facility='Term Loan - Oven and kitchen equipment', acct='XXXX3318', sanctioned=L(40), outstanding=L(28), rate=11.0, orig=72, months=40, emi_p=L(0.70), security='Hypothecation of equipment')],
    ),
}

if __name__ == '__main__':
    for name, c in CASES.items():
        os.makedirs(name, exist_ok=True)
        statements(f'{name}/1_Financial_Statements_FY2025-26.pdf', c)
        for i, v in enumerate(c['gst']):
            gstr3b(f'{name}/2_GSTR-3B_2026-{4 + i:02d}_{calendar.month_abbr[4 + i]}.pdf', c, 4 + i, v)
        for i, ln in enumerate(c['loans'], 1):
            loan_stmt(f'{name}/3_Loan_Statement_{i}_{ln["bank"].split()[0]}.pdf', c, ln)
    print('done')
