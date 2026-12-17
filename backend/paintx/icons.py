"""Item icons (the picture on each item's title card): your own file (dropped or pasted), a direct icon_url
from the script, or the first hit of a search (sources.py: web, Wikipedia, Fandom, TMDB). Pictures you added
yourself are never replaced automatically."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Callable, Iterable, Optional

from PIL import Image

from paintx import sources, tmdb
from paintx.keys import get_key
from paintx.schema import IconState, Project, blocks
from paintx.store import ProjectStore

MAX_BYTES = 15 * 1024 * 1024


class IconError(Exception):
    pass


def _save(st: ProjectStore, bid: str, data: bytes) -> str:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as e:  # noqa: BLE001
        raise IconError("that file is not an image") from e
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA")
    d = st.dir / "icons"
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob(f"{bid}.*"):
        old.unlink()
    out = d / f"{bid}.png"
    img.save(out, "PNG")
    return str(out.relative_to(st.dir))


def _download(url: str) -> bytes:
    try:
        return sources.download(url, MAX_BYTES)
    except sources.SourceError as e:
        raise IconError(str(e)) from e


def query_of(item) -> str:
    return (item.icon_url or item.icon_query or item.name).strip()


def order_for(item) -> list[str]:
    """Which sources to try, in order: the item's own choice, else web → Wikipedia → Fandom (if a wiki is named)
    → TMDB → Openverse, each only if usable."""
    if item.icon_source:
        return [item.icon_source]
    out = []
    if get_key("brave"):
        out.append("web")
    out.append("wiki")
    if item.fandom:
        out.append("fandom")
    if get_key("tmdb"):
        out.append("tmdb")
    out.append("openverse")
    return out


def _find(item) -> tuple[dict, str]:
    """The first hit of the first source that has one, and that source."""
    q = item.icon_query or item.name
    tried = []
    for src in order_for(item):
        try:
            hits = sources.search(src, q, item.fandom, n=6)
        except sources.SourceError as e:
            tried.append(f"{sources.NAMES[src]}: {e}")
            continue
        if hits:
            return hits[0], src
        tried.append(f"{sources.NAMES[src]}: nothing")
    raise IconError(f"no picture found for {q!r} ({'; '.join(tried)}): paste or drop one on the item")


def fetch(st: ProjectStore, ids: Optional[Iterable[str]] = None, force: bool = False,
          log: Callable[[str], None] = print) -> dict[str, str]:
    """Find icons for items that have none (or all with force; uploads are kept unless named).
    Returns {block id: "ok" or the error}."""
    p = st.load()
    want = set(ids) if ids else None
    results: dict[str, str] = {}
    for b in blocks(p.manifest):
        if not b.item or (want is not None and b.id not in want):
            continue
        if want is None and not p.wants_icon(b.id):  # icons are off for this item: nothing to search
            continue
        cur = p.icons.get(b.id)
        have = cur and cur.file and st.path(cur.file).is_file()
        if have and (not force or (cur.source == "upload" and want is None)):
            continue
        q = query_of(b.item)
        try:
            if b.item.icon_url:
                rel = _save(st, b.id, _download(b.item.icon_url))
                state = IconState(file=rel, source="url", query=q)
            else:
                hit, src = _find(b.item)
                rel = _save(st, b.id, _download(hit["url"]))
                state = IconState(file=rel, source=src, query=q, tmdb_id=hit.get("tmdb_id"), title=hit["title"],
                                  page=hit.get("page"))
            results[b.id] = "ok"
            log(f"icon {b.id}: {state.title or state.source}")
        except (IconError, tmdb.TmdbError, sources.SourceError, OSError) as e:
            state = IconState(file="", source="none", query=q, error=str(e))
            results[b.id] = str(e)
            log(f"icon {b.id}: {e}")
        _set(st, b.id, state)
    return results


def _set(st: ProjectStore, bid: str, state: IconState) -> None:
    def ch(p: Project) -> None:
        p.icons[bid] = state
    st.update(ch)


def upload(st: ProjectStore, bid: str, data: bytes) -> IconState:
    if len(data) > MAX_BYTES:
        raise IconError("the icon is larger than 15 MB")
    state = IconState(file=_save(st, bid, data), source="upload")
    _set(st, bid, state)
    return state


def pick(st: ProjectStore, bid: str, hit: dict) -> IconState:
    """Use a hit picked from a search in the app."""
    src = hit.get("source") if hit.get("source") in sources.SOURCES else "url"
    item = next(b.item for b in blocks(st.load().manifest) if b.id == bid)
    state = IconState(file=_save(st, bid, _download(str(hit.get("url") or ""))), source=src,
                      title=str(hit.get("title") or "") or None, page=hit.get("page"), tmdb_id=hit.get("tmdb_id"),
                      query=query_of(item))
    _set(st, bid, state)
    return state


def from_tmdb(st: ProjectStore, bid: str, poster: str, title: str = "", tmdb_id: Optional[int] = None) -> IconState:
    """Use a poster picked from the TMDB search in the app."""
    state = IconState(file=_save(st, bid, tmdb.download(poster)), source="tmdb", title=title or None,
                      tmdb_id=tmdb_id, query=query_of(next(b.item for b in blocks(st.load().manifest) if b.id == bid)))
    _set(st, bid, state)
    return state


def scene_path(st: ProjectStore, p: Project, bid: str) -> Optional[Path]:
    """The item's own first picture (its first beat that has one): what it shows when it has no icon."""
    b = next((b for b in blocks(p.manifest) if b.id == bid), None)
    for k in (b.keys() if b else []):
        slot = p.images.get(k)
        v = slot.current() if slot else None
        if v:
            f = st.path(v.cut or v.file)
            if f.is_file():
                return f
    return None


def item_visual(st: ProjectStore, p: Project, bid: str) -> tuple[Optional[Path], str]:
    """What stands for an item on cards and grids: (file, "icon" | "scene" | "text"). An item with an icon
    wanted shows that icon (even while it is missing); one without shows its first picture, else its name."""
    if p.wants_icon(bid):
        return icon_path(st, p, bid), "icon"
    f = scene_path(st, p, bid)
    return (f, "scene") if f else (None, "text")


def icon_path(st: ProjectStore, p: Project, bid: str) -> Optional[Path]:
    ic = p.icons.get(bid)
    if ic and ic.file:
        f = st.path(ic.file)
        if f.is_file():
            return f
    return None
