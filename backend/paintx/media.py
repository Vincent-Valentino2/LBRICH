"""Small ffmpeg/ffprobe helpers."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path


class MediaError(Exception):
    pass


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise MediaError(f"{tool} not found: brew install ffmpeg")


def run(cmd: list[str], cwd: Path | None = None) -> str:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        tail = (r.stderr or r.stdout).strip().splitlines()[-12:]
        raise MediaError(f"{Path(cmd[0]).name} failed:\n" + "\n".join(tail))
    return r.stderr


def duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True)
    if r.returncode:
        raise MediaError(f"cannot read {path.name}: {r.stderr.strip()[-200:]}")
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except (KeyError, ValueError) as e:
        raise MediaError(f"no duration for {path.name}") from e


def loudness(path: Path) -> tuple[float, float]:
    """(integrated LUFS, true peak dBTP)."""
    err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "loudnorm=print_format=json",
               "-f", "null", "-"])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.S)
    if not m:
        raise MediaError("could not measure loudness")
    d = json.loads(m.group(0))

    def num(v: str) -> float:
        try:
            return float(v)
        except ValueError:
            return -99.0

    return num(d["input_i"]), num(d["input_tp"])


def to_wav(src: Path, dst: Path, rate: int = 48000) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ar", str(rate), "-ac", "1", "-c:a", "pcm_s16le", str(dst)])
