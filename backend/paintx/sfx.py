"""Sound effects: files in channel/sfx, named in the script by file name or stem ("pop", "pop.wav").

Simple placeholder sounds (pop, whoosh, boom, ding) are synthesized on first use so a video can
render before you add your own. Drop a file with the same name into channel/sfx to replace one.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from paintx import media
from paintx.config import channel_dir

EXTS = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac")

PLACEHOLDERS = {
    "pop": "0.8*sin(2*PI*t*(1400-7000*t))*exp(-38*t)",
    "whoosh": None,  # filtered noise, below
    "boom": "0.9*sin(2*PI*t*(48+70*exp(-9*t)))*exp(-2.6*t)",
    "ding": "0.5*(sin(2*PI*1568*t)+0.4*sin(2*PI*3136*t))*exp(-5*t)",
}
DURATIONS = {"pop": 0.14, "whoosh": 0.55, "boom": 1.4, "ding": 1.0}


def sfx_dir() -> Path:
    return channel_dir() / "sfx"


def ensure_placeholders() -> None:
    d = sfx_dir()
    d.mkdir(parents=True, exist_ok=True)
    for name, expr in PLACEHOLDERS.items():
        if any((d / f"{name}{e}").exists() for e in EXTS):
            continue
        out = d / f"{name}.wav"
        dur = DURATIONS[name]
        if expr is None:
            src = (f"anoisesrc=d={dur}:c=pink:a=0.6:r=48000,bandpass=f=900:w=1400,"
                   f"afade=t=in:d={dur * 0.45:.2f},afade=t=out:st={dur * 0.45:.2f}:d={dur * 0.55:.2f}")
            media.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", src, "-ac", "1", str(out)])
        else:
            media.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc={expr}:s=48000:d={dur}",
                       "-ac", "1", str(out)])


def available() -> list[str]:
    d = sfx_dir()
    if not d.exists():
        return []
    return sorted(p.name for p in d.iterdir() if p.suffix.lower() in EXTS)


def resolve(name: Optional[str]) -> Optional[Path]:
    """The file for a script's sfx name: exact name, then same stem, then a stem it contains
    ("vine_boom" finds boom.wav). None if nothing fits."""
    if not name or name.lower() in ("none", "null", "-"):
        return None
    d = sfx_dir()
    if not d.exists():
        return None
    if (d / name).exists() and (d / name).suffix.lower() in EXTS:
        return d / name
    stem = Path(name).stem.lower()
    files = [p for p in d.iterdir() if p.suffix.lower() in EXTS]
    for p in files:
        if p.stem.lower() == stem:
            return p
    for p in sorted(files, key=lambda p: -len(p.stem)):
        if p.stem.lower() in stem:
            return p
    return None
