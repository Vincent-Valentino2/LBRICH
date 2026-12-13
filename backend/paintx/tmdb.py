"""TMDB (themoviedb.org): find a film or series poster for an item's icon.

The key is a TMDB "API Read Access Token" (long, starts with "eyJ") or a v3 "API Key"
(32 characters), from themoviedb.org → Settings → API.

This product uses the TMDB API but is not endorsed or certified by TMDB.
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional

from paintx.keys import get_key

API = "https://api.themoviedb.org/3"
IMG = "https://image.tmdb.org/t/p"


class TmdbError(Exception):
    pass


def _ctx() -> ssl.SSLContext:
    import certifi

    return ssl.create_default_context(cafile=certifi.where())


def _open(req: urllib.request.Request, timeout: float = 20) -> bytes:
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
        return r.read()


fetch: Callable[[urllib.request.Request], bytes] = _open  # tests replace this


def _get(path: str, **params) -> dict:
    key = get_key("tmdb")
    if not key:
        raise TmdbError("no TMDB key: add one in Settings (themoviedb.org → Settings → API)")
    headers = {"Accept": "application/json"}
    if len(key) > 40:
        headers["Authorization"] = f"Bearer {key}"
    else:
        params["api_key"] = key
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    try:
        return json.loads(fetch(urllib.request.Request(url, headers=headers)))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise TmdbError("TMDB refused the key (401): check it in Settings") from e
        raise TmdbError(f"TMDB error {e.code}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise TmdbError(f"TMDB unreachable: {e}") from e


def img_url(path: Optional[str], size: str = "w342") -> Optional[str]:
    return f"{IMG}/{size}{path}" if path else None


def split_year(query: str) -> tuple[str, Optional[int]]:
    """"Oldboy (2003)" / "Oldboy 2003" → ("Oldboy", 2003). Words like "movie poster" are dropped."""
    q = re.sub(r"\b(movie|film|series|tv show|poster|logo|official)\b", " ", query, flags=re.I)
    m = re.search(r"\(?\b(19\d\d|20\d\d)\b\)?\s*$", q.strip())
    year = int(m.group(1)) if m else None
    if m:
        q = q[: m.start()]
    return " ".join(q.split()) or query.strip(), year


def search(query: str) -> list[dict]:
    """Films and series, best first: [{id, media_type, title, year, poster, thumb}]."""
    q, year = split_year(query)
    d = _get("/search/multi", query=q, include_adult="false")
    out = []
    for r in d.get("results") or []:
        mt = r.get("media_type")
        if mt not in ("movie", "tv") or not r.get("poster_path"):
            continue
        date = r.get("release_date") or r.get("first_air_date") or ""
        y = int(date[:4]) if date[:4].isdigit() else None
        out.append({"id": r["id"], "media_type": mt, "title": r.get("title") or r.get("name") or "",
                    "year": y, "poster": r["poster_path"], "thumb": img_url(r["poster_path"], "w185"),
                    "popularity": r.get("popularity") or 0})
    if year:
        out.sort(key=lambda r: (r["year"] != year, -r["popularity"]))
    return out[:20]


def download(poster_path: str, size: str = "w780") -> bytes:
    if not re.fullmatch(r"/[A-Za-z0-9_.-]+", poster_path or ""):
        raise TmdbError("bad poster path")
    try:
        return fetch(urllib.request.Request(img_url(poster_path, size), headers={"Accept": "image/*"}))
    except Exception as e:  # noqa: BLE001
        raise TmdbError(f"could not download the poster: {e}") from e
