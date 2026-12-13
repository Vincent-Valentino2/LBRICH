"""Veo clips in Google Flow: keyframe in as the start frame, motion prompt in, MP4 out.

Drives the same Chrome and Flow project as the picture drawer (paintx.flow_images) and reuses its pieces:
uploading files to the project's Uploads, reading Flow's batchexecute replies, telling quota / high demand /
policy refusals apart.

Flow's UI, checked live on 2026-12-10, in the settings popover ("Settings trigger"):
  mode radios Image | Video; for Video, Frames | Ingredients; aspect 16:9 | 9:16; 360p | 720p; x1..x4.
  Radio text is the icon ligature glued to the label ("videocamVideo"), so radios are matched by their ending.
  "Length" is a range input, steps 0..7 = 3..10 seconds (Omni 1.2 Flash); Veo 3.1 - Lite has no slider (8 s).
  "Select model family" menu: "Veo 3.1 - Lite", "Omni 1.2 Flash".
  Cost shown in the popover: Veo 3.1 - Lite 10 credits a clip; Omni 1.2 Flash 1 credit/s at 360p, 3 credits/s at 720p.
  When the account can't pay, an "Insufficient credits warning" button shows next to the composer.
In Frames mode the composer has "Start" / "End" slots; Start opens the media picker (Images | Uploads tabs,
"Search assets", options, "Add to prompt").

Still unconfirmed (the account had no video credits to make a real clip):
  - whether picking an option in the Start picker fills the slot by itself or needs "Add to prompt";
  - _finished_videos(): old flow-content.google/video/<id> links, or (Dec 2026) asb links checked by downloading.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable, Optional

import paintx.flow_images as fi

VIDEO_URL = re.compile(r"https://flow-content\.google/video/([0-9a-f-]{36})[^\s\"]*")
MODEL = "Veo 3.1 - Lite"
CONCURRENCY = 4  # clips Flow is asked for at once
TIMEOUT = 600  # seconds before an unanswered clip is sent again


class FlowVideoError(fi.FlowError):
    pass


class OutOfCredits(FlowVideoError):
    """The Flow account can't pay for a clip with these settings."""


def _radio(pg, word: str):
    """A settings radio by the word it ends with ("Video", "Frames", "720p", "x1"). Its text starts with the icon's
    ligature name and has no space before the label ("videocamVideo", "crop_freeFrames"), so match the end."""
    return pg.locator("[role=radio]").filter(has_text=re.compile(rf"{re.escape(word)}\s*$")).first


def _pick(pg, word: str, required: bool = True) -> bool:
    """Click a settings radio. Flow drops options now and then (Dec 2026: no 360p/720p choice any more, Veo 3.1
    Lite is always 720p), so optional ones are skipped when they aren't there instead of failing the clip."""
    loc = _radio(pg, word)
    try:
        loc.wait_for(state="visible", timeout=4000 if required else 1500)
    except Exception:  # noqa: BLE001
        if required:
            raise FlowVideoError(f"Flow's video settings have no “{word}” option any more (the page changed)") from None
        return False
    loc.click()
    return True


def _settings_open(pg) -> bool:
    return _radio(pg, "Frames").is_visible()


def _open_settings(pg) -> None:
    if not _settings_open(pg):
        pg.get_by_role("button", name="Settings trigger").click()
        pg.wait_for_timeout(600)


def _prepare(pg, aspect: str, seconds: float, model: Optional[str], progress: Callable[[str], None]) -> None:
    """Flow project open, set to Video / Frames / aspect / 720p / x1 / model / length. Raises OutOfCredits."""
    shape = aspect if aspect in ("16:9", "9:16") else "16:9"
    fi._prepare(pg, shape, progress)  # opens the project, closes leftovers, leaves Image mode set
    _video_settings(pg, shape, seconds, model, progress)


def _video_settings(pg, shape: str, seconds: float, model: Optional[str], progress: Callable[[str], None]) -> None:
    """From Image mode: switch to Video / Frames and set aspect, x1, model, length. Raises OutOfCredits."""
    _open_settings(pg)
    _pick(pg, "Video")
    pg.wait_for_timeout(400)
    _pick(pg, "Frames")
    pg.wait_for_timeout(300)
    _pick(pg, shape)
    _pick(pg, "720p", required=False)  # gone in Dec 2026: the model decides the resolution
    _pick(pg, "x1", required=False)
    pg.get_by_role("button", name="Select model family").click()
    pg.wait_for_timeout(500)
    opt = pg.get_by_role("menuitem", name=re.compile(re.escape(model or MODEL), re.I))
    if not opt.count():
        pg.keyboard.press("Escape")
        raise FlowVideoError(f"Flow has no video model called {model or MODEL!r}")
    opt.first.click()
    pg.wait_for_timeout(500)
    _open_settings(pg)  # picking a model can close the popover; the length slider depends on the model
    _set_length(pg, seconds)
    cost = _cost(pg)
    pg.get_by_role("button", name="Settings trigger").click()
    pg.wait_for_timeout(400)
    if pg.get_by_role("button", name="Insufficient credits warning").count():
        raise OutOfCredits(f"Flow says this account doesn't have enough credits for a video clip "
                           f"({model or MODEL}, {cost or 'cost unknown'} each). Add credits in Flow, or use push-ins.")
    progress(f"Veo: {model or MODEL}, {cost or 'cost unknown'} per clip")


def _cost(pg) -> Optional[str]:
    """The "N credits" Flow shows in the settings popover for the current settings."""
    try:
        hits = pg.evaluate("""() => [...document.querySelectorAll('.cdk-overlay-container *')]
            .filter(e => e.childElementCount === 0 && /\\d+\\s*credits?/i.test(e.innerText || '')).map(e => e.innerText.trim())""")
    except Exception:  # noqa: BLE001
        return None
    return hits[0] if hits else None


def _set_length(pg, seconds: float) -> None:
    """Flow's Length slider: steps 0..7 are 3..10 seconds. Models without a slider keep their fixed length."""
    rng = pg.locator("input[type=range][aria-label='Length']")
    if not rng.count():
        return
    step = int(min(7, max(0, round(seconds) - 3)))
    rng.first.evaluate("""(e, v) => { const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
        set.call(e, String(v)); e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})) }""", step)
    pg.wait_for_timeout(250)


def _set_start(pg, name: str) -> None:
    """Put an uploaded file in the Start frame slot."""
    pg.get_by_role("button", name="Start", exact=True).click()
    pg.wait_for_timeout(700)
    try:
        fi._panel(pg)
    except Exception:  # noqa: BLE001 - the slot may open the Uploads tab directly
        pass
    opt = fi._find(pg, name)
    if not opt.count():
        raise FlowVideoError(f"start frame {name} is not in Flow's uploads")
    opt.first.click()
    pg.wait_for_timeout(600)
    fi._close_panel(pg)


def _finished_videos(body: str) -> list[tuple[str, list[str], list[str]]]:
    """(media id, candidate links, strings) for each record in a Flow reply that may hold a finished clip.

    Old style: one flow-content.google/video/<id> link. New style (Dec 2026): .../asb/... links with no id or type
    in them; the record can also carry the start frame's picture link, so these are only candidates: animate()
    keeps the one that really downloads as a video."""
    out = []
    for line in body.splitlines():
        if not line.startswith("[["):
            continue
        try:
            data = json.loads(line)
        except ValueError:
            continue
        for rec in fi._records(data):
            strs = fi._strings(rec)
            old = next((m for m in map(VIDEO_URL.fullmatch, strs) if m), None)
            if old:
                out.append((old.group(1), [old.group(0)], strs))
                continue
            links = [x for x in strs if fi.ASB_URL.fullmatch(x)]
            if links:
                out.append((rec[0], sorted(set(links), key=links.count, reverse=True), strs))
    return out


def _download(pg, link: str, tries: int = 3) -> Optional[bytes]:
    """The clip's MP4, or None.

    A finished clip's record holds one asb link; on its own it serves the poster (a JPEG). Flow's own player
    asks for flow.google.com/asb/<token>=mm,22,15 (22 = 720p MP4), which serves the video (checked 2026-12-13)."""
    url = link.replace("\\u0026", "&").replace("\\u003d", "=")
    if fi.ASB_URL.fullmatch(url):
        token = url.split("/asb/", 1)[1].split("=", 1)[0]
        urls = [f"https://flow.google.com/asb/{token}=mm,22,15", f"https://lh3.googleusercontent.com/asb/{token}=mm,22,15",
                f"https://flow.google.com/asb/{token}=dv"]
    else:
        urls = [url]
    for i in range(tries):
        for u in urls:  # a video's plain asb link can serve a still preview; "=dv" serves the MP4
            try:
                r = pg.request.get(u, timeout=120000)
                if r.ok and r.headers.get("content-type", "").startswith("video/"):
                    return r.body()
            except Exception:  # noqa: BLE001
                pass
        if i < tries - 1:
            time.sleep(3)
    return None


def animate(aspect: str, tasks: list[tuple[str, Path, str, float]],
            on_done: Callable[[str, Optional[bytes], str], None],
            progress: Callable[[str], None] = lambda m: None, model: Optional[str] = None) -> None:
    """tasks: (key, start frame file, motion prompt, seconds). on_done(key, mp4 bytes or None, message) for each."""
    from playwright.sync_api import sync_playwright

    if not tasks:
        return
    fi.open_chrome()
    with sync_playwright() as pw:
        browser = fi.connect(pw)
        pg = fi._page(browser)
        # Upload the start frames while Flow is still in Image mode: the upload button ("Add ingredients")
        # only exists there; in Video / Frames mode the composer shows Start / End slots instead.
        shape = aspect if aspect in ("16:9", "9:16") else "16:9"
        fi._prepare(pg, shape, progress)
        names = fi.upload(pg, sorted({t[1] for t in tasks}), progress)
        fi._close_panel(pg)
        _video_settings(pg, shape, max(t[3] for t in tasks), model, progress)
        # the same start frame with the same prompt can't be told apart in Flow's replies: make each prompt unique
        todo = [(k, f, f"{fi.flat(p)} [{k}]") for k, f, p, _ in tasks]
        sent: dict[str, tuple[str, float]] = {}
        ready: list[tuple[str, str, list[str], str]] = []  # (key, media id, candidate links, prompt)
        not_video: set[str] = set()  # links that turned out to be pictures (start frames), skipped from now on
        refused: list[tuple[str, str, str]] = []
        tries: dict[str, int] = {}
        seen: set[str] = set()

        def on_resp(req) -> None:
            # "requestfinished", not "response": the body is complete, so reading it can't hang on a
            # long-lived Flow stream (that froze the whole job before).
            if "batchexecute" not in req.url or not sent:
                return
            try:
                r = req.response()
                body = r.text() if r else ""
            except Exception:  # noqa: BLE001
                return
            for mid, links, strs in _finished_videos(body):
                links = [x for x in links if x not in not_video]
                if mid in seen or not links:
                    continue
                flats = {fi.flat(s) for s in strs}
                hit = next((p for p in sent if p in flats), None)
                if hit:
                    seen.add(mid)
                    ready.append((sent[hit][0], mid, links, hit))
            for line in body.splitlines():
                if not line.startswith("[[") or VIDEO_URL.search(line) or fi.ASB_URL.search(line):
                    continue
                try:
                    strs = fi._strings(json.loads(line))
                except ValueError:
                    continue
                hit = next((p for p in sent if p in {fi.flat(x) for x in strs}), None)
                if hit:
                    kind, text = fi._classify([x for x in strs if fi.flat(x) != hit])
                    if kind:
                        refused.append((hit, kind, text))

        pg.on("requestfinished", on_resp)
        quota_before = len(fi._quota_msgs(pg))  # old failed tiles still on the page don't count
        by_key = {k: (f, p) for k, f, p in todo}
        n = 0
        try:
            while todo or sent:
                fi.STOP_CHECK()  # Cancel pressed: stop (clips Flow is already making still finish there)
                while todo and len(sent) < CONCURRENCY:
                    k, f, p = todo.pop(0)
                    tries[k] = tries.get(k, 0) + 1
                    try:
                        _set_start(pg, names[f])
                        fi._submit(pg, p)
                    except Exception as e:  # noqa: BLE001
                        n += 1
                        on_done(k, None, f"Flow: {e}")
                        continue
                    sent[p] = (k, time.time())
                    progress(f"Veo: sent {k} ({n}/{len(tasks)} done)")
                pg.wait_for_timeout(2000)
                quota = fi._screen_quota(pg, quota_before)
                while refused:
                    p, kind, text = refused.pop(0)
                    if p not in sent:
                        continue
                    k = sent.pop(p)[0]
                    fi._log_error("video-" + kind, k, text)
                    if kind == "quota":
                        quota = quota or text
                    elif kind == "demand" and tries[k] < fi.TRIES:
                        todo.append((k, *by_key[k]))
                    else:
                        n += 1
                        on_done(k, None, f"Flow refused it ({kind}): {text[:200]}")
                if quota:
                    raise fi.FlowQuotaError(f"{fi.QUOTA_HELP} (Flow: {quota[:200]})")
                while ready:
                    k, mid, links, p = ready.pop(0)
                    if p not in sent:
                        continue
                    data = None
                    for link in links:
                        data = _download(pg, link, tries=1 if fi.ASB_URL.fullmatch(link) else 3)
                        if data:
                            break
                        not_video.add(link)
                    if not data:
                        seen.discard(mid)  # only a picture so far (the start frame): keep waiting for the clip
                        continue
                    sent.pop(p)
                    n += 1
                    on_done(k, data, "Veo")
                for p, (k, t) in list(sent.items()):
                    if time.time() - t > TIMEOUT:
                        sent.pop(p)
                        if tries[k] < fi.TRIES:
                            todo.append((k, *by_key[k]))
                        else:
                            n += 1
                            on_done(k, None, f"Flow gave no clip in {TIMEOUT} s, {fi.TRIES} tries")
        finally:
            pg.remove_listener("requestfinished", on_resp)
            browser.close()
