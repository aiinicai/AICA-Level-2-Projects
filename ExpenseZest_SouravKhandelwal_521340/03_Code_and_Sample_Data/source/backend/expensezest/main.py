"""ExpenseZest application: JSON API under /api, and the React interface for every other path."""
from __future__ import annotations

import logging

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .api import admin, ap, auth, dashboard, reports
from .config import COOKIE_SECURE, FRONTEND_DIST, SECRET_KEY, SESSION_MAX_AGE
from .security import LoginRequired, PasswordChangeRequired, csrf_protect

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="ExpenseZest", docs_url=None, redoc_url=None, openapi_url=None,
              dependencies=[Depends(csrf_protect)])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY, session_cookie="ez_session",
                   max_age=SESSION_MAX_AGE, same_site="lax", https_only=COOKIE_SECURE)

for module in (auth, reports, ap, admin, dashboard):
    app.include_router(module.router)


@app.exception_handler(LoginRequired)
async def _login_required(request: Request, exc: LoginRequired):
    return JSONResponse({"detail": "Please sign in.", "code": "login_required"}, status_code=401)


@app.exception_handler(PasswordChangeRequired)
async def _pw_change(request: Request, exc: PasswordChangeRequired):
    return JSONResponse({"detail": "Please change your password.", "code": "password_change_required"},
                        status_code=403)


@app.exception_handler(RequestValidationError)
async def _validation(request: Request, exc: RequestValidationError):
    msgs = []
    for e in exc.errors():
        loc = ".".join(str(p) for p in e.get("loc", [])[1:]) or "request"
        msgs.append(f"{loc}: {e.get('msg')}")
    return JSONResponse({"detail": {"problems": msgs}}, status_code=422)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


# ------------------------------------------------------------------ React interface

if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Not found.")
    candidate = (FRONTEND_DIST / path).resolve()
    if path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
        return FileResponse(candidate)
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return HTMLResponse("<h1>ExpenseZest</h1><p>The interface has not been built yet. "
                        "Run <code>start.ps1</code> from the ExpenseZest folder.</p>", status_code=503)
