from __future__ import annotations

import logging
import threading
from typing import Any

from app.analytics import sync_all
from app.db import SessionLocal, session_scope
from app.jobs import JobContext, enqueue, handler
from app.models import Job

log = logging.getLogger("lbrich.analytics")
INTERVAL_SEC = 6 * 3600


@handler("analytics.sync", queue="sync")
def run_sync(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    with SessionLocal() as db:
        results = sync_all(db, ctx.progress)
    ok = [r for r in results if "error" not in r]
    ctx.progress(100, f"Synced {len(ok)}/{len(results)} channel(s)")
    return {"channels": results}


def _busy() -> bool:
    with session_scope() as db:
        return db.query(Job).filter(Job.type == "analytics.sync", Job.status.in_(["queued", "running"])).count() > 0


def start_scheduler(stop: threading.Event) -> None:
    """Sync shortly after startup, then every 6 hours."""

    def loop():
        if stop.wait(60):
            return
        while not stop.is_set():
            try:
                if not _busy():
                    enqueue("analytics.sync", {"auto": True})
            except Exception:  # noqa: BLE001
                log.exception("scheduled analytics sync failed to start")
            if stop.wait(INTERVAL_SEC):
                return

    threading.Thread(target=loop, name="analytics-scheduler", daemon=True).start()
