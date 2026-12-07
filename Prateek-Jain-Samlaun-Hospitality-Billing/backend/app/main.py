import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import build_api_router
from app.core.config import get_settings
from app.paths import web_dir

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("samlaun")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.core.config import get_settings
    from app.core.sheets_status import gas_webapp_ok, sheets_mode, sheets_sa_ok, spreadsheet_id
    from app.services import local_store

    cfg = get_settings()
    if cfg.use_supabase():
        try:
            from app.services.supabase_bridge import install_supabase_backend

            install_supabase_backend()
            logger.info("Storage: Supabase (web primary). Google Sheets mirror disabled.")
        except Exception as exc:
            logger.error("Supabase init failed — falling back to local JSON: %s", exc)
            try:
                local_store.ensure_default_users()
            except Exception as e2:
                logger.warning("Could not seed default users: %s", e2)
    try:
        from app.services.mail_reports import start_mail_scheduler

        start_mail_scheduler(300)
    except Exception as exc:
        logger.warning("Mail report scheduler not started: %s", exc)
    if not cfg.use_supabase():
        try:
            local_store.ensure_default_users()
        except Exception as exc:
            logger.warning("Could not seed default users: %s", exc)

        sid = spreadsheet_id()
        mode = sheets_mode()
        if gas_webapp_ok():
            logger.info("Google Sheets two-way sync via Apps Script (mode=%s).", mode)
            try:
                from app.services.sheets_mirror import start_pull_loop

                start_pull_loop(20)
            except Exception as exc:
                logger.warning("Could not start sheets pull loop: %s", exc)
        elif sid and sheets_sa_ok():
            try:
                from app.sheets.bootstrap import bootstrap_sheets

                result = bootstrap_sheets()
                logger.info("Google Sheets bootstrap OK (%s): %s", mode, result)
            except Exception as exc:
                logger.warning("Google Sheets bootstrap failed: %s", exc)
        elif sid:
            logger.warning(
                "SPREADSHEET_ID is set but neither GAS_WEBAPP_URL nor service-account.json "
                "is ready – billing stays local (mode=%s).",
                mode,
            )
        else:
            logger.info("No SPREADSHEET_ID – using local JSON store only.")
    yield


app = FastAPI(
    title="Samlaun Food & Beverages API",
    version="1.0.0",
    description="Room-service & restaurant billing (Supabase web DB / optional Sheets)",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(build_api_router())


@app.get("/s/{token}")
def temp_share_pdf_root(token: str, thermal: bool = True):
    """Guest WhatsApp link (short /s/… URL) — same as /api/public/s/{token}."""
    from app.api.public_bills import get_temp_share_pdf

    return get_temp_share_pdf(token, thermal=thermal)


@app.get("/api/health")
def health():
    from app.core.config import get_settings as _gs

    cfg = _gs()
    storage = "supabase" if cfg.use_supabase() else "local"
    return {"status": "ok", "storage": storage, "web_first": True}


def _mount_frontend() -> None:
    web = web_dir()
    if not (web / "index.html").is_file():
        logger.info("No built frontend at %s (dev mode / API only).", web)
        return

    assets = web / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

    # PWA / other root files from Vite build
    for name in ("favicon.svg", "manifest.webmanifest", "sw.js", "registerSW.js", "workbox-*.js"):
        pass

    @app.get("/")
    def index():
        return FileResponse(web / "index.html")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(404, "Not found")
        # Opaque WhatsApp PDF shares — never serve the SPA shell for /s/{token}
        if full_path.startswith("s/") or full_path == "s":
            token = full_path[2:].strip("/") if full_path.startswith("s/") else ""
            if not token:
                raise HTTPException(404, "Not found")
            from app.api.public_bills import get_temp_share_pdf

            return get_temp_share_pdf(token)
        candidate = (web / full_path).resolve()
        try:
            candidate.relative_to(web.resolve())
        except ValueError:
            raise HTTPException(404, "Not found") from None
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(web / "index.html")

    logger.info("Serving frontend from %s", web)


_mount_frontend()
