"""Flow Music (flowmusic.app) song provider — calibrated 2026-12-09.

Shares the Flow browser/profile (same Google session). Flow Music is a chat
"Producer": we send a prompt, it composes songs into the session, and each
song streams from media.flowmusic.app/clips/<id>.m4a, which we download.
"""

from __future__ import annotations

import logging
import re
import time
from pathlib import Path

from app.config import settings
from app.providers.flow import FlowError, FlowSignedOut, flow

log = logging.getLogger("lbrich.flow_music")

CHAT_BOX = "textarea[aria-label='Chat message']"
SEND = "button[aria-label='Send message']"
STOP = "button[aria-label='Stop generating']"
INSTRUMENTAL = "[role='switch'][aria-label='Toggle instrumental mode']"
SONG_CARD = "[aria-label^='Open details for ']"
CLIP_RE = re.compile(r"https://media\.flowmusic\.app/clips/[\w-]+\.(m4a|mp3|wav)")
TIMEOUT_SEC = 420
AVG_SONG_SEC = 160  # Flow Music songs come back ~2.5–3 min

# Phrases Flow Music shows when you're out of generations. Kept specific so the
# always-visible "Upgrade" button doesn't count.
LIMIT_RE = re.compile(
    r"(reached (your|the) (daily|monthly|weekly|usage|generation) limit|out of (credits|generations)|"
    r"no (credits|generations) (left|remaining)|limit (resets|will reset)|upgrade to (keep|continue) (creating|generating))",
    re.I,
)


class FlowMusicLimit(FlowError):
    """Flow Music's plan limit was reached."""


def _check_limit(page) -> None:
    try:
        text = page.locator("main").first.inner_text(timeout=1000)
    except Exception:  # noqa: BLE001
        try:
            text = page.inner_text("body", timeout=1000)
        except Exception:  # noqa: BLE001
            return
    m = LIMIT_RE.search(text or "")
    if m:
        start = max(0, m.start() - 60)
        raise FlowMusicLimit("Flow Music limit reached: " + " ".join(text[start : m.end() + 80].split()))


def _music_page():
    flow._ensure()
    ctx = flow._ctx  # the shared Flow Chrome
    for p in ctx.pages:
        if "flowmusic.app" in p.url:
            return p
    return ctx.new_page()


def _titles(page) -> list[str]:
    labels = page.eval_on_selector_all(SONG_CARD, "els => els.map(e => e.getAttribute('aria-label'))")
    out: list[str] = []
    for lab in labels:
        t = lab.removeprefix("Open details for ").strip()
        if t and t not in out:
            out.append(t)
    return out


def _clip_urls_since(t0: float) -> list[str]:
    urls: list[str] = []
    for m in flow.media_seen:
        u = m["url"].split("?")[0]
        if m["t"] >= t0 and CLIP_RE.match(u) and u not in urls:
            urls.append(u)
    return urls


def generate(prompt: str, count: int, out_dir: Path, on_progress=None) -> list[tuple[Path, str]]:
    say = on_progress or (lambda *_: None)
    page = _music_page()
    page.bring_to_front()

    say(5, "Opening Flow Music")
    page.goto(settings.flow_music_url + "/", wait_until="domcontentloaded")
    page.wait_for_timeout(2500)
    flow._try_click(page, [("role", ("button", r"^no thanks$"))], timeout=800)
    if page.locator("button:has-text('Log in')").count() and not page.locator(CHAT_BOX).count():
        raise FlowSignedOut("Flow Music isn't signed in — use “Sign in to Flow Music” in LBRich.")
    box = page.locator(CHAT_BOX).first
    try:
        box.wait_for(state="visible", timeout=15000)
    except Exception as e:  # noqa: BLE001
        flow._debug_shot(page, "music-no-chat")
        raise FlowError("Couldn't find Flow Music's chat box") from e

    before_titles = set(_titles(page))
    ask = (
        f"Create {count} different instrumental songs (no vocals), each 2–3 minutes, all in this style: {prompt}"
        if count > 1
        else f"Create an instrumental song (no vocals), 2–3 minutes: {prompt}"
    )
    say(12, "Sending prompt to Flow Music")
    box.click()
    box.fill(ask)
    t0 = time.time()
    page.locator(SEND).first.click()

    # Instrumental mode lives in the session composer; make sure it's on for follow-ups.
    page.wait_for_timeout(3000)
    sw = page.locator(INSTRUMENTAL).first
    try:
        if sw.count() and (sw.get_attribute("aria-checked") == "false" or (sw.inner_text() or "").strip().lower() == "off"):
            sw.click()
    except Exception:  # noqa: BLE001
        pass

    say(20, "Flow Music is composing")
    deadline = time.time() + TIMEOUT_SEC
    new_titles: list[str] = []
    while time.time() < deadline:
        page.wait_for_timeout(4000)
        busy = page.locator(STOP).count() > 0
        if not busy:
            _check_limit(page)
        new_titles = [t for t in _titles(page) if t not in before_titles]
        say(min(80, 20 + 60 * (time.time() - t0) / 180), f"Composing… {len(new_titles)} song(s) ready")
        if not busy and new_titles:
            break
    if not new_titles:
        flow._debug_shot(page, "music-timeout")
        raise FlowError("Flow Music didn't return a song in time (debug screenshot in media/flow-debug)")

    # Each song's audio loads when it plays; play each briefly to learn its clip URL.
    say(85, "Collecting audio")
    pairs: list[tuple[str, str]] = []
    for title in new_titles[:count]:
        before = set(_clip_urls_since(t0))
        btn = page.locator(f"button[aria-label='Play {title}'], button[aria-label='Pause {title}']").first
        try:
            if btn.get_attribute("aria-label", timeout=3000).startswith("Play"):
                btn.click()
        except Exception:  # noqa: BLE001
            pass
        url = None
        for _ in range(20):
            page.wait_for_timeout(500)
            fresh = [u for u in _clip_urls_since(t0) if u not in before]
            if fresh:
                url = fresh[0]
                break
        if url is None:  # already loaded before we clicked (auto-play)
            known = [u for u in _clip_urls_since(t0) if u not in {p[1] for p in pairs}]
            url = known[0] if known else None
        if url:
            pairs.append((title, url))
    # stop playback
    flow._try_click(page, [("css", "button[aria-label^='Pause ']")], timeout=1000)

    if not pairs:
        raise FlowError("Songs were created but their audio couldn't be found")

    say(92, "Downloading songs")
    out_dir.mkdir(parents=True, exist_ok=True)
    results: list[tuple[Path, str]] = []
    for i, (title, url) in enumerate(pairs):
        resp = page.request.get(url)
        if not resp.ok:
            raise FlowError(f"Download failed ({resp.status}) for {title}")
        path = out_dir / f"flowmusic-{int(time.time())}-{i}{Path(url).suffix}"
        path.write_bytes(resp.body())
        results.append((path, title))
    log.info("Flow Music: %d song(s) from %s", len(results), page.url)
    return results
