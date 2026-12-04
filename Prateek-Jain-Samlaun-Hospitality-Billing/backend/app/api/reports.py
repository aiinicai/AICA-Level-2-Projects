from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.core.security import CurrentUser, get_current_user
from app.services.pdf import html_to_pdf
from app.services.reports import build_report, to_xlsx
from app.sheets.repository import get_repo

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/{name}")
def get_report(
    name: str,
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    format: str = Query("json", pattern="^(json|xlsx|pdf)$"),
    user: CurrentUser = Depends(get_current_user),
):
    try:
        report = build_report(get_repo(), name, from_date, to_date)
    except ValueError as e:
        raise HTTPException(404, str(e))

    if format == "json":
        return report
    if format == "xlsx":
        data = to_xlsx(report)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'},
        )
    # simple PDF via HTML table
    rows = report.get("rows") or []
    if not rows:
        html = f"<h1>{report.get('name')}</h1><p>No data</p>"
    else:
        headers = list(rows[0].keys())
        thead = "".join(f"<th>{h}</th>" for h in headers)
        body = "".join(
            "<tr>" + "".join(f"<td>{r.get(h, '')}</td>" for h in headers) + "</tr>"
            for r in rows
        )
        html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/>
        <style>body{{font-family:DejaVu Sans,sans-serif;font-size:10px}}
        table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccc;padding:3px}}</style>
        </head><body><h1>{report.get('name')}</h1><table><thead><tr>{thead}</tr></thead>
        <tbody>{body}</tbody></table></body></html>"""
    try:
        pdf = html_to_pdf(html)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'},
    )
