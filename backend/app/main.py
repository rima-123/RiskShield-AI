"""FastAPI application factory. Run with:  uvicorn app.main:app --port 8000"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from . import services
from .config import settings
from .db import SessionLocal, Transaction, init_db
from .routes import VERSION, router

log = logging.getLogger("riskshield")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        n = db.execute(select(func.count()).select_from(Transaction)).scalar() or 0
        if n == 0 and settings.auto_seed:
            log.info("Empty database: seeding synthetic demo data ...")
            stats = services.seed_demo(db)
            log.info("Seeded %s", stats)
        elif n > 0:
            services.ensure_model(db)
    yield


app = FastAPI(
    title="RiskShield AI",
    summary="Detect. Explain. Prevent.  Autonomous financial risk intelligence agent (prototype).",
    description=("Multi-agent financial risk platform: Detection, Risk Assessment, Explanation and Response agents, hybrid "
                 "Isolation Forest + transparent rules scoring, explainability, case management and reports. "
                 "**Prototype using synthetic demonstration data. Not a production-certified banking system. "
                 "Risk scores are indicators, not calibrated fraud probabilities.**"),
    version=VERSION, lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                   allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"], allow_headers=["Content-Type", "Authorization"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return resp


@app.exception_handler(KeyError)
async def key_error_handler(_: Request, exc: KeyError):
    return JSONResponse(status_code=404, content={"detail": f"Not found: {str(exc).strip(chr(39))}"})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error")
    return JSONResponse(status_code=500, content={"detail": "Internal server error. See server logs."})


app.include_router(router)

# ---- optional: serve the built React app (single-container deployment)
_dist: Path = settings.frontend_dist
if _dist.exists() and (_dist / "index.html").exists():
    if (_dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith(("api/", "docs", "redoc", "openapi.json")):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        target = (_dist / full_path).resolve()
        if full_path and target.is_file() and _dist.resolve() in target.parents:
            return FileResponse(target)
        return FileResponse(_dist / "index.html")
