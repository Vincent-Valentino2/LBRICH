"""Where an item's picture (the "icon" on its title card) can come from, besides your own file:

- web:    Brave Search image results (needs a Brave Search API key: api.search.brave.com, free tier)
- wiki:   the main image of matching English Wikipedia pages (free, no key)
- fandom: the main image of matching pages on one Fandom wiki, e.g. "batman" → batman.fandom.com (free, no key)
- tmdb:   film and series posters (needs a TMDB key)
- openverse: openly licensed pictures from Flickr, Wikimedia and more (api.openverse.org: free, no key, no card)

Every search returns hits shaped alike: {source, title, thumb, url, page}. `url` is the full image.
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional

from paintx import tmdb
from paintx.keys import get_key

UA = "PaintExplainerStudio/0.1 (local video tool)"
SOURCES = ("web", "wiki", "fandom", "tmdb", "openverse")
NAMES = {"web": "Web (Brave)", "wiki": "Wikipedia", "fandom": "Fandom", "tmdb": "TMDB", "openverse": "Openverse"}


class SourceError(Exception):
    pass


def _ctx() -> ssl.SSLContext:
    import certifi

    return ssl.create_default_context(cafile=certifi.where())


def _open(req: urllib.request.Request, timeout: float = 20) -> bytes:
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
        return r.read()


fetch: Callable[[urllib.request.Request], bytes] = _open  # tests replace this


def _get_json(url: str, params: dict, headers: Optional[dict] = None, who: str = "") -> dict:
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
    try:
        return json.loads(fetch(req))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403) and who == "Brave":
            raise SourceError("Brave refused the key: check it in Settings") from e
        if e.code == 404 and who == "Fandom":
            raise SourceError("no such Fandom wiki: use the part before .fandom.com, e.g. batman") from e
        if e.code == 429:
            raise SourceError(f"{who}: too many searches right now, try again in a minute") from e
        raise SourceError(f"{who} error {e.code}") from e
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise SourceError(f"{who} unreachable: {e}") from e


def available() -> list[str]:
    """Sources usable right now (with their keys)."""
    out = []
    if get_key("brave"):
        out.append("web")
    out += ["wiki", "fandom"]
    if get_key("tmdb"):
        out.append("tmdb")
    out.append("openverse")
    return out


def search(source: str, query: str, fandom: Optional[str] = None, n: int = 12) -> list[dict]:
    query = " ".join((query or "").split())
    if not query:
        raise SourceError("nothing to search for")
    if source == "web":
        return _brave(query, n)
    if source == "wiki":
        return _mediawiki("https://en.wikipedia.org/w/api.php", query, n, "wiki", "Wikipedia")
    if source == "fandom":
        wiki = re.sub(r"[^a-z0-9-]", "", (fandom or "").lower().replace(".fandom.com", ""))
        if not wiki:
            raise SourceError("Fandom needs the wiki's name, e.g. batman (from batman.fandom.com)")
        return _mediawiki(f"https://{wiki}.fandom.com/api.php", query, n, "fandom", "Fandom")
    if source == "tmdb":
        try:
            hits = tmdb.search(query)
        except tmdb.TmdbError as e:
            raise SourceError(str(e)) from e
        return [{"source": "tmdb", "title": f"{h['title']} ({h['year']})" if h["year"] else h["title"],
                 "thumb": h["thumb"], "url": tmdb.img_url(h["poster"], "w780"), "page": None,
                 "tmdb_id": h["id"]} for h in hits[:n]]
    if source == "openverse":
        return _openverse(query, n)
    raise SourceError(f"unknown source {source!r}")


def _brave(query: str, n: int) -> list[dict]:
    key = get_key("brave")
    if not key:
        raise SourceError("no Brave Search key: add one in Settings (api.search.brave.com, free tier)")
    d = _get_json("https://api.search.brave.com/res/v1/images/search",
                  {"q": query, "count": min(max(n, 1), 50), "safesearch": "strict"},
                  {"X-Subscription-Token": key}, "Brave")
    out = []
    for r in d.get("results") or []:
        full = (r.get("properties") or {}).get("url")
        thumb = (r.get("thumbnail") or {}).get("src")
        if full or thumb:
            out.append({"source": "web", "title": r.get("title") or r.get("source") or "", "thumb": thumb or full,
                        "url": full or thumb, "page": r.get("url")})
    return out[:n]


def _openverse(query: str, n: int) -> list[dict]:
    """Openverse (WordPress): openly licensed images. Anonymous use is rate limited but needs no key."""
    d = _get_json("https://api.openverse.org/v1/images/", {"q": query, "page_size": min(max(n, 1), 20),
                                                          "mature": "false"}, who="Openverse")
    out = []
    for r in d.get("results") or []:
        full, thumb = r.get("url"), r.get("thumbnail")
        if full or thumb:
            who = r.get("creator") or r.get("source") or ""
            lic = (r.get("license") or "").upper()
            out.append({"source": "openverse", "title": r.get("title") or "", "thumb": thumb or full,
                        "url": full or thumb, "page": r.get("foreign_landing_url"),
                        "credit": " · ".join(x for x in (who, f"CC {lic}" if lic and lic not in ("PDM", "CC0") else lic) if x)})
    return out[:n]


def _mediawiki(api: str, query: str, n: int, source: str, who: str) -> list[dict]:
    d = _get_json(api, {"action": "query", "format": "json", "generator": "search", "gsrsearch": query,
                        "gsrlimit": n, "gsrnamespace": 0, "prop": "pageimages|info", "inprop": "url",
                        "piprop": "thumbnail|original", "pithumbsize": 400, "pilicense": "any"}, who=who)
    pages = sorted((d.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    out = []
    for pg in pages:
        orig = (pg.get("original") or {}).get("source")
        thumb = (pg.get("thumbnail") or {}).get("source")
        if orig or thumb:
            out.append({"source": source, "title": pg.get("title", ""), "thumb": thumb or orig, "url": orig or thumb,
                        "page": pg.get("fullurl")})
    return out


def download(url: str, max_bytes: int) -> bytes:
    if not url.lower().startswith(("http://", "https://")):
        raise SourceError("the picture link must start with http:// or https://")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/*"})
    try:
        with urllib.request.urlopen(req, timeout=25, context=_ctx()) as r:
            data = r.read(max_bytes + 1)
    except (urllib.error.URLError, TimeoutError) as e:
        raise SourceError(f"could not download the picture: {e}") from e
    if len(data) > max_bytes:
        raise SourceError(f"the picture is larger than {max_bytes // 1024 // 1024} MB")
    return data
