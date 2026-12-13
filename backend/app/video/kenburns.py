"""A short clip from a still: slow push-in or drift (the "Ken Burns" move).

The still is upscaled to 4K first so zoompan's whole-pixel steps don't jitter at 720p.
"""

from __future__ import annotations

from pathlib import Path

from app.video.ffmpeg import run

W, H, FPS = 1280, 720, 24
ZOOM = 0.08  # how far a push-in goes over the whole clip


def _zoompan(move: str, n: int) -> str:
    move = (move or "push-in slow").lower()
    centre = "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    if move.startswith("push-out"):
        return f"zoompan=z='{1 + ZOOM}-{ZOOM}*on/{n}':{centre}"
    if move.startswith("drift right"):
        return f"zoompan=z='{1 + ZOOM}':x='(iw-iw/zoom)*on/{n}':y='ih/2-(ih/zoom/2)'"
    if move.startswith("drift left"):
        return f"zoompan=z='{1 + ZOOM}':x='(iw-iw/zoom)*(1-on/{n})':y='ih/2-(ih/zoom/2)'"
    if move.startswith("drift down"):
        return f"zoompan=z='{1 + ZOOM}':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*on/{n}'"
    if move.startswith("drift up"):
        return f"zoompan=z='{1 + ZOOM}':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*(1-on/{n})'"
    if move == "none":
        return f"zoompan=z='1':{centre}"
    return f"zoompan=z='1+{ZOOM}*on/{n}':{centre}"  # push-in (the default)


def make_clip(still: Path, out: Path, *, seconds: float, move: str = "push-in slow") -> Path:
    """Render `still` as an H.264 clip of `seconds` with the given move ("push-in slow", "drift right", "none", ...)."""
    n = max(1, round(seconds * FPS))
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = (f"scale={W * 3}:{H * 3}:force_original_aspect_ratio=increase,crop={W * 3}:{H * 3},"
          f"{_zoompan(move, n)}:d={n}:s={W}x{H}:fps={FPS},format=yuv420p")
    tmp = out.with_suffix(".tmp.mp4")
    run(["-loop", "1", "-i", str(still), "-vf", vf, "-frames:v", str(n), "-c:v", "libx264", "-preset", "medium",
         "-crf", "18", "-movflags", "+faststart", "-an", str(tmp)])
    tmp.replace(out)
    return out
