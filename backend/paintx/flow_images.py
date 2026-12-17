"""Pictures made in Google Flow (flow.google.com) by driving a Chrome window, so Flow works like an API.

How it works:
- The app opens its own Chrome (profile ~/.paintx/flow-chrome, control port 9333). You sign in to Flow there once;
  the profile keeps you signed in. Your everyday Chrome is not touched.
- In one Flow project (remembered in ~/.paintx/flow.json) it sets Image / the channel's aspect / x1, then types
  up to 12 prompts back to back (Flow draws them at the same time); as each comes back the next is sent, until all
  are done.
- Every finished picture comes back in one of Flow's own responses holding both the prompt and the picture's link,
  so each picture is matched to its beat by its prompt, whatever order they finish in.

Flow's page can change: the parts that depend on it are the role/label names in _prepare() and _submit(), and the
response parsing in _finished().
"""

from __future__ import annotations

import hashlib
import json
import shutil
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Callable, Optional

PORT = 9333
HOME = "https://flow.google.com/"
PROFILE = Path.home() / ".paintx" / "flow-chrome"
STATE = Path.home() / ".paintx" / "flow.json"
CHROME = "Google Chrome"
ASPECTS = {"16:9", "4:3", "1:1", "3:4", "9:16"}
PROMPT_BOX = "What do you want to create?"
IMAGE_URL = re.compile(r"https://flow-content\.google/image/([0-9a-f-]{36})[^\s\"]*")
# Since Dec 2026 Flow hands finished pictures out as lh3.googleusercontent.com/asb/... (or flow.google.com/asb/...)
# links with no id in them; the id is then the first field of the record that holds the link.
ASB_URL = re.compile(r"https://(?:lh3\.googleusercontent\.com|flow\.google\.com)/asb/[A-Za-z0-9_\-]+[^\s\"]*")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


# Called in every waiting loop. The app sets it to its job runner's check_cancel(), which raises to stop the job
# when you press Cancel; on its own (the CLI) it does nothing.
STOP_CHECK: Callable[[], None] = lambda: None


class FlowError(Exception):
    pass


class FlowQuotaError(FlowError):
    """This Google account is out of Flow quota: switch accounts in the Flow window, then build again."""


class FlowStalled(FlowError):
    """No picture finished for STALL_S seconds, or downloads keep failing: stop instead of hanging."""


STALL_S = 600  # no picture finished (made or failed) for this long while work remains: stop with an error
DOWNLOAD_S = 45  # the most one picture's download may take, all tries together
DOWNLOAD_FAILS_IN_ROW = 6  # this many failed downloads in a row: Flow's links are broken right now, stop
RETRY_HELP = "The pictures already made are kept: press Retry to continue from where it stopped."


# ---------------------------------------------------------------- pictures Flow made that we couldn't download
# Kept (by prompt) so Retry fetches them again instead of drawing them anew (and spending quota).
def _unfetched_file() -> Path:
    state = globals().get("STATE")
    return (Path(state).parent if state else Path(tempfile.gettempdir())) / "flow-unfetched.json"


def _unfetched() -> dict[str, dict]:
    try:
        return json.loads(_unfetched_file().read_text())
    except Exception:  # noqa: BLE001
        return {}


def _prompt_id(prompt: str) -> str:
    return hashlib.sha1(flat(prompt).encode()).hexdigest()[:20]


def _set_unfetched(prompt: str, entry: Optional[dict]) -> None:
    try:
        all_ = _unfetched()
        cutoff = time.time() - 3 * 86400  # Flow's links don't last forever
        all_ = {k: v for k, v in all_.items() if v.get("t", 0) > cutoff}
        if entry:
            all_[_prompt_id(prompt)] = {**entry, "t": time.time()}
        else:
            all_.pop(_prompt_id(prompt), None)
        _unfetched_file().write_text(json.dumps(all_))
    except Exception:  # noqa: BLE001
        pass


# What Flow says when a picture fails. Matched against the strings of Flow's own replies and its on-screen alerts.
QUOTA = re.compile(r"quota|RESOURCE_EXHAUSTED|(daily|usage|generation|monthly) limit|limit (reached|resets|will reset)|"
                   r"out of (credits|generations)|no (credits|generations) (left|remaining)|reached your", re.I)
DEMAND = re.compile(r"high demand|heavy (load|traffic)|HIGH_TRAFFIC|overloaded|UNAVAILABLE|too many requests|"
                    r"try again (later|in a)|temporarily|STATUS_FAILED|PUBLIC_ERROR", re.I)
POLICY = re.compile(r"policy|unsafe|violat|not allowed|can.t (make|generate|create)", re.I)
TRIES = 4  # a picture Flow refuses for high demand (or never answers) is sent again up to this many times
QUOTA_HELP = ("Flow says this Google account is out of quota. Switch to another Google account in the Flow "
              "Chrome window, then press Build again: the pictures already made are kept.")


def _log_error(kind: str, key: str, text: str) -> None:
    """Keep Flow's raw failure text, so new wordings can be added to the patterns above."""
    try:
        state = globals().get("STATE")
        folder = Path(state).parent if state else Path(tempfile.gettempdir())
        with (folder / "flow-errors.log").open("a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {kind} {key}: {' '.join(text.split())[:500]}\n")
    except Exception:  # noqa: BLE001
        pass


def _classify(strs: list[str]) -> tuple[Optional[str], str]:
    """('quota' | 'demand' | 'policy' | None, the matching text) for the strings of one Flow reply line."""
    for kind, rx in (("quota", QUOTA), ("policy", POLICY), ("demand", DEMAND)):
        hit = next((x for x in strs if len(x) < 2000 and rx.search(x)), None)
        if hit:
            return kind, hit
    return None, ""


def _quota_msgs(pg) -> list[str]:
    """Flow's on-screen quota messages (alerts, and failed tiles saying the usage limit was reached)."""
    try:
        msgs = pg.evaluate("""() => [...document.querySelectorAll(
            '[role=alert],[role=status],[aria-live],[role=dialog],[class*=toast],[class*=snack],[class*=error]')]
            .map(e => e.innerText.trim()).filter(t => t && t.length < 600)""")
    except Exception:  # noqa: BLE001
        return []
    return [m for m in msgs if QUOTA.search(m)]


def _screen_quota(pg, before: int) -> Optional[str]:
    """A quota message that came up during this run (failed tiles left from an earlier run do not count)."""
    msgs = _quota_msgs(pg)
    return msgs[-1] if len(msgs) > before else None


def flat(prompt: str) -> str:
    """Flow's box is one line: newlines would split it into paragraphs (or send it)."""
    return " ".join(prompt.split())


def _port_up() -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=1).read()
        return True
    except OSError:
        return False


def status() -> dict:
    return {"profile": PROFILE.exists(), "running": _port_up()}


def open_chrome(url: str = HOME) -> None:
    """Start the app's own Chrome (a separate profile with a control port) unless it is running already."""
    if _port_up():
        return
    PROFILE.mkdir(parents=True, exist_ok=True)
    subprocess.run(["open", "-na", CHROME, "--args", f"--user-data-dir={PROFILE}", f"--remote-debugging-port={PORT}",
                    "--no-first-run", "--no-default-browser-check", url], check=True)
    for _ in range(40):
        if _port_up():
            return
        time.sleep(0.5)
    raise FlowError("Chrome did not start (is Google Chrome installed in /Applications?)")


RELAUNCH_HELP = ("Lost control of the Flow Chrome. This happens after Chrome updates itself in the background "
                 "(a “Relaunch to update” button shows in that window): click it, or quit that Chrome (⌘Q) and "
                 "LBRich opens it again. You stay signed in. Anything Flow already made is kept in your Flow project.")


def connect(pw):
    """Attach to the app's Chrome. Turns the errors of a Chrome that updated under us into one clear message."""
    try:
        return pw.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
    except Exception as e:  # noqa: BLE001
        if "not supported" in str(e) or "has been closed" in str(e):
            raise FlowError(RELAUNCH_HELP) from e
        raise


def lost_chrome(e: BaseException) -> bool:
    """True for Playwright errors meaning the Chrome / tab went away under us (closed, crashed, or updated)."""
    return "has been closed" in str(e) or "Browser context management is not supported" in str(e)


def _load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def _save_state(d: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(d, indent=2))


def _strings(x) -> list[str]:
    """Every string inside a Flow response, with JSON-inside-a-string unpacked."""
    out: list[str] = []
    stack = [x]
    while stack:
        v = stack.pop()
        if isinstance(v, str):
            out.append(v)
            if v[:1] in "[{":
                try:
                    stack.append(json.loads(v))
                except ValueError:
                    pass
        elif isinstance(v, list):
            stack.extend(v)
        elif isinstance(v, dict):
            stack.extend(v.values())
    return out


def _records(x):
    """Lists that look like one Flow media record: [id, project id, ...], with JSON-in-strings unpacked."""
    stack = [x]
    while stack:
        v = stack.pop()
        if isinstance(v, str) and v[:1] in "[{":
            try:
                stack.append(json.loads(v))
            except ValueError:
                pass
        elif isinstance(v, list):
            if len(v) > 2 and isinstance(v[0], str) and UUID.fullmatch(v[0]) and isinstance(v[1], str) and UUID.fullmatch(v[1]):
                yield v
            else:
                stack.extend(v)
        elif isinstance(v, dict):
            stack.extend(v.values())


def _finished(body: str) -> list[tuple[str, str, list[str]]]:
    """(media id, picture link, strings) for each picture a Flow batchexecute response reports as made.

    Works record by record, so a reply listing several pictures can't pair one picture with another's prompt."""
    out = []
    for line in body.splitlines():
        if not line.startswith("[["):
            continue
        try:
            data = json.loads(line)
        except ValueError:
            continue
        for rec in _records(data):
            strs = _strings(rec)
            old = next((m for m in map(IMAGE_URL.fullmatch, strs) if m), None)
            if old:
                out.append((old.group(1), old.group(0), strs))
                continue
            links = [x for x in strs if ASB_URL.fullmatch(x)]
            if links:  # the picture's own link is repeated in the record; an ingredient's shows up once
                link = max(set(links), key=links.count)
                out.append((rec[0], link, strs))
    return out


def upload_name(f: Path) -> str:
    """The name a reference is uploaded under: its own name plus its content hash, so a changed sheet is a new
    upload and an unchanged one is reused."""
    h = hashlib.sha256(f.read_bytes()).hexdigest()[:10]
    return f"paintx-{re.sub(r'[^A-Za-z0-9-]+', '-', f.parent.name)}-{h}{f.suffix.lower()}"


def _panel(pg) -> None:
    """Open the ingredients panel on its Uploads tab."""
    if not pg.get_by_role("button", name="Upload media").is_visible():
        pg.get_by_role("button", name="Add ingredients to the prompt box").click()
        pg.get_by_role("button", name="Upload media").wait_for(timeout=10000)
    tab = pg.get_by_role("tab", name="Uploads")
    if tab.get_attribute("aria-selected") != "true":
        tab.click()
        pg.wait_for_timeout(600)


def _find(pg, name: str):
    box = pg.get_by_role("textbox", name="Search assets")
    box.fill(name)
    pg.wait_for_timeout(700)
    return pg.get_by_role("option").filter(has_text=name)


def _close_panel(pg) -> None:
    if pg.get_by_role("button", name="Upload media").is_visible():
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(300)


def upload(pg, files: list[Path], progress: Callable[[str], None]) -> dict[Path, str]:
    """Upload every reference that Flow's project does not have yet. Returns {file: its name in Flow}."""
    names = {f: upload_name(f) for f in files}
    if not files:
        return names
    _panel(pg)
    with tempfile.TemporaryDirectory(prefix="paintx-flow-") as tmp:
        for f, name in names.items():
            STOP_CHECK()
            if _find(pg, name).count():
                continue
            progress(f"Flow: uploading {f.parent.name} {f.name}")
            copy = Path(tmp) / name
            shutil.copyfile(f, copy)
            with pg.expect_file_chooser() as fc:
                pg.get_by_role("button", name="Upload media").click()
            fc.value.set_files(str(copy))
            agree = pg.get_by_role("button", name="I agree")  # "Rights to use this image": the user allowed this
            try:
                agree.wait_for(timeout=4000)
                agree.click()
            except Exception:  # noqa: BLE001  (only shown the first time)
                pass
            for _ in range(60):
                if _find(pg, name).count():
                    break
                pg.wait_for_timeout(1000)
            else:
                raise FlowError(f"Flow did not finish uploading {f.name}")
    _find(pg, "")
    _close_panel(pg)
    return names


def _attach(pg, names: list[str]) -> None:
    """Put these uploaded references on the prompt as ingredients."""
    clear = pg.get_by_role("button", name="Clear prompt")
    if clear.count() and clear.first.is_visible():
        clear.first.click()
        pg.wait_for_timeout(300)
    if not names:
        return
    for n in names:
        _panel(pg)
        opt = _find(pg, n)
        if not opt.count():
            raise FlowError(f"reference {n} is not in Flow's uploads")
        opt.first.click()
        pg.wait_for_timeout(500)
    if pg.get_by_role("textbox", name="Search assets").is_visible():
        _find(pg, "")
    _close_panel(pg)
    chips = pg.get_by_role("button", name="Ingredient", exact=True)
    for _ in range(20):  # the chip shows a moment after the pick
        if chips.count() >= len(names):
            break
        pg.wait_for_timeout(250)
    have = chips.count()
    if have < len(names):
        raise FlowError(f"only {have} of {len(names)} references got attached")


def _dismiss(pg) -> None:
    """Close Flow's 'What's new' card if it is up (its Get started turns on after paging through)."""
    dlg = pg.get_by_role("dialog").filter(has_not=pg.get_by_role("button", name="I agree"))
    if not dlg.count():
        return
    start = pg.get_by_role("button", name="Get started")
    for _ in range(20):
        if start.count() and start.is_enabled():
            start.click()
            return
        nxt = dlg.locator("button:not([disabled])").filter(has_not_text=re.compile("changelog|Get started", re.I))
        # the card's pages (and their next arrow) can sit in an iframe inside the dialog
        inner = dlg.frame_locator("iframe").locator("button:not([disabled]):visible")
        if inner.count():
            inner.last.click()
        elif nxt.count():
            nxt.last.click()
        pg.wait_for_timeout(500)
    pg.keyboard.press("Escape")


def _page(browser):
    ctx = browser.contexts[0] if browser.contexts else browser.new_context()
    for p in ctx.pages:
        if p.url.startswith(HOME):
            return p
    return ctx.new_page()


def _prompt_box(pg):
    """Flow's prompt box: the visible one (a new project can show a second, hidden or centred, copy)."""
    boxes = pg.get_by_role("textbox", name=PROMPT_BOX)
    for _ in range(40):
        n = boxes.count()
        for i in range(n - 1, -1, -1):
            if boxes.nth(i).is_visible():
                return boxes.nth(i)
        pg.wait_for_timeout(250)
    return boxes.last


def _prepare(pg, aspect: str, progress: Callable[[str], None], model: Optional[str] = None) -> None:
    """Open the app's Flow project (making one the first time) with Image, the aspect and x1 set."""
    st = _load_state()
    # Flow serves each signed-in Google account under its own path (/u/1/ ...); stay on the one this window shows
    # (switching accounts there is how a used-up quota is handled) and keep a project for each account
    m = re.search(r"flow\.google\.com/u/(\d+)/", pg.url)
    acct = m.group(1) if m else "0"
    key = "project_url" if acct == "0" else f"project_url_u{acct}"
    want = st.get(key)
    home = HOME if acct == "0" else f"{HOME}u/{acct}/"
    if not (want and pg.url.startswith(want)):
        pg.goto(want or home, wait_until="domcontentloaded")
    pg.wait_for_timeout(2500)
    if "/about" in pg.url or "accounts.google.com" in pg.url:
        pg.bring_to_front()
        raise FlowError("not signed in to Flow: sign in in the Chrome window the app opened, then try again")
    if "/project/" not in pg.url:
        progress("Flow: making a project for Paint Explainer")
        pg.get_by_role("button", name="New project").click()
        pg.wait_for_url(re.compile(r"/project/"), timeout=30000)
        pg.wait_for_timeout(2500)
        st[key] = pg.url.split("/edit/")[0]
        _save_state(st)
    _dismiss(pg)
    _close_panel(pg)  # an ingredients panel left open (e.g. by a run that was cut off) blocks every click
    close = pg.get_by_role("button", name="Close", exact=True)  # the agent side panel
    if close.count() and close.first.is_visible():
        close.first.click()
    agent = pg.get_by_role("button", name="Flow Agent")
    if agent.count() and agent.get_attribute("aria-pressed") == "true":
        agent.click()
    box = _prompt_box(pg)
    try:
        box.wait_for(timeout=20000)
    except Exception as e:  # noqa: BLE001
        raise FlowError("Flow's prompt box was not found (the page may have changed)") from e
    # Open the settings popover, unless it's already open (clicking the trigger then would close it)
    if not pg.get_by_role("radio", name="x1", exact=True).is_visible():
        pg.get_by_role("button", name="Settings trigger").click()
        pg.wait_for_timeout(600)
    want = aspect if aspect in ASPECTS else "1:1"
    img = pg.get_by_role("radio", name=re.compile(r"^(image\s*)?image$", re.I))
    (img.first if img.count() else pg.get_by_role("radio", name="Image", exact=True)).click()
    pg.wait_for_timeout(500)  # coming from Video mode, its own aspect radios linger while the popover switches
    # Flow has shown the aspect as radios and (Dec 2026) as a dropdown of menu items like "1:1 Profile".
    # Only a radio that is really on screen counts: a leftover Video-mode one made the click wait 30 s and fail.
    radios = pg.get_by_role("radio", name=want, exact=True)
    radio = next((radios.nth(i) for i in range(radios.count()) if radios.nth(i).is_visible()), None)
    clicked = False
    if radio is not None:
        try:
            radio.click(timeout=3000)
            clicked = True
        except Exception:  # noqa: BLE001 - it went away while the popover switched: use the dropdown
            pass
    if not clicked:
        pg.get_by_role("button", name=re.compile(r"^aspect ratio", re.I)).first.click()
        pg.wait_for_timeout(400)
        pg.get_by_role("menuitemradio", name=re.compile(rf"^{re.escape(want)}\b")).first.click()
        pg.wait_for_timeout(300)
    pg.get_by_role("radio", name="x1", exact=True).click()
    if model:  # e.g. "Nano Banana 2 Lite": cheaper models use fewer (or no) credits
        pg.get_by_role("button", name=re.compile(r"select model family", re.I)).first.click()
        pg.wait_for_timeout(500)
        opt = pg.get_by_role("menuitemradio", name=re.compile(re.escape(model), re.I))
        if not opt.count():
            opt = pg.get_by_role("menuitem", name=re.compile(re.escape(model), re.I))
        if not opt.count():
            pg.keyboard.press("Escape")
            raise FlowError(f"Flow has no model called {model!r} (it offers: see the model menu in Flow)")
        opt.first.click()
        pg.wait_for_timeout(400)
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(400)


def _submit(pg, prompt: str) -> None:
    box = _prompt_box(pg)
    box.click()
    box.fill(prompt)
    go = pg.get_by_role("button", name="Start generation")
    for _ in range(20):
        if go.is_enabled():
            break
        pg.wait_for_timeout(250)
    go.click()
    pg.wait_for_timeout(1200)  # let the box clear before the next prompt


def draw(aspect: str, tasks: list[tuple[str, str]], on_done: Callable[[str, Optional[bytes], str], None],
         progress: Callable[[str], None] = lambda m: None, cancelled: Callable[[], bool] = lambda: False,
         concurrency: int = 12, timeout: int = 180, refs: Optional[dict[str, list[Path]]] = None,
         model: Optional[str] = None) -> None:
    """Make (key, prompt) pairs in Flow. on_done(key, picture bytes or None, error or seconds message) after each.
    refs: {key: character sheet files} uploaded once and attached to that prompt as ingredients."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise FlowError("Playwright is missing: run `uv sync` in the PaintExplainer folder") from e
    if not tasks:
        return
    open_chrome()
    prompts = {flat(p): k for k, p in tasks}
    if len(prompts) < len(tasks):  # two beats with the same prompt cannot be told apart: make them one at a time
        concurrency = 1
    todo = [(k, flat(p)) for k, p in tasks]
    flat_of = dict(todo)  # key -> the prompt as sent
    with sync_playwright() as pw:
        browser = connect(pw)
        pg = _page(browser)
        _prepare(pg, aspect, progress, model)
        refs = refs or {}
        names = upload(pg, sorted({f for fs in refs.values() for f in fs}), progress)
        # Pictures Flow already made last time but we couldn't download: fetch those first, don't redraw them.
        memo, misses = _unfetched(), 0
        for k, p in list(todo):
            m = memo.get(_prompt_id(p))
            if not m or misses >= 3:  # three misses in a row: the old links are gone, just draw again
                continue
            progress(f"Flow: fetching {k}, made last time")
            data = _download(pg, m["mid"], m["link"], budget=12)
            if data:
                misses = 0
                todo.remove((k, p))
                _set_unfetched(p, None)
                on_done(k, data, "Flow")
            else:
                misses += 1
        recovered = len(tasks) - len(todo)
        if not todo:
            browser.close()
            return
        sent: dict[str, tuple[str, float]] = {}  # prompt -> (key, time sent)
        seen: set[str] = set()
        ready: list[tuple[str, str, str]] = []  # (key, media id, link)
        failed: list[tuple[str, str, str]] = []  # (prompt, kind, Flow's text)
        quota_before = len(_quota_msgs(pg))  # old failed tiles still on the page
        tries: dict[str, int] = {}  # key -> times sent
        wait_until: dict[str, float] = {}  # key -> not before (backing off after high demand)
        limit = max(1, concurrency)

        def retry_or_fail(k: str, p: str, why: str) -> bool:
            """Send it again later; False when it has had all its tries."""
            nonlocal limit
            if tries.get(k, 1) >= TRIES:
                return False
            limit = max(2, limit // 2)  # Flow is busy: fewer at once
            wait_until[k] = time.time() + 20 * tries.get(k, 1)
            todo.append((k, p))
            progress(f"Flow: {k} {why}, trying again ({tries.get(k, 1)}/{TRIES - 1})")
            return True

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
            for mid, link, strs in _finished(body):
                if mid in seen:
                    continue
                flats = {flat(s) for s in strs}
                hit = next((p for p in sent if p in flats), None)
                if hit:
                    seen.add(mid)
                    ready.append((sent.pop(hit)[0], mid, link))
            # lines that name one of our prompts but carry no picture: did Flow refuse it?
            for line in body.splitlines():
                if not line.startswith("[[") or IMAGE_URL.search(line) or ASB_URL.search(line):
                    continue
                try:
                    strs = _strings(json.loads(line))
                except ValueError:
                    continue
                flats = {flat(x) for x in strs}
                hit = next((p for p in sent if p in flats), None)
                if not hit:
                    continue
                kind, text = _classify([x for x in strs if flat(x) != hit])
                if kind:
                    failed.append((hit, kind, text))
        pg.on("requestfinished", on_resp)
        done = recovered
        last_done, done_at = done, time.time()  # the watchdog: when a picture last finished
        fails_in_row = 0
        try:
            while (todo or sent) and not cancelled():
                STOP_CHECK()
                now = time.time()
                if done != last_done:
                    last_done, done_at = done, now
                elif now - done_at > STALL_S:
                    raise FlowStalled(f"Flow stopped making progress: no picture finished in {STALL_S // 60} minutes "
                                      f"({done}/{len(tasks)} done). {RETRY_HELP} If it happens again, look at the "
                                      "Flow Chrome window (signed out, a dialog, or a Relaunch to update button).")
                while len(sent) < limit:
                    i = next((i for i, (k, _) in enumerate(todo) if wait_until.get(k, 0) <= now), None)
                    if i is None:
                        break
                    k, p = todo.pop(i)
                    tries[k] = tries.get(k, 0) + 1
                    try:
                        _attach(pg, [names[f] for f in refs.get(k, [])])
                        _submit(pg, p)
                    except Exception as e:  # noqa: BLE001
                        done += 1
                        on_done(k, None, f"Flow: {e}")
                        continue
                    sent[p] = (k, time.time())
                    progress(f"Flow: sent {k} ({done}/{len(tasks)} done)")
                pg.wait_for_timeout(1000)
                quota = _screen_quota(pg, quota_before)
                while failed:
                    p, kind, text = failed.pop(0)
                    if p not in sent:
                        continue
                    k = sent.pop(p)[0]
                    _log_error(kind, k, text)
                    if kind == "quota":
                        quota = quota or text
                        todo.insert(0, (k, p))
                    elif kind == "policy":
                        done += 1
                        on_done(k, None, f"Flow refused this prompt: {text[:200]}")
                    elif not retry_or_fail(k, p, "hit high demand"):
                        done += 1
                        on_done(k, None, f"Flow kept refusing it (high demand) after {TRIES} tries: {text[:160]}")
                if quota:
                    _log_error("quota", "-", quota)
                    raise FlowQuotaError(f"{QUOTA_HELP} (Flow: {quota[:200]})")
                while ready:
                    k, mid, link = ready.pop(0)
                    prompt = flat_of.get(k, "")
                    data = _download(pg, mid, link)
                    done += 1
                    if data:
                        fails_in_row = 0
                        _set_unfetched(prompt, None)
                        on_done(k, data, "Flow")
                        continue
                    fails_in_row += 1
                    _set_unfetched(prompt, {"mid": mid, "link": link})
                    _log_error("download", k, link)
                    on_done(k, None, "Flow made it but the download failed. Retry fetches it again without redrawing")
                    if fails_in_row >= DOWNLOAD_FAILS_IN_ROW:
                        raise FlowStalled(f"Flow is making pictures but the last {fails_in_row} couldn't be downloaded "
                                          f"({done}/{len(tasks)} done). {RETRY_HELP} Pictures Flow already made are "
                                          "fetched again, not redrawn.")
                now = time.time()
                for p, (k, t) in list(sent.items()):
                    if now - t > timeout:
                        sent.pop(p)
                        if retry_or_fail(k, p, f"gave no picture in {timeout} s"):
                            continue
                        done += 1
                        on_done(k, None, f"Flow gave no picture in {timeout} s, {TRIES} tries (see the Flow window)")
        finally:
            pg.remove_listener("requestfinished", on_resp)
            browser.close()  # only drops the connection; Chrome stays open and signed in


def _download(pg, mid: str, link: str, budget: float = DOWNLOAD_S) -> Optional[bytes]:
    """The full-size picture: try Flow's signed link, then the tile's own link at original size.

    Flow's signed links can be briefly unavailable just after generation. Retry them before
    falling back to the rendered tile, which can appear a little later than the response.
    Gives up after `budget` seconds in all, so one bad picture can't hold up the whole run.
    """
    deadline = time.time() + budget
    link = link.replace("\\u0026", "&").replace("\\u003d", "=")
    # asb links serve a small preview unless asked for the original size (=s0)
    first = [link.split("=", 1)[0] + "=s0", link] if ASB_URL.fullmatch(link) else [link]
    for attempt in range(4):
        urls = first + _tile_urls(pg, mid)
        for url in dict.fromkeys(urls):
            left = deadline - time.time()
            if left <= 1:
                return None
            try:
                r = pg.request.get(url, timeout=min(15000, left * 1000))
                if r.ok and r.headers.get("content-type", "").startswith("image/"):
                    data = r.body()
                    if data:
                        return data
            except Exception:  # noqa: BLE001
                continue
        if attempt < 3 and time.time() + attempt + 1 < deadline:
            pg.wait_for_timeout(1000 * (attempt + 1))
    return None


def _tile_urls(pg, mid: str) -> list[str]:
    try:
        src = pg.locator(f'img[data-media-id="{mid}"]').first.get_attribute("src", timeout=3000) or ""
    except Exception:  # noqa: BLE001
        return []
    return [src.rsplit("=", 1)[0] + "=s0"] if src else []


if __name__ == "__main__":  # quick check: python -m paintx.flow_images "a prompt"
    import sys
    out = Path("flow-test.png")
    draw("1:1", [("test", " ".join(sys.argv[1:]) or "a black ink doodle of a happy cat, white background")],
         lambda k, d, m: (out.write_bytes(d), print(k, m, out)) if d else print(k, m), progress=print)
