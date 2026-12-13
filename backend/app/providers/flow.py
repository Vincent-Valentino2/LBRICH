"""Google Flow image provider (primary image source).

Drives a real Google Chrome window with a persistent profile in
`.flow-profile/`. The user signs in to Google there once, themselves;
the session is reused for every job. All calls must run on the `browser`
job thread (Playwright's sync API is single-threaded).
"""

from __future__ import annotations

import base64
import logging
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import settings
from app.providers import flow_selectors as S

log = logging.getLogger("lbrich.flow")


class FlowError(RuntimeError):
    pass


class FlowSignedOut(FlowError):
    pass


class FlowProfileBusy(FlowError):
    pass


def _profile_pid() -> int | None:
    try:
        return int(os.readlink(settings.flow_profile_dir / "SingletonLock").rsplit("-", 1)[1])
    except (OSError, ValueError, IndexError):
        return None


CDP_PORT = 9333


def cdp_up() -> bool:
    import urllib.request

    try:
        urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout=1).read()
        return True
    except OSError:
        return False


def launch_chrome(url: str | None = None) -> None:
    """Start the shared Flow Chrome (Flow profile + control port) unless it's already running."""
    if cdp_up():
        return
    settings.flow_profile_dir.mkdir(parents=True, exist_ok=True)
    if _profile_in_use():
        # An older plain window (no control port) holds the profile — quit it gracefully first.
        finish_signin()
    args = [f"--user-data-dir={settings.flow_profile_dir}", f"--remote-debugging-port={CDP_PORT}",
            "--no-first-run", "--no-default-browser-check", "--mute-audio", url or settings.flow_url]
    if sys.platform == "darwin":
        subprocess.run(["open", "-na", "Google Chrome", "--args", *args], check=True)
    else:
        subprocess.Popen(["google-chrome", *args])
    for _ in range(60):
        if cdp_up():
            return
        time.sleep(0.5)
    raise FlowError("The Flow Chrome didn't start — is Google Chrome installed?")


def finish_signin(timeout: float = 15.0) -> bool:
    """Gracefully quit the *Flow-profile* Chrome (never the user's own Chrome) so cookies are saved."""
    import signal

    pid = _profile_pid()
    if pid is None or not _profile_in_use():
        return True
    cmd = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True).stdout
    if str(settings.flow_profile_dir) not in cmd:
        return False  # not ours — leave it alone
    os.kill(pid, signal.SIGTERM)
    deadline = time.time() + timeout
    while time.time() < deadline and _profile_in_use():
        time.sleep(0.3)
    return not _profile_in_use()


def _profile_in_use() -> bool:
    """Chrome holds a SingletonLock symlink ('host-pid') while a window uses the profile."""
    lock = settings.flow_profile_dir / "SingletonLock"
    try:
        target = os.readlink(lock)
    except OSError:
        return False
    try:
        pid = int(target.rsplit("-", 1)[1])
        os.kill(pid, 0)
        return True
    except (ValueError, IndexError, ProcessLookupError):
        return False
    except PermissionError:
        return True


@dataclass
class FlowStatus:
    browser_open: bool
    signed_in: bool
    url: str | None
    signin_window_open: bool = False


class FlowBrowser:
    def __init__(self) -> None:
        self._pw = None
        self._browser = None
        self._ctx = None
        self._page = None

    # ---------- lifecycle ----------
    # One shared Flow Chrome for all of LBRich (images, Flow Music, explainer batches):
    # a normal Google Chrome on the Flow profile with a local control port, attached
    # over CDP. It isn't an "automated" browser, so Google sign-in works right in it.
    def _ensure(self):
        if self._page and not self._page.is_closed() and self._browser and self._browser.is_connected():
            return self._page
        from playwright.sync_api import sync_playwright

        self.close()
        launch_chrome()
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.connect_over_cdp(f"http://127.0.0.1:{CDP_PORT}")
        self._browser.on("disconnected", lambda *_: self._reset())
        self._ctx = self._browser.contexts[0] if self._browser.contexts else self._browser.new_context()
        self._ctx.on("response", self._sniff_media)
        flow_pages = [p for p in self._ctx.pages if p.url.startswith(settings.flow_url)]
        self._page = flow_pages[0] if flow_pages else (self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page())
        return self._page

    media_seen: list[dict[str, Any]] = []

    def _sniff_media(self, resp) -> None:
        """Remember audio responses (how Flow Music delivers songs)."""
        try:
            ctype = resp.headers.get("content-type", "")
            if ctype.startswith("audio/") or resp.url.split("?")[0].endswith((".mp3", ".wav", ".m4a", ".ogg")):
                self.media_seen.append({"url": resp.url, "type": ctype, "status": resp.status, "t": time.time()})
                del self.media_seen[:-200]
        except Exception:  # noqa: BLE001
            pass

    def _reset(self) -> None:
        self._browser = None
        self._ctx = None
        self._page = None

    def close(self) -> None:
        """Disconnect only — the Flow Chrome keeps running and stays signed in."""
        try:
            if getattr(self, "_browser", None):
                self._browser.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:  # noqa: BLE001
            pass
        self._pw = self._browser = self._ctx = self._page = None

    # ---------- public ----------
    def signin(self, target: str = "flow") -> dict[str, Any]:
        """Bring the shared Flow Chrome forward on Flow / Flow Music so you can sign in there."""
        page = self._ensure()
        url = settings.flow_music_url if target == "music" else settings.flow_url
        if target == "music":
            page = next((p for p in self._ctx.pages if "flowmusic.app" in p.url), None) or self._ctx.new_page()
        if not page.url.startswith(url):
            page.goto(url, wait_until="domcontentloaded")
        page.bring_to_front()
        return {"opened": True, "message": "Sign in to Google in the Flow Chrome window — you can leave it open."}

    def open(self) -> FlowStatus:
        page = self._ensure()
        if not page.url.startswith(settings.flow_url):
            page.goto(settings.flow_url, wait_until="domcontentloaded")
        page.bring_to_front()
        self._settle(page)
        return self.status()

    def _settle(self, page, wait_ms: int = 4000) -> None:
        """Wait for the app shell and decline the optional-cookies banner."""
        try:
            page.locator("[aria-label^='Google Account' i], a[aria-label='Sign in' i]").first.wait_for(timeout=wait_ms)
        except Exception:  # noqa: BLE001
            pass
        self._try_click(page, S.COOKIE_DECLINE, timeout=800)

    def calibrate(self, click: str | None = None, role: str = "button", wait_ms: int = 2500, url: str | None = None,
                  fill_label: str | None = None, fill_text: str | None = None) -> dict[str, Any]:
        """Calibration helper: open a URL / fill a field / click a control by accessible name, then inspect."""
        self._ensure()
        page = self._ctx.pages[-1] if self._ctx and self._ctx.pages else self._page
        if url:
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(wait_ms)
            self._try_click(page, S.COOKIE_DECLINE, timeout=800)
        if fill_label and fill_text:
            box = page.locator(f"[aria-label='{fill_label}']").first
            box.click()
            box.fill(fill_text)
        if click:
            loc = page.get_by_role(role, name=re.compile(click, re.I)).first  # type: ignore[arg-type]
            loc.click(timeout=5000)
            page.wait_for_timeout(wait_ms)
        return self.inspect()

    def status(self) -> FlowStatus:
        if (not self._page or self._page.is_closed()) and cdp_up():
            # The Flow Chrome is running (e.g. after a restart or a batch draw detached us): look at it
            # instead of reporting "not connected". Attaching doesn't open or navigate anything.
            try:
                self._ensure()
            except Exception:  # noqa: BLE001
                log.debug("couldn't attach to the Flow Chrome", exc_info=True)
        if not self._page or self._page.is_closed():
            return FlowStatus(False, False, None, signin_window_open=False)
        url = self._page.url
        signed_out = any(re.search(h, url) for h in S.SIGNED_OUT_HINTS)
        signed_in = False
        if not signed_out:
            try:  # the account avatar only renders for a signed-in session
                signed_in = self._page.locator("[aria-label^='Google Account' i]").count() > 0
                signed_out = self._page.locator("a[aria-label='Sign in' i]").count() > 0
            except Exception:  # noqa: BLE001
                pass
        return FlowStatus(True, signed_in and not signed_out and url.startswith(settings.flow_url), url)

    def inspect(self) -> dict[str, Any]:
        """List visible controls — used to calibrate flow_selectors.py."""
        self._ensure()
        page = self._ctx.pages[-1] if self._ctx and self._ctx.pages else self._page  # newest tab
        shot = settings.media_dir / "flow-debug" / f"inspect-{int(time.time())}.png"
        shot.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(shot))
        controls = page.evaluate(
            """() => [...document.querySelectorAll('button,[role=button],[role=tab],[role=radio],textarea,input,[contenteditable=true],a')]
              .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 })
              .slice(0, 200)
              .map(e => ({ tag: e.tagName.toLowerCase(), role: e.getAttribute('role'), label: e.getAttribute('aria-label'),
                           text: (e.innerText || e.value || '').trim().slice(0, 60), placeholder: e.getAttribute('placeholder') }))"""
        )
        return {"url": page.url, "screenshot": shot.relative_to(settings.media_dir).as_posix(), "controls": controls,
                "media_seen": self.media_seen[-20:]}

    def generate(self, prompt: str, count: int, aspect: str | None, out_dir: Path, on_progress=None) -> list[Path]:
        page = self._ensure()
        say = on_progress or (lambda *_: None)

        say(5, "Opening Flow")
        page.goto(settings.flow_url, wait_until="domcontentloaded")
        self._settle(page, 8000)
        if not self.status().signed_in:
            raise FlowSignedOut("Flow isn't signed in. Use “Sign in to Flow” in LBRich, then quit that Chrome window.")

        # A fresh Flow project per job keeps results separate and easy to find.
        say(10, "Creating Flow project")
        if not self._try_click(page, S.NEW_PROJECT, timeout=8000):
            self._debug_shot(page, "no-new-project")
            raise FlowError("Couldn't find “New project” in Flow")
        box = self._first(page, S.PROMPT_BOX, timeout=15000)
        if box is None:
            self._debug_shot(page, "no-prompt-box")
            raise FlowError("Couldn't find Flow's prompt box — re-run /api/flow/inspect and update flow_selectors.py")

        say(18, "Setting image mode, aspect ratio and count")
        self._configure(page, count, aspect)

        # Flow keeps loading earlier pictures for a while (recent items, other projects): wait until the
        # page's images stop changing, so none of them can be mistaken for this job's results.
        before = set(self._image_srcs(page, min_w=256))
        settle_until = time.time() + 15
        quiet_since = time.time()
        while time.time() < settle_until and time.time() - quiet_since < 4:
            page.wait_for_timeout(1000)
            now = set(self._image_srcs(page, min_w=256))
            if not now <= before:
                before |= now
                quiet_since = time.time()
        say(25, "Typing prompt")
        box.click()
        try:
            box.fill(prompt)
        except Exception:  # noqa: BLE001 - contenteditable fallback
            page.keyboard.press("Meta+A")
            page.keyboard.type(prompt, delay=4)

        say(30, "Generating in Flow")
        if not self._try_click(page, [s for s in S.SUBMIT if s[0] != "key"], timeout=4000):
            box.press("Enter")

        submitted = time.time()
        deadline = submitted + settings.flow_timeout_sec
        found: list[str] = []
        stable_since = None
        want_ratio = {"16:9": 16 / 9, "9:16": 9 / 16, "1:1": 1.0}.get(aspect or "")
        while time.time() < deadline:
            from app.jobs import check_cancel

            check_cancel()
            page.wait_for_timeout(2500)
            self._raise_if_flow_error(page)
            if time.time() - submitted < 8:  # Flow can't finish this fast: anything showing up now is old
                before |= set(self._image_srcs(page, min_w=256))
                continue
            new = [s for s, w, h in self._image_sizes(page, min_w=512) if s not in before
                   and (want_ratio is None or abs((w / h) - want_ratio) / want_ratio < 0.12)]
            if len(new) != len(found):
                found, stable_since = new, time.time()
                say(min(85, 35 + 50 * len(found) / max(1, count)), f"Flow returned {len(found)}/{count} image(s)")
            if len(found) >= count or (found and stable_since and time.time() - stable_since > 15):
                break
        if not found:
            self._debug_shot(page, "timeout")
            raise FlowError("Flow didn't return images in time (saved a debug screenshot in media/flow-debug)")

        say(90, "Downloading images")
        out_dir.mkdir(parents=True, exist_ok=True)
        paths: list[Path] = []
        for i, src in enumerate(found[:count]):
            data = self._fetch(page, src)
            ext = ".png" if data[:4] == b"\x89PNG" else ".jpg" if data[:2] == b"\xff\xd8" else ".webp"
            p = out_dir / f"flow-{int(time.time())}-{i}{ext}"
            p.write_bytes(data)
            paths.append(p)
        return paths

    def _configure(self, page, count: int, aspect: str | None) -> None:
        if not self._try_click(page, S.SETTINGS_TRIGGER, timeout=4000):
            log.warning("Flow settings trigger not found; using Flow's current settings")
            return
        page.wait_for_timeout(500)
        self._try_click(page, S.IMAGE_MODE, timeout=2000)
        if aspect and aspect in S.ASPECT_OPTION and self._try_click(page, S.ASPECT_TRIGGER, timeout=2000):
            page.wait_for_timeout(300)
            if not self._try_click(page, S.ASPECT_OPTION[aspect], timeout=2000):
                page.keyboard.press("Escape")
        self._try_click(page, S.COUNT(max(1, min(4, count))), timeout=2000)
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

    @staticmethod
    def _raise_if_flow_error(page) -> None:
        """Surface Flow's own errors (quota, policy) instead of waiting for the timeout."""
        try:
            msg = page.evaluate(
                """() => { const el = [...document.querySelectorAll('[role=alert],[aria-live=assertive],[aria-live=polite]')]
                     .map(e => e.innerText.trim()).find(t => /(credit|quota|limit|couldn.t|failed|policy|try again)/i.test(t));
                   return el || null }"""
            )
        except Exception:  # noqa: BLE001
            return
        if msg:
            raise FlowError(f"Flow: {msg[:300]}")

    # ---------- helpers ----------
    def _locate(self, page, strat):
        kind, value = strat
        if kind == "role":
            role, name = value
            return page.get_by_role(role, name=re.compile(name, re.I)).first
        if kind == "text":
            return page.get_by_text(re.compile(value, re.I)).first
        if kind == "css":
            return page.locator(value).first
        return None

    def _first(self, page, strategies, timeout=3000):
        """First visible match across strategies, polling until `timeout` ms."""
        deadline = time.time() + timeout / 1000
        while True:
            for strat in strategies:
                if strat[0] == "key":
                    continue
                loc = self._locate(page, strat)
                try:
                    if loc is not None and loc.is_visible():
                        return loc
                except Exception:  # noqa: BLE001
                    continue
            if time.time() >= deadline:
                return None
            page.wait_for_timeout(250)

    def _try_click(self, page, strategies, timeout=3000) -> bool:
        loc = self._first(page, strategies, timeout)
        if loc is None:
            return False
        try:
            loc.click(timeout=timeout)
            return True
        except Exception:  # noqa: BLE001
            return False

    @staticmethod
    def _image_sizes(page, min_w: int = 256) -> list[tuple[str, int, int]]:
        return [tuple(x) for x in page.evaluate(
            """(minW) => [...document.images]
              .filter(i => i.naturalWidth >= minW && i.naturalHeight >= minW * 0.5 && i.src && !i.src.startsWith('data:image/svg'))
              .map(i => [i.currentSrc || i.src, i.naturalWidth, i.naturalHeight])""",
            min_w,
        )]

    @staticmethod
    def _image_srcs(page, min_w: int = 256) -> list[str]:
        return page.evaluate(
            """(minW) => [...document.images]
              .filter(i => i.naturalWidth >= minW && i.naturalHeight >= minW * 0.5 && i.src && !i.src.startsWith('data:image/svg'))
              .map(i => i.currentSrc || i.src)""",
            min_w,
        )

    @staticmethod
    def _fetch(page, src: str) -> bytes:
        b64 = page.evaluate(
            """async (src) => {
                const r = await fetch(src, { credentials: 'include' });
                const buf = new Uint8Array(await r.arrayBuffer());
                let s = ''; for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000));
                return btoa(s);
            }""",
            src,
        )
        return base64.b64decode(b64)

    @staticmethod
    def _debug_shot(page, name: str) -> None:
        d = settings.media_dir / "flow-debug"
        d.mkdir(parents=True, exist_ok=True)
        try:
            page.screenshot(path=str(d / f"{name}-{int(time.time())}.png"))
        except Exception:  # noqa: BLE001
            pass


flow = FlowBrowser()
