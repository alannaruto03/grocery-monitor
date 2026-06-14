"""FastAPI application: JSON API for the dashboard plus static file serving.

The polling loop is started/stopped via the lifespan handler so a single
`uvicorn` process runs both the sensor poller and the web server.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import Database
from .models import AppConfig
from .poller import Poller

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def create_app(config: AppConfig) -> FastAPI:
    db = Database(config.database.path)
    db.sync_slots(config.slots)
    poller = Poller(config, db)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        poller.start()
        try:
            yield
        finally:
            await poller.stop()
            db.close()

    app = FastAPI(title="Grocery Monitor", version="0.1.0", lifespan=lifespan)
    # Stash for tests / introspection.
    app.state.config = config
    app.state.db = db
    app.state.poller = poller

    @app.get("/api/slots")
    def get_slots():
        # Prefer the live in-memory cache; fall back to configured slots before
        # the first poll completes.
        if poller.latest:
            return [s.model_dump() for s in poller.latest.values()]
        return [
            {
                "id": s.id,
                "name": s.name,
                "unit": s.unit,
                "percent": None,
                "net_grams": None,
                "gross_grams": None,
                "estimated_quantity": None,
                "low_threshold_pct": s.low_threshold_pct,
                "below_threshold": False,
                "last_ts": None,
            }
            for s in config.slots
        ]

    @app.get("/api/slots/{slot_id}/history")
    def get_history(slot_id: str, hours: float = Query(24.0, gt=0, le=24 * 365)):
        if slot_id not in {s.id for s in config.slots}:
            raise HTTPException(status_code=404, detail=f"unknown slot: {slot_id}")
        return [p.model_dump() for p in db.history(slot_id, hours=hours)]

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "slots": len(config.slots),
            "last_poll_ts": poller.last_poll_ts,
            "poller_running": poller.last_poll_ts is not None,
        }

    @app.get("/")
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    return app
