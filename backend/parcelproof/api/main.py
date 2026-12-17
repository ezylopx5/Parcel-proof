"""FastAPI application. Run: uvicorn parcelproof.api.main:app --host 127.0.0.1 --port 8000"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from parcelproof.api import errors
from parcelproof.api.routers import auth, cases, media, notifications, orders, review, sessions, verify
from parcelproof.core import db, keys
from parcelproof.core.config import settings
from parcelproof.core.logs import setup_logging


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = settings()
    setup_logging("api", s.logs_dir)
    with db.session_scope() as conn:
        db.init_db(conn)
    keys.signing_key()
    keys.token_secret()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="ParcelProof API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings().cors_origins,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type", "X-Chunk-Sha256", "X-Chunk-Kind", "X-Chunk-Segment",
                       "X-Chunk-Step"],
    )
    errors.install(app)
    for r in (auth.router, orders.router, sessions.router, cases.router, review.router, notifications.router,
              media.router, verify.router):
        app.include_router(r)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict:
        return {"ok": True}

    return app


app = create_app()
