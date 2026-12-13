"""Reaction pictures with Gemini: the locked drawing style + the channel mascot + the segment's prompt.

- The mascot sheet (channel/mascot.png) is attached to every request, so the same character
  appears in every picture. Make it once in Settings (or drop your own drawing there).
- Each picture is saved as images/<segment>/vN.png and, with its white background removed,
  vN.cut.png. A new picture becomes the chosen one; older versions stay to switch back.
- Running again only makes pictures that are missing or whose prompt changed (unless forced).
"""

from __future__ import annotations

import io
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional

from PIL import Image

from paintx import flow_images, gemini, local_images
from paintx.config import Channel, channel_dir, mascot_file
from paintx.cutout import cut_white
from paintx.keys import get_key
from paintx.schema import (ImageSlot, ImageVersion, Project, blocks, find_picture, picture_aspect, picture_keys,
                           picture_refs, sheets)
from paintx.store import ProjectStore, now, prompt_hash

MAX_UPLOAD = 25 * 1024 * 1024


class ImagesError(Exception):
    pass


@dataclass
class Task:
    key: str
    prompt: str  # what is sent
    seg_prompt: str  # the segment's own image_prompt (for the out-of-date check)
    refs: list[str] = field(default_factory=list)  # character sheets to attach (their refs)
    aspect: Optional[str] = None  # the picture's own shape, else the channel's
    style: Optional[str] = None  # the video's prompt_style: None = the channel's, "" = the prompt as written


def full_prompt(seg_prompt: str, ch: Channel, mascot: bool, note: str = "", style: Optional[str] = None) -> str:
    if style == "":  # the script's prompts carry their whole style: sent as written
        return "\n\n".join([seg_prompt.strip()] + ([f"Change from the last attempt: {note.strip()}"] if note.strip() else []))
    parts = [ch.images.style if style is None else style]
    if mascot:
        parts.append("The character is the one in the attached reference sheet: keep exactly its design, "
                     "proportions and colours; only its pose and expression change.")
    parts.append(f"Scene: {seg_prompt.strip() or 'the character looks at the viewer'}")
    if note.strip():
        parts.append(f"Change from the last attempt: {note.strip()}")
    return "\n\n".join(parts)


def _aspect_line(aspect: str) -> str:
    return "A square image (1:1)." if aspect == "1:1" else f"Image aspect ratio {aspect}."


def app_prompt(seg_prompt: str, ch: Channel) -> str:
    """The same prompt as the API gets, to paste into the Gemini app by hand (with the mascot picture attached
    there). The app has no aspect setting, so the shape is asked for in words."""
    return full_prompt(seg_prompt, ch, bool(mascot_ref(ch))) + "\n\n" + _aspect_line(ch.images.aspect)


def batch_prompt(items: list[tuple[str, str]], ch: Channel, repeat_style: bool = False) -> str:
    """Many pictures' prompts in one text, each line led by its beat key (also the file name to save it as, so a
    folder of them can be dropped on the app at once). The style is said once, or with every picture."""
    if not items:
        return ""
    mascot = bool(mascot_ref(ch))
    aspect = _aspect_line(ch.images.aspect)
    if repeat_style:
        return "\n\n---\n\n".join(f"[{k}]\n{full_prompt(p, ch, mascot)}\n\n{aspect}" for k, p in items)
    head = [f"Make {len(items)} separate pictures, one for each line below, all in this same style:", ch.images.style]
    if mascot:
        head.append("The character is the one in the attached reference sheet: keep exactly its design, proportions "
                    "and colours; only its pose and expression change.")
    head.append(aspect)
    lines = [f"{k}: {' '.join(p.split())}" for k, p in items]
    tail = "Name each picture file by the code at the start of its line (for example " + items[0][0] + ".png)."
    return "\n\n".join(["\n".join(head[:1]) , "\n\n".join(head[1:]), "\n".join(lines), tail])


def mascot_prompt(ch: Channel, note: str = "") -> str:
    return "\n\n".join([ch.images.style, ch.images.mascot_prompt] + ([f"Also: {note.strip()}"] if note.strip() else []))


def mascot_ref(ch: Channel) -> list[Path]:
    f = mascot_file()
    return [f] if (f and ch.images.use_mascot) else []


def tasks(st: ProjectStore, ch: Channel, keys: Optional[Iterable[str]] = None, force: bool = False) -> list[Task]:
    p = st.load()
    want = set(keys) if keys else None
    refs = mascot_ref(ch)
    out = []
    from paintx.store import needs_pictures

    style = p.manifest.prompt_style
    used: set[str] = set()
    for b in blocks(p.manifest):
        for bk, s in zip(b.keys(), b.segments):
            for k, prompt in picture_keys(bk, s):  # the beat's picture, then its extras
                if want is None and not needs_pictures(b, p.manifest, ch):
                    continue
                if want is not None and k not in want:
                    continue
                if not prompt.strip():
                    continue
                slot = p.images.get(k)
                v = slot.current() if slot else None
                ok = v and st.path(v.cut or v.file).is_file()
                if ok and not force:
                    if v.source == "upload" or v.prompt_hash == prompt_hash(prompt):
                        continue
                sheet_refs = picture_refs(k, s)
                used |= set(sheet_refs)
                out.append(Task(k, full_prompt(prompt, ch, bool(refs), style=style), prompt, sheet_refs,
                                picture_aspect(k, s), style))
    # character sheets first: the pictures above are made with them attached
    first = []
    for ref, c in sheets(p.manifest).items():
        if (want is not None and ref not in want) or (want is None and ref not in used and not force):
            continue
        slot = p.images.get(ref)
        v = slot.current() if slot else None
        if v and st.path(v.file).is_file() and not force and (v.source == "upload" or v.prompt_hash == prompt_hash(c.sheet_prompt)):
            continue
        first.append(Task(ref, full_prompt(c.sheet_prompt, ch, False, style=style), c.sheet_prompt, [],
                          sheet_aspect(c.sheet_prompt), style))
    return first + out


def sheet_aspect(prompt: str) -> str:
    m = re.search(r"\b(\d{1,2}:\d{1,2})\b", prompt[-600:]) if "horizontal" in prompt.lower() else None
    return m.group(1) if m else "16:9"


def sheet_file(st: ProjectStore, p: Project, ref: str) -> Optional[Path]:
    """A character sheet's chosen picture, if made."""
    slot = p.images.get(ref)
    v = slot.current() if slot else None
    return st.path(v.file) if v and st.path(v.file).is_file() else None


def engine_of(ch: Channel, engine: Optional[str] = None) -> str:
    e = engine or ch.images.engine
    return e if e in ("local", "flow") else "gemini"


def price(ch: Channel, model: Optional[str] = None, engine: Optional[str] = None) -> float:
    if engine_of(ch, engine) in ("local", "flow"):
        return 0.0
    m = model or ch.images.model
    return ch.images.prices.get(m, 0.07)


def estimate(n: int, ch: Channel, engine: Optional[str] = None) -> float:
    return round(n * price(ch, engine=engine), 2)


def _key() -> str:
    key = get_key("gemini")
    if not key:
        raise ImagesError("no Gemini key: add it in Settings (or set it to 'fake' for free placeholder doodles)")
    return key


def _next_n(slot: Optional[ImageSlot]) -> int:
    return max((v.n for v in slot.versions), default=0) + 1 if slot else 1


def _store_version(st: ProjectStore, key: str, data: bytes, source: str, seg_prompt: str, notes: list[str]) -> ImageVersion:
    """Save the picture + its cutout and make it the chosen version."""
    with st.lock:
        p = st.load()
        slot = p.images.get(key) or ImageSlot()
        n = _next_n(slot)
        d = st.dir / "images" / key
        d.mkdir(parents=True, exist_ok=True)
        full = p.manifest.full_frame
        raw = d / (f"v{n}.jpg" if full else f"v{n}.png")
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.save(raw, "JPEG", quality=92) if full else img.save(raw, "PNG")
    cut = raw if full else cut_white(raw, d / f"v{n}.cut.png")  # a painted scene fills its frame: kept whole
    v = ImageVersion(n=n, file=str(raw.relative_to(st.dir)), cut=str(cut.relative_to(st.dir)), source=source,
                     prompt_hash=prompt_hash(seg_prompt) if source != "upload" else "", created=now(), notes=notes)

    def ch_(p: Project) -> None:
        s = p.images.get(key) or ImageSlot()
        s.versions = [x for x in s.versions if x.n != n] + [v]
        s.chosen = n
        s.error = None
        p.images[key] = s
    st.update(ch_)
    return v


def _set_error(st: ProjectStore, key: str, err: str) -> None:
    def ch_(p: Project) -> None:
        s = p.images.get(key) or ImageSlot()
        s.error = err
        p.images[key] = s
    st.update(ch_)


def run_local(st: ProjectStore, ch: Channel, todo: list[Task], progress: Callable[[float, str], None] = lambda f, m: None,
              cancelled: Callable[[], bool] = lambda: False, engine: str = "local") -> dict[str, str]:
    """Draw the pictures on this Mac one after another, or in Google Flow a few at a time (no mascot reference:
    the prompt alone)."""
    results: dict[str, str] = {}
    by_key = {t.key: t for t in todo}

    def done(k: str, data: Optional[bytes], msg: str) -> None:
        t = by_key[k]
        if data:
            out, _, notes = gemini.fit_aspect(data, t.aspect or ch.images.aspect)
            _store_version(st, k, out, engine, t.seg_prompt, notes)
            results[k] = "ok"
        else:
            _set_error(st, k, msg)
            results[k] = msg
        how = ("done in " + msg if engine == "local" else "done") if data else msg
        progress(len(results) / len(todo), f"picture {k}: {how} ({len(results)}/{len(todo)})")

    if engine == "flow":
        names = set(sheets(st.load().manifest))
        for stage in ([t for t in todo if t.key in names], [t for t in todo if t.key not in names]):
            p = st.load()  # the sheets made in the first stage are attached in the second
            groups: dict[str, list[Task]] = {}
            for t in stage:
                groups.setdefault(t.aspect or ch.images.aspect, []).append(t)
            for aspect, group in groups.items():
                if cancelled():
                    return results
                refs = {t.key: [f for r in t.refs if (f := sheet_file(st, p, r))] for t in group}
                prompts = [(t.key, flow_prompt(t, p, refs[t.key], ch)) for t in group]
                flow_images.draw(aspect, prompts, done, progress=lambda m: progress(len(results) / len(todo), m),
                                 cancelled=cancelled, concurrency=ch.images.flow_concurrency, refs=refs,
                                 model=ch.images.flow_model or None)
        return results
    local_images.draw(ch.images, ch.images.aspect,
                      [(t.key, full_prompt(t.seg_prompt, ch, False, style=t.style)) for t in todo], done,
                      progress=lambda m: progress(len(results) / len(todo), m), cancelled=cancelled)
    return results


def flow_prompt(t: Task, p: Project, files: list[Path], ch: Channel) -> str:
    """The prompt sent to Flow; with sheets attached, it says which picture is whose sheet."""
    text = full_prompt(t.seg_prompt, ch, False, style=t.style)
    if not files:
        return text
    chars = sheets(p.manifest)
    named = [r for r in t.refs if r in chars]
    said = [f"image {i} is the character sheet of {r}" + (f" ({chars[r].name})" if chars[r].name else "")
            for i, r in enumerate(named[:len(files)], 1)]
    return f"{text}\n\nAttached: {'; '.join(said)}. Keep those characters exactly as drawn there."


def run(st: ProjectStore, ch: Channel, todo: list[Task], progress: Callable[[float, str], None] = lambda f, m: None,
        cancelled: Callable[[], bool] = lambda: False, engine: Optional[str] = None) -> dict[str, str]:
    """Make the pictures (in parallel with Gemini, one by one locally). Returns {segment key: "ok" or the error}."""
    if not todo:
        return {}
    if engine_of(ch, engine) in ("local", "flow"):
        return run_local(st, ch, todo, progress, cancelled, engine_of(ch, engine))
    key = _key()
    refs = mascot_ref(ch)
    results: dict[str, str] = {}
    lock = threading.Lock()

    stop: list[str] = []  # set by a "no quota" answer: the other pictures would get the same one

    def one(t: Task) -> tuple[str, str]:
        if cancelled():
            return t.key, "cancelled"
        if stop:
            _set_error(st, t.key, stop[0])
            return t.key, stop[0]
        try:
            r = gemini.generate(t.prompt, refs, key=key, model=ch.images.model, aspect=ch.images.aspect,
                                size=ch.images.image_size, api=ch.images.api)
            data, _, notes = gemini.fit_aspect(r.data, ch.images.aspect)
            _store_version(st, t.key, data, "fake" if r.api == "fake" else "gemini", t.seg_prompt, notes)
            return t.key, "ok"
        except gemini.GeminiRefused as e:
            msg = f"Gemini drew nothing ({e}). Soften the prompt (keep the emotion, drop the prop) and redo."
        except gemini.QuotaError as e:
            msg = str(e)
            if e.no_quota:
                stop.append(msg)
        except gemini.GeminiError as e:
            msg = str(e)
        except Exception as e:  # noqa: BLE001
            msg = f"{type(e).__name__}: {e}"
        _set_error(st, t.key, msg)
        return t.key, msg

    with ThreadPoolExecutor(max_workers=max(1, ch.images.concurrency)) as ex:
        futs = [ex.submit(one, t) for t in todo]
        for f in as_completed(futs):
            k, res = f.result()
            with lock:
                results[k] = res
                progress(len(results) / len(todo), f"picture {k}: {res if res != 'ok' else 'done'}"
                         f" ({len(results)}/{len(todo)})")
    return results


def redo(st: ProjectStore, ch: Channel, key: str, note: str = "") -> ImageVersion:
    p = st.load()
    _, _, prompt = find_picture(p.manifest, key)
    refs = mascot_ref(ch)
    r = gemini.generate(full_prompt(prompt, ch, bool(refs), note), refs, key=_key(), model=ch.images.model,
                        aspect=ch.images.aspect, size=ch.images.image_size, api=ch.images.api)
    data, _, notes = gemini.fit_aspect(r.data, ch.images.aspect)
    return _store_version(st, key, data, "fake" if r.api == "fake" else "gemini", prompt,
                          notes + ([f"note: {note}"] if note else []))


def upload(st: ProjectStore, key: str, data: bytes) -> ImageVersion:
    if len(data) > MAX_UPLOAD:
        raise ImagesError("the picture is larger than 25 MB")
    try:
        Image.open(io.BytesIO(data)).verify()
    except Exception as e:  # noqa: BLE001
        raise ImagesError("that file is not an image") from e
    find_picture(st.load().manifest, key)
    return _store_version(st, key, data, "upload", "", [])


def choose(st: ProjectStore, key: str, n: int) -> None:
    def ch_(p: Project) -> None:
        s = p.images.get(key)
        if not s or not any(v.n == n for v in s.versions):
            raise ImagesError(f"{key} has no version {n}")
        s.chosen = n
    st.update(ch_)


def swap(st: ProjectStore, a: str, b: str) -> None:
    """Swap the pictures (with all their versions) of two beats; either may have none, so this also moves one.
    Moved pictures count as made for their new beat's prompt."""
    if a == b:
        return
    m = st.load().manifest
    prompts = {k: find_picture(m, k)[2] for k in (a, b)}  # KeyError for an unknown key
    root = st.dir / "images"
    root.mkdir(exist_ok=True)
    da, db, tmp = root / a, root / b, root / f".swap-{a}-{b}"
    if da.exists():
        da.rename(tmp)
    if db.exists():
        db.rename(da)
    if tmp.exists():
        tmp.rename(db)

    def rekey(slot, old: str, new: str):
        if not slot:
            return None
        for v in slot.versions:
            v.file = v.file.replace(f"images/{old}/", f"images/{new}/", 1)
            if v.cut:
                v.cut = v.cut.replace(f"images/{old}/", f"images/{new}/", 1)
            if v.source != "upload":
                v.prompt_hash = prompt_hash(prompts[new])
        return slot

    def ch_(p: Project) -> None:
        sa, sb = p.images.pop(a, None), p.images.pop(b, None)
        if sa:
            p.images[b] = rekey(sa, a, b)
        if sb:
            p.images[a] = rekey(sb, b, a)
    st.update(ch_)


def remove(st: ProjectStore, key: str) -> None:
    """Take a beat's picture out (its files go to the project's .trash folder)."""
    d = st.dir / "images" / key
    if d.exists():
        trash = st.dir / ".trash"
        trash.mkdir(exist_ok=True)
        d.rename(trash / f"{key}-{int(time.time())}")

    def ch_(p: Project) -> None:
        p.images.pop(key, None)
    st.update(ch_)


# ---- mascot ------------------------------------------------------------------------------------


def make_mascot(ch: Channel, note: str = "") -> Path:
    """A new mascot sheet: saved as channel/mascot-N.png and made the current channel/mascot.png."""
    r = gemini.generate(mascot_prompt(ch, note), [], key=_key(), model=ch.images.model, aspect="1:1", size=ch.images.image_size,
                        api=ch.images.api)
    return _save_mascot(r.data)


def set_mascot(data: bytes) -> Path:
    try:
        Image.open(io.BytesIO(data)).verify()
    except Exception as e:  # noqa: BLE001
        raise ImagesError("that file is not an image") from e
    return _save_mascot(data)


def _save_mascot(data: bytes) -> Path:
    d = channel_dir()
    d.mkdir(parents=True, exist_ok=True)
    n = 1 + max((int(f.stem.split("-")[1]) for f in d.glob("mascot-*.png") if f.stem.split("-")[1].isdigit()),
                default=0)
    img = Image.open(io.BytesIO(data)).convert("RGB")
    img.save(d / f"mascot-{n}.png", "PNG")
    img.save(d / "mascot.png", "PNG")
    return d / "mascot.png"


def mascot_versions() -> list[str]:
    d = channel_dir()
    return sorted((f.name for f in d.glob("mascot-*.png")), key=lambda s: int(s[7:-4]) if s[7:-4].isdigit() else 0)


def choose_mascot(name: str) -> None:
    f = channel_dir() / name
    if not (f.is_file() and f.name.startswith("mascot-")):
        raise ImagesError("no such mascot version")
    Image.open(f).convert("RGB").save(channel_dir() / "mascot.png", "PNG")
