"""Thin FFmpeg wrapper with progress reporting."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"


class FFmpegError(RuntimeError):
    pass


def run(args: list[str], *, total_sec: float | None = None, on_progress: Callable[[float], None] | None = None) -> None:
    cmd = [FFMPEG, "-hide_banner", "-y", "-loglevel", "error", "-progress", "pipe:1", "-nostats", *args]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert proc.stdout
    for line in proc.stdout:
        if total_sec and on_progress and line.startswith("out_time_us="):
            try:
                done = int(line.split("=", 1)[1]) / 1e6
                on_progress(min(1.0, done / total_sec))
            except ValueError:
                pass
    err = proc.stderr.read() if proc.stderr else ""
    if proc.wait() != 0:
        raise FFmpegError(f"ffmpeg failed: {err.strip()[-800:]}")


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(out.stdout.strip() or 0)


def mix_audio(
    tracks: list[Path],
    out: Path,
    *,
    ambience: Path | None,
    ambience_volume: float,
    total_sec: float,
    on_progress: Callable[[float], None] | None = None,
) -> Path:
    """Concatenate tracks, lay a looped ambience bed under them, normalise for YouTube (-14 LUFS)."""
    listfile = out.with_suffix(".txt")
    listfile.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in tracks))
    args = ["-f", "concat", "-safe", "0", "-i", str(listfile)]
    if ambience:
        args += ["-stream_loop", "-1", "-i", str(ambience)]
        vol = max(0.0, ambience_volume) * 0.6  # ambience sits under the music
        graph = (
            f"[1:a]volume={vol:.3f}[amb];"
            "[0:a][amb]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
            "loudnorm=I=-14:TP=-1.5:LRA=11[out]"
        )
    else:
        graph = "[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[out]"
    args += ["-filter_complex", graph, "-map", "[out]", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", str(out)]
    run(args, total_sec=total_sec, on_progress=on_progress)
    listfile.unlink(missing_ok=True)
    return out


def mux_looped_video(loop: Path, audio: Path, out: Path, *, total_sec: float, on_progress=None) -> Path:
    """Repeat a short seamless loop under the full audio — no re-encode, so hours take seconds."""
    run(
        [
            "-stream_loop", "-1", "-i", str(loop),
            "-i", str(audio),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c", "copy", "-shortest", "-movflags", "+faststart",
            str(out),
        ],
        total_sec=total_sec,
        on_progress=on_progress,
    )
    return out
