"""Helpers to store files as project assets."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image

from app.config import media_path, settings
from app.db import session_scope
from app.models import Asset, new_id


def project_dir(project_id: str, *parts: str) -> Path:
    d = settings.media_dir / "projects" / project_id
    for p in parts:
        d = d / p
    d.mkdir(parents=True, exist_ok=True)
    return d


def rel(path: Path) -> str:
    return path.resolve().relative_to(settings.media_dir.resolve()).as_posix()


def save_asset(
    *,
    project_id: str,
    kind: str,
    source: str,
    path: Path,
    prompt: str | None = None,
    style_id: str | None = None,
    duration_sec: float | None = None,
    meta: dict[str, Any] | None = None,
) -> Asset:
    width = height = None
    if kind in ("image", "thumbnail"):
        with Image.open(path) as im:
            width, height = im.size
    with session_scope() as db:
        asset = Asset(
            id=new_id(),
            project_id=project_id,
            kind=kind,
            source=source,
            path=rel(path),
            prompt=prompt,
            style_id=style_id,
            width=width,
            height=height,
            duration_sec=duration_sec,
            meta=meta or {},
        )
        db.add(asset)
        db.flush()
        db.expunge(asset)
        return asset


def asset_file(asset: Asset) -> Path:
    return media_path(asset.path)
