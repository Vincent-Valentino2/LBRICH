"""In-process job runner.

Two queues: `media` (CPU work: audio synth, FFmpeg) and `browser` (a single
thread that owns the Playwright/Flow browser — Playwright's sync API must stay
on one thread). Jobs are persisted in the DB so the UI can poll progress.

Swap point: the `enqueue` signature maps 1:1 onto Celery tasks with
`queue=` routing when we move to Redis/Celery.
"""

from __future__ import annotations

import logging
import threading
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.db import session_scope
from app.models import Job

log = logging.getLogger("lbrich.jobs")

Handler = Callable[["JobContext", dict[str, Any]], dict[str, Any]]
_HANDLERS: dict[str, tuple[str, Handler]] = {}
_POOLS: dict[str, ThreadPoolExecutor] = {
    "media": ThreadPoolExecutor(max_workers=2, thread_name_prefix="media"),
    "browser": ThreadPoolExecutor(max_workers=1, thread_name_prefix="browser"),
    "upload": ThreadPoolExecutor(max_workers=1, thread_name_prefix="upload"),
    "sync": ThreadPoolExecutor(max_workers=1, thread_name_prefix="sync"),
    "write": ThreadPoolExecutor(max_workers=2, thread_name_prefix="write"),  # Claude CLI script writer
}


# How many jobs each queue has waiting or running. Quick calls (like Flow status) must not queue
# behind a long Flow job: they'd hold a web worker for minutes, and once enough of those pile up the
# whole API stops answering (the UI then says the backend disconnected).
_PENDING: dict[str, int] = {q: 0 for q in _POOLS}
_PENDING_LOCK = threading.Lock()


def queue_busy(queue: str = "browser") -> bool:
    with _PENDING_LOCK:
        return _PENDING.get(queue, 0) > 0


def _submit(queue: str, fn: Callable[..., Any], *args: Any):
    with _PENDING_LOCK:
        _PENDING[queue] += 1
    fut = _POOLS[queue].submit(fn, *args)

    def _done(_f) -> None:
        with _PENDING_LOCK:
            _PENDING[queue] -= 1

    fut.add_done_callback(_done)
    return fut


class JobCancelled(BaseException):
    """Raised inside a job when Cancel was pressed. A BaseException, so a job's own `except Exception`
    (e.g. "Veo failed, use a push-in") can't swallow it: the job stops right there."""


_current = threading.local()  # which job this worker thread is running, for check_cancel()


def check_cancel() -> None:
    """Call from long loops: raises JobCancelled once Cancel was pressed for the job on this thread."""
    job_id = getattr(_current, "job_id", None)
    if not job_id:
        return
    try:
        with session_scope() as db:
            job = db.get(Job, job_id)
            stop = bool(job and job.cancel_requested)
    except Exception:  # noqa: BLE001 - a busy database mustn't stop the job
        return
    if stop:
        raise JobCancelled()


def request_cancel(job_id: str) -> str:
    """Queued: cancelled before it starts. Running: stops at its next progress update or check."""
    with session_scope() as db:
        job = db.get(Job, job_id)
        if not job:
            raise KeyError(job_id)
        if job.status == "queued":
            job.status, job.message, job.cancel_requested = "cancelled", "Cancelled before it started", True
        elif job.status == "running":
            job.cancel_requested = True
            job.message = "Stopping…"
        return job.status


def retry(job_id: str) -> Job:
    """Run a finished, failed or cancelled job again with the same settings."""
    with session_scope() as db:
        job = db.get(Job, job_id)
        if not job:
            raise KeyError(job_id)
        job_type, params, project_id = job.type, dict(job.params), job.project_id
    return enqueue(job_type, params, project_id=project_id)


class JobContext:
    def __init__(self, job_id: str, project_id: str | None):
        self.job_id = job_id
        self.project_id = project_id

    def progress(self, value: float, message: str = "") -> None:
        check_cancel()
        # Only a status line for the UI: if the database is busy, skip this update rather than
        # failing a long Flow job halfway (the next update, or the job's end, writes it).
        try:
            with session_scope() as db:
                job = db.get(Job, self.job_id)
                if job:
                    job.progress = max(0.0, min(100.0, value))
                    if message:
                        job.message = message
        except Exception:  # noqa: BLE001
            log.warning("[%s] couldn't save progress (%s); carrying on", self.job_id, message, exc_info=True)
        if message:
            log.info("[%s] %3.0f%% %s", self.job_id, value, message)


def handler(job_type: str, queue: str = "media"):
    def deco(fn: Handler) -> Handler:
        _HANDLERS[job_type] = (queue, fn)
        return fn

    return deco


def enqueue(job_type: str, params: dict[str, Any], project_id: str | None = None) -> Job:
    queue, fn = _HANDLERS[job_type]
    with session_scope() as db:
        job = Job(type=job_type, queue=queue, params=params, project_id=project_id)
        db.add(job)
        db.flush()
        job_id = job.id
    _submit(queue, _run, job_id, fn)
    with session_scope() as db:
        return db.get(Job, job_id)  # type: ignore[return-value]


class BrowserBusy(RuntimeError):
    """The browser thread is running a Flow job; quick calls answer without it instead of waiting."""


def run_on_browser_thread(fn: Callable[[], Any], timeout: float = 90) -> Any:
    """Run a quick callable on the browser thread and wait for it (status, sign-in, open).

    Raises BrowserBusy at once when a job holds the browser thread, and gives up after `timeout`
    seconds, so a web request never waits on a long Flow job."""
    if queue_busy("browser"):
        raise BrowserBusy("Flow is busy with a job right now")
    from concurrent.futures import TimeoutError as FutTimeout

    try:
        return _submit("browser", fn).result(timeout=timeout)
    except FutTimeout as e:
        raise BrowserBusy("Flow didn't answer in time (the Flow window may be stuck)") from e


def _run(job_id: str, fn: Handler) -> None:
    with session_scope() as db:
        job = db.get(Job, job_id)
        assert job
        if job.status == "cancelled" or job.cancel_requested:
            return  # cancelled while it waited in the queue
        job.status = "running"
        params, project_id = dict(job.params), job.project_id
    ctx = JobContext(job_id, project_id)
    _current.job_id = job_id
    try:
        result = fn(ctx, params)
        with session_scope() as db:
            job = db.get(Job, job_id)
            assert job
            job.status, job.progress, job.result = "done", 100, result or {}
            job.message = job.message or "Done"
    except JobCancelled:
        log.info("job %s cancelled", job_id)
        with session_scope() as db:
            job = db.get(Job, job_id)
            assert job
            if job.status != "failed":  # already marked stuck by fail_stale_jobs: keep that message
                job.status, job.message = "cancelled", "Cancelled: what was already finished is kept"
    except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
        log.exception("job %s failed", job_id)
        with session_scope() as db:
            job = db.get(Job, job_id)
            assert job
            job.status = "failed"
            job.error = f"{exc}\n\n{traceback.format_exc(limit=4)}"
            job.message = str(exc)[:500]
    finally:
        _current.job_id = None


STALE_S = 20 * 60  # a Flow (browser) job with no progress update for this long is treated as stuck


def fail_stale_jobs() -> None:
    """A browser job that stopped reporting progress is marked failed (with Retry) instead of showing
    "running" forever. Flow's own watchdog normally stops it sooner; this catches a hung browser call.
    Cancel is requested too, so if the thread ever wakes up it stops instead of carrying on."""
    from datetime import datetime, timedelta, timezone

    cutoff = datetime.now(timezone.utc) - timedelta(seconds=STALE_S)
    try:
        with session_scope() as db:
            for job in db.query(Job).filter(Job.queue == "browser", Job.status == "running"):
                seen = job.updated_at if job.updated_at.tzinfo else job.updated_at.replace(tzinfo=timezone.utc)
                if seen < cutoff:
                    job.status, job.cancel_requested = "failed", True
                    job.message = (f"Stopped: no progress for {STALE_S // 60} minutes (Flow may be stuck). "
                                   "The pictures already made are kept: press Retry to continue from where it stopped.")
    except Exception:  # noqa: BLE001 - never break a job listing over this
        log.warning("couldn't check for stuck jobs", exc_info=True)


def recover_interrupted() -> None:
    """Jobs that were running when the server stopped can't resume — mark them failed."""
    with session_scope() as db:
        for job in db.query(Job).filter(Job.status.in_(["queued", "running"])):
            job.status = "failed"
            job.message = "Interrupted by server restart"
