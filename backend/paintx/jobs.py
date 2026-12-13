"""A queue of background jobs, run one at a time (renders and API batches do not compete).

Each job builds steps of one project. "Build all" just queues one job per project.
"""

from __future__ import annotations

import itertools
import queue
import threading
import time
import traceback
from dataclasses import asdict, dataclass, field
from typing import Optional

from paintx.config import load_channel
from paintx.pipeline import build
from paintx.store import ProjectStore


@dataclass
class Job:
    id: int
    project: str
    steps: list[str]
    draft: bool = False
    force: bool = False
    engine: Optional[str] = None  # pictures: "local" or "gemini" (default: the channel setting)
    keys: Optional[list[str]] = None  # pictures: only these beats
    state: str = "queued"  # queued | running | done | failed | cancelled
    progress: float = 0.0
    message: str = ""
    log: list[str] = field(default_factory=list)
    error: Optional[str] = None
    created: float = field(default_factory=time.time)
    started: Optional[float] = None
    finished: Optional[float] = None
    cancel: bool = False

    def public(self) -> dict:
        d = asdict(self)
        d["log"] = self.log[-40:]
        return d


class Queue:
    def __init__(self) -> None:
        self._q: "queue.Queue[Job]" = queue.Queue()
        self._jobs: dict[int, Job] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if not self._thread:
            self._thread = threading.Thread(target=self._work, daemon=True, name="paintx-jobs")
            self._thread.start()

    def add(self, project: str, steps: list[str], draft: bool = False, force: bool = False,
            engine: Optional[str] = None, keys: Optional[list[str]] = None) -> Job:
        self.start()
        with self._lock:
            for j in self._jobs.values():  # same work already waiting: don't queue it twice
                if (j.project == project and j.state == "queued" and j.steps == steps and j.draft == draft
                        and j.engine == engine and j.keys == keys):
                    return j
            job = Job(next(self._ids), project, steps, draft, force, engine, keys)
            self._jobs[job.id] = job
        self._q.put(job)
        return job

    def cancel(self, jid: int) -> Optional[Job]:
        j = self._jobs.get(jid)
        if j and j.state in ("queued", "running"):
            j.cancel = True
            if j.state == "queued":
                j.state = "cancelled"
        return j

    def list(self, limit: int = 30) -> list[dict]:
        jobs = sorted(self._jobs.values(), key=lambda j: -j.id)[:limit]
        return [j.public() for j in jobs]

    def active_for(self, project: str) -> list[dict]:
        return [j.public() for j in self._jobs.values() if j.project == project and j.state in ("queued", "running")]

    def _work(self) -> None:
        while True:
            job = self._q.get()
            if job.state == "cancelled":
                continue
            job.state, job.started = "running", time.time()

            def progress(f: float, msg: str, job=job) -> None:
                job.progress = round(min(1.0, max(0.0, f)), 3)
                if msg and msg != job.message:
                    job.message = msg
                    job.log.append(msg)

            try:
                build(ProjectStore(job.project), load_channel(), job.steps, draft=job.draft, force=job.force,
                      progress=progress, cancelled=lambda job=job: job.cancel, engine=job.engine, keys=job.keys)
                job.state = "cancelled" if job.cancel else "done"
                job.progress = 1.0
            except Exception as e:  # noqa: BLE001
                job.state, job.error = "failed", str(e)
                job.log.append(f"failed: {e}")
                job.log.append(traceback.format_exc(limit=3))
            finally:
                job.finished = time.time()


QUEUE = Queue()
