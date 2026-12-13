import logging
import mimetypes
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

# Importing pipelines registers their job handlers.
import app.pipelines.images  # noqa: F401
import app.pipelines.lofi  # noqa: F401
import app.pipelines.lofi_make  # noqa: F401
import app.pipelines.music  # noqa: F401
import app.pipelines.publish  # noqa: F401
import app.pipelines.social_publish  # noqa: F401
import app.pipelines.explainer_build  # noqa: F401
import app.pipelines.cinematic  # noqa: F401
import app.claude_writer  # noqa: F401  (script.questions / script.write jobs)
import threading

from app.pipelines.analytics_sync import start_scheduler
from app.config import settings
from app.db import Base, add_missing_columns, engine, session_scope
from app.content import backfill
from app.jobs import recover_interrupted
from app.models import ImageStyle
from app.routers.api import router
from app.styles_seed import BUILTIN_STYLES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _seed_styles() -> None:
    with session_scope() as db:
        for s in BUILTIN_STYLES:
            existing = db.get(ImageStyle, s["id"])
            if existing is None:
                db.add(ImageStyle(builtin=True, **s))
            elif existing.builtin:
                existing.name, existing.category, existing.prompt_template = s["name"], s["category"], s["prompt_template"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    add_missing_columns()
    from app.brands import ensure_brands

    ensure_brands()
    _seed_styles()
    recover_interrupted()
    from app.pipelines.publish import resume_interrupted_uploads

    from app.pipelines.social_publish import fail_interrupted_posts

    fail_interrupted_posts()
    if n := resume_interrupted_uploads():
        logging.getLogger("lbrich").info("Resuming %d interrupted YouTube upload(s)", n)
    made = backfill()
    if made:
        logging.getLogger("lbrich").info("Created %d content records for earlier renders", made)
    stop = threading.Event()
    start_scheduler(stop)
    from app import publishing

    publishing.start(stop)
    yield
    stop.set()
    _exit_soon_if_jobs_running()


def _exit_soon_if_jobs_running(grace: float = 5.0) -> None:
    """Python waits for every job thread before it exits. A Flow job can run for many minutes, and
    while it does a --reload (or Ctrl+C) leaves the backend hung: requests are accepted but never
    answered, so the UI says the backend disconnected. Give jobs a few seconds, then exit anyway;
    the next start marks them "Interrupted by server restart" so they can be run again."""
    import os

    from app.jobs import queue_busy

    busy = [q for q in ("browser", "media", "upload", "sync") if queue_busy(q)]
    if not busy:
        return
    logging.getLogger("lbrich").warning("Stopping with jobs still running on %s: exiting in %.0fs", ", ".join(busy), grace)

    def _bye() -> None:
        import time

        time.sleep(grace)
        os._exit(0)

    threading.Thread(target=_bye, name="exit-watchdog", daemon=True).start()


app = FastAPI(title="LBRich API", version="0.1.0", lifespan=lifespan)
app.include_router(router)
from app.routers.explainers import router as explainers_router  # noqa: E402

app.include_router(explainers_router)
from app.routers.cinematic import router as cinematic_router  # noqa: E402
from app.routers.overview import router as overview_router  # noqa: E402
from app.routers.ideas import router as ideas_router  # noqa: E402

app.include_router(cinematic_router)
app.include_router(overview_router)
app.include_router(ideas_router)
from app.routers.scripts import router as scripts_router  # noqa: E402

app.include_router(scripts_router)
app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")


# ---------------- desktop app (Safari "Add to Dock") ----------------
# Serve the built frontend (`pnpm build` -> ../dist) from this same server, so LBRich has one fixed
# address (http://localhost:8010) that works without the Vite dev server. The Vite dev server
# (port 5173, proxying /api and /media here) keeps working as before.
mimetypes.add_type("application/manifest+json", ".webmanifest")
_DIST = Path(__file__).resolve().parents[2] / "dist"
if _DIST.is_dir():
    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith(("api/", "media/")):
            raise HTTPException(404)
        f = (_DIST / path).resolve()
        if path and f.is_file() and _DIST in f.parents:
            # hashed bundles can be cached forever; index.html must always be fresh
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(f, headers={"Cache-Control": cache})
        return FileResponse(_DIST / "index.html", headers={"Cache-Control": "no-cache"})
