"""Track library: reusable real songs per mood, and picking them for mixes."""

from __future__ import annotations

import random
import re
import shutil
import uuid
from pathlib import Path

from sqlalchemy import select

from app.config import settings
from app.db import session_scope
from app.models import LibraryTrack, new_id
from app.video import ffmpeg

# Prompts sent to Flow Music per mood — instrumental, loop-friendly lo-fi.
MOOD_PROMPTS: dict[str, str] = {
    "study": "Instrumental lo-fi hip hop for studying, mellow Rhodes chords, soft boom bap drums, vinyl crackle, warm tape saturation, 75 BPM, no vocals",
    "rainy": "Instrumental rainy day lo-fi, melancholic jazz piano, brushed drums, soft rain texture, warm bass, 70 BPM, calm, no vocals",
    "sleep": "Instrumental sleepy lo-fi ambient, slow dreamy pads, gentle music box melody, no drums, very calm, 60 BPM, no vocals",
    "cozy": "Instrumental cozy winter lo-fi jazz, warm jazz guitar, upright bass, soft drums, fireplace crackle, 78 BPM, no vocals",
    "cafe": "Instrumental café jazzhop, jazzy piano chords, walking bass, brushed snare, coffee shop vibe, 88 BPM, no vocals",
    "melancholy": "Instrumental sad lo-fi, detuned piano, tape wobble, slow soft drums, nostalgic and lonely, 68 BPM, no vocals",
    "sunset": "Instrumental summer sunset lo-fi, chorus guitar, warm synth bass, light shaker, golden hour nostalgic, 84 BPM, no vocals",
    "midnight": "Instrumental midnight city lo-fi, analog synth pads, 808 bass, neon chillwave, late night drive, 85 BPM, no vocals",
}

LIB_DIR = "library"


def library_dir(mood_id: str) -> Path:
    d = settings.media_dir / LIB_DIR / mood_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _clean_title(t: str) -> str:
    t = re.sub(r"\s+", " ", t).strip(" -–—\n\t")
    return t[:120] or "Untitled"


ROMAN = ["II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]


def unique_title(title: str, taken: set[str]) -> str:
    """Flow Music reuses names; keep tracklists readable ("Dusty Rhodes Study II")."""
    if title not in taken:
        return title
    for r in ROMAN:
        if f"{title} {r}" not in taken:
            return f"{title} {r}"
    return f"{title} {uuid.uuid4().hex[:3]}"


def add_track(*, mood_id: str, src: Path, title: str, source: str, prompt: str | None = None, meta: dict | None = None, move: bool = True) -> LibraryTrack:
    """Store an audio file in the library (normalised to .m4a) and return the row."""
    dest = library_dir(mood_id) / f"{source}-{uuid.uuid4().hex[:10]}.m4a"
    if src.suffix.lower() in (".m4a", ".mp4", ".aac"):
        (shutil.move if move else shutil.copy)(src, dest)
    else:
        ffmpeg.run(["-i", str(src), "-vn", "-c:a", "aac", "-b:a", "256k", "-ar", "44100", "-ac", "2", str(dest)])
        if move:
            src.unlink(missing_ok=True)
    duration = ffmpeg.probe_duration(dest)
    with session_scope() as db:
        taken = set(db.scalars(select(LibraryTrack.title).where(LibraryTrack.mood_id == mood_id)))
        row = LibraryTrack(
            id=new_id(), mood_id=mood_id, title=unique_title(_clean_title(title), taken), source=source,
            path=dest.relative_to(settings.media_dir).as_posix(), duration_sec=duration,
            prompt=prompt, meta=meta or {},
        )
        db.add(row)
        db.flush()
        db.expunge(row)
        return row


def fill_mix(mood_id: str, minutes: int) -> list[LibraryTrack]:
    """Pick library tracks to fill ~`minutes`: favourites and least-used first, no repeats
    until the mood's library is exhausted, then cycle again (reshuffled)."""
    with session_scope() as db:
        rows = list(db.scalars(select(LibraryTrack).where(LibraryTrack.mood_id == mood_id)))
        for r in rows:
            db.expunge(r)
    if not rows:
        return []
    rnd = random.Random()
    target = minutes * 60
    picked: list[LibraryTrack] = []
    total = 0.0
    while total < target:
        batch = sorted(rows, key=lambda r: (not r.favorite, r.uses, rnd.random()))
        for r in batch:
            if picked and picked[-1].id == r.id:
                continue
            picked.append(r)
            total += r.duration_sec
            if total >= target:
                break
    return picked


def mark_used(ids: list[str]) -> None:
    with session_scope() as db:
        for r in db.scalars(select(LibraryTrack).where(LibraryTrack.id.in_(set(ids)))):
            r.uses += ids.count(r.id)
