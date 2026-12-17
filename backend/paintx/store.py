"""Project folders: import script JSONs, load and save project.json, and each project's status.

projects/<id>/
  project.json            the script and every choice made since (single source of truth)
  icons/i01.png           one icon per item
  images/i01-s1/v1.png    reaction pictures (+ v1.cut.png with the white background removed)
  audio/en/narration.wav  the voice of each language, with narration.words.json (word timings)
  audio/en/hook-i03.wav   a short's hook line
  out/                    long-en.mp4, short-i03-en.mp4, long-id.mp4 …, thumbnail.png, timing-en.json
  .cache/                 drawn frames (safe to delete)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from pydantic import ValidationError

from paintx.config import projects_dir
from paintx.schema import LANG_NAMES, Manifest, Project, blocks, picture_keys, sheets, short_hash

_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slugify(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return t[:60].strip("-") or "video"


def _lock(pid: str) -> threading.RLock:
    with _locks_guard:
        return _locks.setdefault(pid, threading.RLock())


class ProjectStore:
    def __init__(self, pid: str, base: Optional[Path] = None):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", pid):
            raise ValueError(f"bad project id {pid!r}")
        self.id = pid
        self.dir = (base or projects_dir()) / pid
        self.lock = _lock(pid)

    @property
    def file(self) -> Path:
        return self.dir / "project.json"

    def exists(self) -> bool:
        return self.file.exists()

    def load(self) -> Project:
        if not self.exists():
            raise FileNotFoundError(f"no project {self.id!r}")
        return Project.model_validate_json(self.file.read_text(encoding="utf-8"))

    def save(self, p: Project) -> None:
        with self.lock:
            p.updated = now()
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix(".json.tmp")
            tmp.write_text(p.model_dump_json(indent=2, by_alias=False), encoding="utf-8")
            os.replace(tmp, self.file)

    def path(self, rel: str) -> Path:
        """A file inside the project; refuses paths that leave it."""
        p = (self.dir / rel).resolve()
        if self.dir.resolve() not in p.parents and p != self.dir.resolve():
            raise ValueError("path outside the project")
        return p

    def update(self, fn) -> Project:
        """Load, change, save under the project's lock (fn mutates the Project)."""
        with self.lock:
            p = self.load()
            fn(p)
            self.save(p)
            return p


def all_projects(base: Optional[Path] = None) -> Iterator[ProjectStore]:
    d = base or projects_dir()
    if not d.exists():
        return
    for sub in sorted(d.iterdir()):
        if (sub / "project.json").exists():
            yield ProjectStore(sub.name, d)


# ---- import -----------------------------------------------------------------------------------


class ImportError_(Exception):
    pass


def _manifests_in(data: Any) -> list[dict]:
    """One manifest, a list of them, or {"videos": [...]}: all are accepted. A scene pack (items written scene by
    scene, with character sheets) is converted first (scenepack.py)."""
    from paintx import scenepack

    if isinstance(data, list):
        out = data
    elif isinstance(data, dict) and isinstance(data.get("videos"), list):
        out = data["videos"]
    elif isinstance(data, dict):
        out = [data]
    else:
        raise ImportError_("expected a JSON object (or a list of them)")
    return [scenepack.convert(d) if scenepack.is_scene_pack(d) else d for d in out]


def _strip_fences(text: str) -> str:
    t = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.S)
    return m.group(1) if m else t


def _explain(e: ValidationError) -> str:
    parts = []
    for err in e.errors()[:6]:
        loc = ".".join(str(x) for x in err["loc"])
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


def import_text(text: str, source: str = "", base: Optional[Path] = None) -> list[dict]:
    """Import every manifest in one JSON text. Returns one result per manifest:
    {"id", "title", "status": "created"|"updated"|"error", "error"?}."""
    try:
        data = json.loads(_strip_fences(text))
    except json.JSONDecodeError as e:
        return [{"source": source, "status": "error", "error": f"not valid JSON (line {e.lineno}): {e.msg}"}]
    try:
        raw = _manifests_in(data)
    except ImportError_ as e:
        return [{"source": source, "status": "error", "error": str(e)}]
    results = []
    for i, d in enumerate(raw):
        label = source if len(raw) == 1 else f"{source} #{i + 1}"
        try:
            m = Manifest.model_validate(d)
        except ValidationError as e:
            results.append({"source": label, "status": "error", "error": _explain(e)})
            continue
        results.append({"source": label, **import_manifest(m, source, base)})
    return results


def import_manifest(m: Manifest, source: str = "", base: Optional[Path] = None) -> dict:
    """Create the project, or update it if one with the same title exists. Pictures, icons and
    voice of unchanged parts are kept; changed prompts/lines are flagged as out of date."""
    pid = slugify(m.video_title)
    st = ProjectStore(pid, base)
    if st.exists():
        def change(p: Project) -> None:
            p.manifest = m
            p.source_file = source or p.source_file
            keys = {pk for b in blocks(m) for k, beat in zip(b.keys(), b.segments) for pk, _ in picture_keys(k, beat)}
            keys |= set(sheets(m))  # character sheets are kept by their ref
            p.images = {k: v for k, v in p.images.items() if k in keys}
            ids = {b.id for b in blocks(m) if b.item}
            for k in list(p.icons):
                old = p.icons[k]
                b = next((b for b in blocks(m) if b.id == k), None)
                if k not in ids or (old.source not in ("upload",) and b and old.query != _icon_query(b)):
                    p.icons.pop(k)
        st.update(change)
        return {"id": pid, "title": m.video_title, "status": "updated"}
    p = Project(id=pid, created=now(), manifest=m, source_file=source or None)
    st.save(p)
    return {"id": pid, "title": m.video_title, "status": "created"}


def _icon_query(b) -> str:
    return (b.item.icon_url or b.item.icon_query or b.item.name).strip()


def delete_project(st: ProjectStore) -> Path:
    """Move the folder to projects/_trash (not a permanent delete)."""
    trash = st.dir.parent / "_trash"
    trash.mkdir(exist_ok=True)
    dst = trash / f"{st.id}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    shutil.move(str(st.dir), dst)
    return dst


# ---- status -----------------------------------------------------------------------------------


def script_text(m: Manifest, lang: str = "en") -> str:
    return " ".join(s.text(lang) or "" for b in blocks(m) for s in b.segments).strip()


def voice_hash(m: Manifest, sp, lang: str = "en") -> str:
    """Changes when the script or the voice settings change (then the voice must be made again).
    `sp` is the language's Speaker (VoiceCfg.speaker(lang))."""
    return short_hash(script_text(m, lang), *voice_id(sp))


def voice_id(sp) -> tuple[str, str, str]:
    return ("fake", "", "") if sp.engine == "fake" else (sp.voice, sp.rate, sp.pitch)


def prompt_hash(prompt: str) -> str:
    return short_hash(" ".join(prompt.split()))


def grid_intro(m, ch) -> bool:
    """The intro shows the grid of item pictures instead of its own pictures."""
    return bool(ch.render.overview and any(b.item for b in blocks(m)))


def needs_pictures(b, m, ch) -> bool:
    return not (b.kind == "intro" and grid_intro(m, ch))


def status(st: ProjectStore, p: Project, ch) -> dict:
    """What is done and what still blocks the render."""
    m = p.manifest
    bl = [b for b in blocks(m) if needs_pictures(b, m, ch)]
    seg_keys = [k for b in bl for k in b.keys()]
    images_ok, stale, missing, more_missing, more_total = 0, [], [], [], 0
    for b in bl:
        for i, k in enumerate(b.keys()):
            for pk, prompt in picture_keys(k, b.segments[i]):
                extra = pk != k
                more_total += extra
                v = p.images.get(pk).current() if p.images.get(pk) else None
                if v and st.path(v.cut or v.file).is_file():
                    images_ok += not extra
                    if v.source != "upload" and v.prompt_hash != prompt_hash(prompt):
                        stale.append(pk)
                else:
                    (more_missing if extra else missing).append(pk)
    items = [b for b in blocks(m) if b.item]
    icon_items = [b for b in items if p.wants_icon(b.id)]  # icons off: those items need none
    icons_ok = [b.id for b in icon_items if b.id in p.icons and p.icons[b.id].file
                and st.path(p.icons[b.id].file).is_file()]
    langs = p.langs()
    voice: dict[str, dict] = {}
    blockers = []
    for lg in langs:
        name = LANG_NAMES[lg]
        missing_lines = m.missing_lines(lg)
        a = p.voices.get(lg)
        ok = bool(a and st.path(a.file).is_file())
        current = ok and a.text_hash == voice_hash(m, ch.voice.speaker(lg), lg)
        voice[lg] = {"made": ok, "current": current, "missing_lines": missing_lines}
        if missing_lines:
            blockers.append(f"{name}: {len(missing_lines)} line(s) not written yet")
        elif not ok:
            blockers.append(f"no {name} voice yet")
        elif not current:
            blockers.append(f"the {name} narration changed since its voice was made: make the voice again")
    if missing:
        blockers.append(f"{len(missing)} picture(s) missing")
    if len(icons_ok) < len(icon_items):
        blockers.append(f"{len(icon_items) - len(icons_ok)} icon(s) missing")
    shorts = [b.id for b in items if b.item.is_short_highlight]
    return {
        "segments": len(seg_keys),
        "images": images_ok,
        "images_missing": missing + more_missing,  # extra pictures too (they never block the render)
        "more_missing": more_missing,
        "more_total": more_total,
        "images_stale": stale,
        "items": len(items),
        "icons": len(icons_ok),
        "icons_wanted": len(icon_items),  # items that get an icon (all of them unless icons are off or some)
        "langs": langs,
        "langs_available": m.langs_available(),
        "voices": voice,
        "voice": any(v["made"] for v in voice.values()),  # something to draft with
        "voice_current": all(v["current"] for v in voice.values()),
        "shorts": shorts,
        "outputs": {k: v.model_dump() for k, v in p.outputs.items()},
        "blockers": blockers,
        "ready": not blockers,
    }
