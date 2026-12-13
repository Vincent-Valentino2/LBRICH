"""Free pictures drawn on this Mac with FLUX.2 Klein 4B (4-bit) through mflux.

Setup, once: `uv tool install mflux`. The model (~4.6 GB) downloads by itself on first use into the Hugging Face
cache. The worker (local_worker.py) runs in mflux's Python, loads the model once per job and draws the pictures
one after another (~80 s each at 512 px on a 16 GB MacBook Air M4).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Optional

MODEL_GB = 4.6


class LocalError(Exception):
    pass


def python(cfg) -> Optional[Path]:
    """mflux's Python: the configured one, the uv tool's, or the one behind the mflux commands on PATH."""
    cands = []
    if cfg.local_python:
        cands.append(Path(cfg.local_python).expanduser())
    tool_dir = Path(os.environ.get("UV_TOOL_DIR", Path.home() / ".local/share/uv/tools"))
    cands.append(tool_dir / "mflux" / "bin" / "python")
    exe = shutil.which("mflux-generate-flux2")
    if exe:
        cands.append(Path(exe).resolve().parent / "python")
    return next((c for c in cands if c.is_file()), None)


def _hub() -> Path:
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"])
    return Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface")) / "hub"


def model_ready(cfg) -> bool:
    d = _hub() / f"models--{cfg.local_model.replace('/', '--')}"
    snaps = list((d / "snapshots").glob("*/*")) if d.exists() else []
    partial = list((d / "blobs").glob("*.incomplete")) if d.exists() else []
    return bool(snaps) and not partial


def status(cfg) -> dict:
    py = python(cfg)
    return {"installed": bool(py), "model_ready": model_ready(cfg), "model": cfg.local_model, "model_gb": MODEL_GB,
            "size": cfg.local_size, "platform_ok": sys.platform == "darwin"}


def dims(cfg, aspect: str) -> tuple[int, int]:
    """Width and height: the long side is local_size, both multiples of 32."""
    a, b = (float(x) for x in aspect.split(":")) if ":" in aspect else (1.0, 1.0)
    s = cfg.local_size
    w, h = (s, s * b / a) if a >= b else (s * a / b, s)
    r = lambda v: max(256, int(round(v / 32)) * 32)  # noqa: E731
    return r(w), r(h)


def draw(cfg, aspect: str, tasks: list[tuple[str, str]], on_done: Callable[[str, Optional[bytes], str], None],
         progress: Callable[[str], None] = lambda m: None, cancelled: Callable[[], bool] = lambda: False) -> None:
    """Draw (key, prompt) pairs. on_done(key, png bytes or None, error or seconds message) after each one."""
    py = python(cfg)
    if not py:
        raise LocalError("mflux is not installed: run `uv tool install mflux` in a terminal, then try again")
    w, h = dims(cfg, aspect)
    with tempfile.TemporaryDirectory(prefix="paintx-local-") as tmp:
        job = {"model": cfg.local_model, "width": w, "height": h, "steps": cfg.local_steps, "seed": 7,
               "tasks": [{"key": k, "prompt": p, "out": str(Path(tmp) / f"{k}.png")} for k, p in tasks]}
        progress("loading the drawing model" if model_ready(cfg)
                 else f"downloading the drawing model (~{MODEL_GB} GB, first time only)")
        env = {**os.environ, "HF_HUB_DISABLE_PROGRESS_BARS": "1", "TQDM_DISABLE": "1"}
        log = open(Path(tmp) / "worker.log", "w+")  # a file, not a pipe: a full pipe would stall the worker
        proc = subprocess.Popen([str(py), str(Path(__file__).with_name("local_worker.py"))], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=log, text=True, env=env)
        proc.stdin.write(json.dumps(job))
        proc.stdin.close()
        done = 0

        def watch() -> None:  # Stop takes effect at once, not after the picture being drawn (~80 s)
            while proc.poll() is None:
                if cancelled():
                    proc.terminate()
                    return
                time.sleep(0.5)
        threading.Thread(target=watch, daemon=True).start()
        try:
            for line in proc.stdout:
                if cancelled():
                    proc.terminate()
                    break
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if "fatal" in ev:
                    raise LocalError(ev["fatal"])
                if "loaded" in ev:
                    progress(f"model ready ({ev['loaded']:.0f} s), drawing {len(tasks)} picture(s)")
                    continue
                k = ev.get("key")
                done += 1
                out = Path(tmp) / f"{k}.png"
                if ev.get("ok") and out.is_file():
                    on_done(k, out.read_bytes(), f"{ev.get('seconds', 0):.0f} s")
                else:
                    on_done(k, None, ev.get("error") or "no picture came out")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    proc.kill()
        if not cancelled() and done < len(tasks):
            log.seek(0)
            err = [x for x in log.read().strip().splitlines() if x.strip()][-2:]
            raise LocalError("the drawing model stopped early" + (f": {' / '.join(err)}" if err else
                             " (out of memory? close other apps and try again)"))
        log.close()
