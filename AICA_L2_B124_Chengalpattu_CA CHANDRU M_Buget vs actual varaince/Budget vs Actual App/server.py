"""Web server for the Budget vs Actual app (FastAPI). All maths lives in src/; this file is routing only.

Run:  python app.py       (or: uvicorn server:app --port 8501)
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path

import pandas as pd
from fastapi import Body, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from src import export, qa_llm as QL, scenarios as S, views as W
from src.store import Store, default_path
from src.workspace import KINDS, Workspace, api_key

ROOT = Path(__file__).parent
WEB = ROOT / "web"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

app = FastAPI(title="Budget vs Actual", docs_url=None, redoc_url=None)
_db = default_path(ROOT)
app.state.ws = Workspace(ROOT / "data", Store(_db) if _db else None)
app.state.llm = None  # tests may inject a fake language model: callable(system, user, key) -> str


def ws_of(request: Request) -> Workspace:
    return request.app.state.ws


def need_ready(ws: Workspace) -> None:
    if not ws.ready:
        raise HTTPException(409, "Upload a Budget and an Actuals file first.")


def model_of(ws: Workspace, body: dict):
    need_ready(ws)
    st, flags = W.settings_from(body.get("s") or {}, ws)
    return ws.model(st), flags


def key_for_llm() -> str | None:
    return api_key(ROOT / ".streamlit" / "secrets.toml")


@app.exception_handler(ValueError)
async def _value_error(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=400)


@app.exception_handler(KeyError)
async def _key_error(_: Request, exc: KeyError) -> JSONResponse:
    return JSONResponse({"error": f"Unknown item: {exc}"}, status_code=400)


# --------------------------------------------------------------------------------------- pages and assets
@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/vendor/plotly.min.js")
def plotly_js() -> FileResponse:
    import plotly

    p = Path(plotly.__file__).parent / "package_data" / "plotly.min.js"
    return FileResponse(p, media_type="application/javascript", headers={"Cache-Control": "max-age=86400"})


app.mount("/static", StaticFiles(directory=WEB), name="static")


# --------------------------------------------------------------------------------------- data
@app.get("/api/state")
def state(request: Request) -> dict:
    out = W.v_state(ws_of(request))
    out["llm"] = bool(key_for_llm() or request.app.state.llm)
    return out


@app.post("/api/sample")
def sample(request: Request) -> dict:
    ws = ws_of(request)
    if not ws.has_sample_files():
        raise HTTPException(404, "The data folder has no sample files.")
    ws.load_sample()
    return W.v_state(ws)


@app.post("/api/clear")
def clear(request: Request) -> dict:
    ws = ws_of(request)
    ws.clear()
    return W.v_state(ws)


@app.post("/api/files/{kind}")
async def upload(kind: str, request: Request, file: UploadFile = File(...)) -> dict:
    if kind not in KINDS:
        raise HTTPException(404, "Unknown file type.")
    ws = ws_of(request)
    content = await file.read()
    if not content:
        raise HTTPException(400, "The file is empty.")
    ws.set_file(kind, file.filename or kind, content)
    return W.v_state(ws)


@app.post("/api/files/{kind}/mapping")
def remap(kind: str, request: Request, body: dict = Body(...)) -> dict:
    ws = ws_of(request)
    if kind not in ws.slots:
        raise HTTPException(404, "File not loaded.")
    ws.set_mapping(kind, body.get("mapping") or {}, body.get("sheet"))
    return W.v_state(ws)


@app.delete("/api/files/{kind}")
def remove(kind: str, request: Request) -> dict:
    ws = ws_of(request)
    ws.remove(kind)
    return W.v_state(ws)


# --------------------------------------------------------------------------------------- views
@app.post("/api/view/{name}")
def view(name: str, request: Request, body: dict = Body(...)) -> dict:
    ws = ws_of(request)
    m, flags = model_of(ws, body)
    p = {**(body.get("p") or {}), "unit": flags["unit"]}
    if name == "summary":
        return W.v_summary(ws, m, p)
    if name == "costcentre":
        return W.v_costcentre(m, p)
    if name == "gl":
        return W.v_gl(m, p)
    if name == "trend":
        return W.v_trend(m, p)
    if name == "forecast":
        return W.v_forecast(ws, m, p, flags)
    if name == "fy1":
        return W.v_fy1(ws, m, p)
    if name == "dq":
        return W.v_dq(ws, m)
    if name == "audit":
        return W.v_audit(ws, m)
    raise HTTPException(404, "Unknown view.")


@app.post("/api/line")
def line(request: Request, body: dict = Body(...)) -> dict:
    ws = ws_of(request)
    m, _ = model_of(ws, body)
    p = body.get("p") or {}
    return W.v_line_trend(m, p.get("entity", ""), p.get("cost_centre", ""), p.get("gl_code", ""))


# --------------------------------------------------------------------------------------- forecast overrides, FY+1 inputs
@app.post("/api/overrides")
def overrides(request: Request, body: dict = Body(...)) -> dict:
    ws = ws_of(request)
    with ws.lock:
        for k, v in (body.get("set") or {}).items():
            if v is None or v == "":
                ws.overrides.pop(k, None)
            else:
                ws.overrides[k] = float(v)
        if body.get("clear"):
            ws.overrides.clear()
        ws.save_state()
        ws.log("Forecast overrides changed", set={k: v for k, v in (body.get("set") or {}).items()}, cleared_all=bool(body.get("clear")), now_active=len(ws.overrides))
    return {"count": len(ws.overrides)}


@app.post("/api/fy1/assumptions")
def fy1_assumptions(request: Request, body: dict = Body(...)) -> dict:
    ws = ws_of(request)
    m, _ = model_of(ws, body)
    with ws.lock:
        ws.ensure_fy1(m)
        W.set_assumptions(ws, body.get("p") or {})
        ws.save_state()
        ws.log("FY+1 assumptions changed", scenario=ws.active_scenario, values=body.get("p") or {})
    return {"ok": True}


@app.post("/api/fy1/grid")
def fy1_grid(request: Request, body: dict = Body(...)) -> dict:
    ws = ws_of(request)
    m, _ = model_of(ws, body)
    with ws.lock:
        ws.ensure_fy1(m)
        W.set_grid(ws, (body.get("p") or {}).get("rows") or [])
        ws.save_state()
        ws.log("FY+1 driver grid changed", scenario=ws.active_scenario, rows=len((body.get("p") or {}).get("rows") or []))
    return {"ok": True}


@app.post("/api/fy1/scenario")
def fy1_scenario(request: Request, body: dict = Body(...)) -> dict:
    ws = ws_of(request)
    m, _ = model_of(ws, body)
    p = body.get("p") or {}
    with ws.lock:
        ws.ensure_fy1(m)
        action, name = p.get("action"), (p.get("name") or "").strip()
        if action == "select" and name in ws.scenarios:
            ws.active_scenario = name
        elif action == "save" and name:
            ws.scenarios[name] = S.Scenario(name, ws.scenarios[ws.active_scenario].assumptions)
            ws.active_scenario = name
        elif action == "delete" and name in ws.scenarios and len(ws.scenarios) > 1:
            del ws.scenarios[name]
            ws.active_scenario = next(iter(ws.scenarios))
        elif action == "upload":
            loaded = S.loads(p.get("text") or "")
            ws.scenarios = {k: S.Scenario(k, v.assumptions, [], v.notes) for k, v in loaded.items()}
            first = next((v.driver_grid for v in loaded.values() if v.driver_grid), None)
            if first:
                from src import budget_build as BB

                inp, _ = ws.ensure_fy1(m)
                ws.driver_grid = BB._align_grid(S.records_to_grid(first), inp.fye, ws.headcount is not None, ws.volume is not None)
            ws.active_scenario = next(iter(ws.scenarios))
        ws.save_state()
        ws.log("FY+1 scenario " + str(action), name=name or ws.active_scenario)
    return {"ok": True}


# --------------------------------------------------------------------------------------- ask
@app.get("/api/ask/library")
def ask_library() -> list[dict]:
    return W.library()


@app.post("/api/ask")
def ask(request: Request, body: dict = Body(...)) -> dict:
    ws = ws_of(request)
    m, flags = model_of(ws, body)
    p = body.get("p") or {}
    key = key_for_llm()
    llm = request.app.state.llm or ((lambda s, u, k: QL.call_anthropic(s, u, k, os.environ.get("ANTHROPIC_MODEL", QL.DEFAULT_MODEL))) if key else None)
    with ws.lock:
        res = W.run_question(ws, m, flags["unit"], p.get("qid"), (p.get("text") or "").strip() or None, key, llm)
        ws.log("Analyst question", qid=p.get("qid"), text=(p.get("text") or "")[:200] or None)
        return W.result_json(res, len(ws.chat) - 1)


@app.get("/api/chat")
def chat(request: Request) -> dict:
    ws = ws_of(request)
    return {"items": [W.result_json(r, i) for i, r in enumerate(ws.chat)], "report_count": len(ws.report)}


@app.post("/api/chat/clear")
def chat_clear(request: Request) -> dict:
    ws = ws_of(request)
    ws.chat.clear()
    return {"ok": True}


@app.post("/api/report/add")
def report_add(request: Request, body: dict = Body(...)) -> dict:
    ws = ws_of(request)
    i = int(body.get("i", -1))
    if not 0 <= i < len(ws.chat):
        raise HTTPException(404, "No such answer.")
    r = ws.chat[i]
    item = dict(question=r.question, label=r.label, filters=r.filters, text=r.text, table=r.table)
    if not any(x["question"] == item["question"] and x["text"] == item["text"] and x["filters"] == item["filters"] for x in ws.report):
        ws.report.append(item)
    return {"count": len(ws.report)}


# --------------------------------------------------------------------------------------- downloads
def xlsx(data: bytes, name: str) -> Response:
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/export/{what}")
def download(what: str, request: Request, body: dict = Body(...)) -> Response:
    ws = ws_of(request)
    if what in ("workbook", "forecast", "fy1", "audit", "boardpack", "report"):
        ws.log("Export: " + what)
    if what == "table":
        df = pd.DataFrame(body.get("rows") or [])
        name = (body.get("name") or "Data")[:28]
        return xlsx(export.table_xlsx(df, name), f"{name.replace(' ', '_')}.xlsx")
    if what == "report":
        return xlsx(export.report_workbook(ws.report), "analyst_report.xlsx")
    m, _ = model_of(ws, body)
    if what == "workbook":
        return xlsx(W.workbook_all(ws, m), f"variance_{m.settings.period:%Y_%m}.xlsx")
    if what == "forecast":
        if m.fye_f is None:
            raise HTTPException(409, m.forecast_msg or "Forecast unavailable.")
        return xlsx(W.forecast_wb(m), "forecast.xlsx")
    if what == "fy1":
        if m.fye_f is None:
            raise HTTPException(409, m.forecast_msg or "Forecast unavailable.")
        return xlsx(W.fy1_wb(ws, m), f"fy1_budget_{ws.active_scenario}.xlsx")
    if what == "audit":
        return xlsx(W.audit_workbook(ws, m), f"audit_{m.settings.period:%Y_%m}.xlsx")
    if what == "boardpack":
        try:
            from src import boardpack as BP
        except ImportError as exc:
            raise HTTPException(501, "The board pack needs python-pptx. In the project folder run:  .venv\\Scripts\\pip install python-pptx  (or python setup.py), then restart.") from exc
        data = BP.build_deck(ws, m, body.get("brand") or {}, body.get("unit") or "lacs")
        ws.log("Board pack generated", period=f"{m.settings.period:%b %Y}", slides=BP.SLIDES)
        return Response(data, media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                        headers={"Content-Disposition": f'attachment; filename="Board_pack_{m.settings.period:%Y_%m}.pptx"'})
    if what == "scenarios":
        m2, _ = model_of(ws, body)
        ws.ensure_fy1(m2)
        return Response(ws.snapshot_scenarios(), media_type="application/json", headers={"Content-Disposition": 'attachment; filename="scenarios.json"'})
    raise HTTPException(404, "Unknown export.")


@app.get("/api/dq/errors/{kind}")
def dq_errors(kind: str, request: Request) -> Response:
    ws = ws_of(request)
    rep = ws.reports.get(kind)
    if rep is None:
        raise HTTPException(404, "No validation report for that file.")
    return Response(rep.error_csv(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{kind}_rejected_rows.csv"'})


_ = (io, json)
