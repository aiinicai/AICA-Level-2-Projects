from __future__ import annotations

import io
from typing import Any

import pandas as pd


def exposure_workbook(exposures: list[dict[str, Any]], vendors: dict[str, dict[str, Any]]) -> bytes:
    rows = []
    for ex in exposures:
        v = vendors.get(str(ex.get("vendor_id")), {})
        rows.append(
            {
                "Vendor": v.get("name", ""),
                "MSME Category": v.get("category", ""),
                "Days Overdue": ex.get("days_overdue"),
                "Threshold Days": ex.get("threshold_days"),
                "Outstanding": ex.get("outstanding"),
                "Indicative Disallowance": ex.get("indicative_disallowance"),
                "Rule": ex.get("rule_key"),
            }
        )
    df = pd.DataFrame(rows)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="43B_h_Exposure", index=False)
    return buf.getvalue()


def reminder_email_body(
    client_name: str,
    lines: list[dict[str, Any]],
) -> tuple[str, str]:
    subject = f"MSME payment compliance reminder — {client_name}"
    body_lines = [
        f"Dear {client_name},",
        "",
        "Under Section 43B(h) of the Income-tax Act, amounts due to MSME suppliers beyond "
        "the statutory timeline may face disallowance. The following MSME vendors remain overdue:",
        "",
    ]
    for line in lines:
        body_lines.append(
            f"- {line.get('vendor_name')}: ₹{line.get('outstanding', 0):,.2f} "
            f"({line.get('days_overdue')} days overdue; threshold {line.get('threshold_days')} days)"
        )
    body_lines.extend(
        [
            "",
            "Please arrange payment or confirm disputed amounts at the earliest.",
            "",
            "This is an automated draft for your review—not legal advice.",
            "",
            "Regards,",
            "Tax Compliance Platform",
        ]
    )
    return subject, "\n".join(body_lines)