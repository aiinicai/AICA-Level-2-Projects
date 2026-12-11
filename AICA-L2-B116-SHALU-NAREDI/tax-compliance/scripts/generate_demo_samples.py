"""Generate fictional, client-specific files for the local product demo."""

import csv
import shutil
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO_ROOT = ROOT / "fixtures" / "demo"

CLIENTS = {
    "acme-industries": {
        "name": "Acme Industries Pvt Ltd",
        "udyam": {
            "enterprise": "Micro Components Ltd",
            "pan": "BBBBB1111B",
            "number": "UDYAM-MH-12-0000001",
            "category": "Micro",
        },
        "notice_reference": "DEMO-ACME-001",
        "notice_amounts": ("125000", "38000"),
        "ledger": [
            {"deductor_name": "Acme Demo Bank", "deductor_pan": "ABCPD1234E", "tan": "MUMA12345A", "section": "194A", "rate": "10", "amount": "12000", "gross_amount": "120000", "quarter": "Q1", "assessment_year": "2024-25"},
            {"deductor_name": "Acme Demo Services", "deductor_pan": "BCDEF2345G", "tan": "MUMB23456B", "section": "194J", "rate": "2", "amount": "5000", "gross_amount": "50000", "quarter": "Q1", "assessment_year": "2024-25"},
            {"deductor_name": "Acme Demo Logistics", "deductor_pan": "CDEFG3456H", "tan": "MUMC34567C", "section": "194C", "rate": "1", "amount": "3000", "gross_amount": "300000", "quarter": "Q1", "assessment_year": "2024-25"},
        ],
        "form_26as": [
            {"deductor_name": "Acme Demo Bank", "deductor_pan": "ABCPD1234E", "tan": "MUMA12345A", "section": "194A", "amount": "12000", "gross_amount": "120000", "quarter": "Q1", "assessment_year": "2024-25"},
            {"deductor_name": "Acme Demo Services", "deductor_pan": "BCDEF2345G", "tan": "MUMB23456B", "section": "194J", "amount": "5000", "gross_amount": "50000", "quarter": "Q1", "assessment_year": "2024-25"},
            {"deductor_name": "Acme Demo Retail", "deductor_pan": "DEFGH4567J", "tan": "MUMD45678D", "section": "194C", "amount": "1800", "gross_amount": "180000", "quarter": "Q1", "assessment_year": "2024-25"},
        ],
        "ais": [
            {"info_code": "SFT-016", "reporter": "Acme Demo Bank", "amount": "45000", "quarter": "Q1", "description": "Interest income in this synthetic sample"},
        ],
        "tis": [
            {"category": "Business receipts", "amount": "850000"},
            {"category": "Interest income", "amount": "45000"},
        ],
    },
    "bharat-components": {
        "name": "Bharat Components Pvt Ltd",
        "udyam": {
            "enterprise": "Saffron Industrial Fasteners",
            "pan": "FGHJK5555F",
            "number": "UDYAM-GJ-05-0000101",
            "category": "Micro",
        },
        "notice_reference": "DEMO-BHARAT-002",
        "notice_amounts": ("218000", "46000"),
        "payables": [
            ["Saffron Industrial Fasteners", "BC-1001", "2025-10-12", "2025-11-11", "150000", "225", "2100-TRADE-AP", "FGHJK5555F", "27FGHJK5555F1Z1"],
            ["Saffron Industrial Fasteners", "BC-1002", "2026-02-01", "2026-03-03", "25000", "60", "2100-TRADE-AP", "FGHJK5555F", "27FGHJK5555F1Z1"],
            ["Deccan Packworks", "BC-2001", "2025-12-01", "2026-01-15", "110000", "100", "2100-TRADE-AP", "KLMNO7777K", "27KLMNO7777K1Z2"],
            ["Deccan Packworks", "BC-2002", "2026-05-20", "2026-07-01", "60000", "20", "2100-TRADE-AP", "KLMNO7777K", "27KLMNO7777K1Z2"],
            ["Northstar Office Supply", "BC-3001", "2025-11-01", "2025-12-01", "40000", "130", "2100-TRADE-AP", "PQRST1234P", "27PQRST1234P1Z3"],
            ["Unmatched Sample Supplier", "BC-4001", "2025-10-01", "2025-11-01", "5000", "160", "2100-TRADE-AP", "VWXYZ6789V", "27VWXYZ6789V1Z8"],
        ],
        "ledger": [
            {"deductor_name": "Bharat Demo Finance", "deductor_pan": "DEFGH4567J", "tan": "AHMD12345B", "section": "194A", "rate": "10", "amount": "18000", "gross_amount": "180000", "quarter": "Q2", "assessment_year": "2024-25"},
            {"deductor_name": "Bharat Demo Engineering", "deductor_pan": "EFGHI5678K", "tan": "AHME23456C", "section": "194J", "rate": "2", "amount": "7200", "gross_amount": "72000", "quarter": "Q2", "assessment_year": "2024-25"},
            {"deductor_name": "Bharat Demo Transport", "deductor_pan": "FGHIJ6789L", "tan": "AHMF34567D", "section": "194C", "rate": "1", "amount": "4500", "gross_amount": "450000", "quarter": "Q2", "assessment_year": "2024-25"},
        ],
        "form_26as": [
            {"deductor_name": "Bharat Demo Finance", "deductor_pan": "DEFGH4567J", "tan": "AHMD12345B", "section": "194A", "amount": "18000", "gross_amount": "180000", "quarter": "Q2", "assessment_year": "2024-25"},
            {"deductor_name": "Bharat Demo Engineering", "deductor_pan": "EFGHI5678K", "tan": "AHME23456C", "section": "194J", "amount": "7200", "gross_amount": "72000", "quarter": "Q2", "assessment_year": "2024-25"},
            {"deductor_name": "Bharat Demo Consultancy", "deductor_pan": "GHIJK7890M", "tan": "AHMG45678E", "section": "194J", "amount": "15000", "gross_amount": "150000", "quarter": "Q2", "assessment_year": "2024-25"},
        ],
        "ais": [
            {"info_code": "SFT-016", "reporter": "Bharat Demo Bank", "amount": "32000", "quarter": "Q2", "description": "Interest income in this synthetic sample"},
        ],
        "tis": [
            {"category": "Contract receipts", "amount": "1250000"},
            {"category": "Interest income", "amount": "32000"},
        ],
    },
    "narmada-textiles": {
        "name": "Narmada Textiles Pvt Ltd",
        "udyam": {
            "enterprise": "Riverloom Textiles",
            "pan": "LMNOP8888L",
            "number": "UDYAM-MP-23-0000201",
            "category": "Micro",
        },
        "notice_reference": "DEMO-NARMADA-003",
        "notice_amounts": ("97000", "21500"),
        "payables": [
            ["Riverloom Textiles", "NT-1001", "2025-12-01", "2026-01-01", "220000", "175", "2100-TRADE-AP", "LMNOP8888L", "24LMNOP8888L1Z4"],
            ["Riverloom Textiles", "NT-1002", "2026-04-15", "2026-05-15", "38000", "40", "2100-TRADE-AP", "LMNOP8888L", "24LMNOP8888L1Z4"],
            ["Narmada Dye House", "NT-2001", "2025-11-15", "2025-12-30", "95000", "125", "2100-TRADE-AP", "MNOPQ9999M", "24MNOPQ9999M1Z5"],
            ["Narmada Dye House", "NT-2002", "2026-06-01", "2026-07-15", "54000", "35", "2100-TRADE-AP", "MNOPQ9999M", "24MNOPQ9999M1Z5"],
            ["General Logistics", "NT-3001", "2025-12-01", "2026-01-01", "29000", "150", "2100-TRADE-AP", "NOPQR1234N", "24NOPQR1234N1Z6"],
        ],
        "ledger": [
            {"deductor_name": "Narmada Demo Bank", "deductor_pan": "GHIJK7890M", "tan": "BHOP12345C", "section": "194A", "rate": "10", "amount": "9000", "gross_amount": "90000", "quarter": "Q3", "assessment_year": "2024-25"},
            {"deductor_name": "Narmada Demo Design", "deductor_pan": "HIJKL8901N", "tan": "BHOP23456D", "section": "194J", "rate": "10", "amount": "8000", "gross_amount": "80000", "quarter": "Q3", "assessment_year": "2024-25"},
            {"deductor_name": "Narmada Demo Freight", "deductor_pan": "IJKLM9012P", "tan": "BHOP34567E", "section": "194C", "rate": "1", "amount": "6200", "gross_amount": "620000", "quarter": "Q3", "assessment_year": "2024-25"},
        ],
        "form_26as": [
            {"deductor_name": "Narmada Demo Bank", "deductor_pan": "GHIJK7890M", "tan": "BHOP12345C", "section": "194A", "amount": "9000", "gross_amount": "90000", "quarter": "Q3", "assessment_year": "2024-25"},
            {"deductor_name": "Narmada Demo Design", "deductor_pan": "HIJKL8901N", "tan": "BHOP23456D", "section": "194J", "amount": "8000", "gross_amount": "80000", "quarter": "Q3", "assessment_year": "2024-25"},
            {"deductor_name": "Narmada Demo Vendor", "deductor_pan": "JKLMN0123Q", "tan": "BHOP45678F", "section": "194C", "amount": "2200", "gross_amount": "220000", "quarter": "Q3", "assessment_year": "2024-25"},
        ],
        "ais": [
            {"info_code": "SFT-016", "reporter": "Narmada Demo Bank", "amount": "27000", "quarter": "Q3", "description": "Interest income in this synthetic sample"},
        ],
        "tis": [
            {"category": "Textile sales", "amount": "2100000"},
            {"category": "Interest income", "amount": "27000"},
        ],
    },
}

PAYABLE_HEADERS = [
    "Vendor Name",
    "Invoice No",
    "Invoice Date",
    "Due Date",
    "Outstanding",
    "Overdue Days",
    "GL Account",
    "PAN",
    "GSTIN",
]

LEDGER_HEADERS = [
    "deductor_name",
    "deductor_pan",
    "tan",
    "section",
    "rate",
    "amount",
    "gross_amount",
    "quarter",
    "assessment_year",
]
FORM_26AS_HEADERS = [
    "deductor_name",
    "deductor_pan",
    "tan",
    "section",
    "amount",
    "gross_amount",
    "quarter",
    "assessment_year",
]
AIS_HEADERS = ["info_code", "reporter", "amount", "quarter", "description"]
TIS_HEADERS = ["category", "amount"]


def _write_csv(path: Path, headers: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def _escape_pdf_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _write_text_pdf(path: Path, lines: list[str]) -> None:
    wrapped = []
    for line in lines:
        wrapped.extend(textwrap.wrap(line, width=88) if line else [""])
    commands = ["BT", "/F1 10 Tf", "50 750 Td", "14 TL"]
    for line in wrapped:
        commands.append(f"({_escape_pdf_string(line)}) Tj")
        commands.append("T*")
    commands.append("ET")
    stream = "\n".join(commands).encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
        + stream
        + b"\nendstream",
    ]

    document = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, content in enumerate(objects, start=1):
        offsets.append(len(document))
        document.extend(f"{index} 0 obj\n".encode("ascii"))
        document.extend(content)
        document.extend(b"\nendobj\n")
    xref_offset = len(document)
    document.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    document.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        document.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    document.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(document)


def _make_notice(client: dict[str, object]) -> list[str]:
    amount_one, amount_two = client["notice_amounts"]
    name = client["name"]
    reference = client["notice_reference"]
    return [
        "SYNTHETIC DEMONSTRATION NOTICE - NOT A GOVERNMENT COMMUNICATION",
        "",
        f"Client: {name}",
        f"Scenario reference: {reference}",
        "Tax period: FY 2024-25",
        "Scenario type: DRC-01 classification example only",
        "",
        "This fictional document is for software demonstration only. It is not",
        "issued by a tax authority and is not a real notice or demand.",
        "",
        f"Allegation No. 1: Difference in input tax credit claimed in GSTR-3B",
        f"compared with the synthetic purchase details listed for GSTR-2B.",
        f"Amount under review: INR {amount_one}. Please review the sample records",
        "and provide supporting invoices for this demonstration scenario.",
        "",
        f"Allegation No. 2: Clarification requested for selected invoice entries",
        "and their reporting period. This is a fictional example for testing",
        f"the review workflow. Amount under review: INR {amount_two}.",
        "",
        "No filing action is performed by this document or the application.",
        "A qualified professional must review any real tax notice and response.",
    ]


def _make_udyam_sheet(client: dict[str, object]) -> list[str]:
    details = client["udyam"]
    return [
        "SYNTHETIC UDYAM INFORMATION SHEET",
        "NOT AN OFFICIAL CERTIFICATE - FOR SOFTWARE DEMONSTRATION ONLY",
        "",
        f"Enterprise Name: {details['enterprise']}",
        f"PAN: {details['pan']}",
        f"Udyam Registration Number: {details['number']}",
        f"Enterprise Classification: {details['category']}",
        "",
        "All business names and identifiers on this sheet are fictional samples.",
        "This document is not issued or certified by any government authority.",
    ]


def main() -> None:
    for slug, client in CLIENTS.items():
        folder = DEMO_ROOT / slug
        folder.mkdir(parents=True, exist_ok=True)
        if slug == "acme-industries":
            shutil.copyfile(ROOT / "fixtures" / "sample_payables.csv", folder / "aged_payables.csv")
        else:
            payable_rows = [
                dict(zip(PAYABLE_HEADERS, row, strict=True))
                for row in client["payables"]
            ]
            _write_csv(folder / "aged_payables.csv", PAYABLE_HEADERS, payable_rows)

        _write_text_pdf(folder / "synthetic_gst_notice.pdf", _make_notice(client))
        _write_text_pdf(folder / "synthetic_udyam_information_sheet.pdf", _make_udyam_sheet(client))
        _write_csv(folder / "tds_ledger.csv", LEDGER_HEADERS, client["ledger"])
        _write_csv(folder / "form_26as.csv", FORM_26AS_HEADERS, client["form_26as"])
        _write_csv(folder / "ais.csv", AIS_HEADERS, client["ais"])
        _write_csv(folder / "tis.csv", TIS_HEADERS, client["tis"])
        print(f"Generated synthetic demo files for {client['name']}: {folder.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
