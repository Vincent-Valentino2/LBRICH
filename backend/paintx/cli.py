"""paintx: Paint Explainer Studio from the command line.

    paintx serve                         the web app on http://127.0.0.1:5190
    paintx import a.json b.json          one project per script (a file may hold a list of them)
    paintx list
    paintx status <id>
    paintx build <id|all> [--steps voice,icons,images,render] [--draft] [--force]
    paintx images <id> --dry-run         what would be made and what it costs
    paintx render <id> [--draft] [--only long|shorts|thumb] [--lang en|id]
    paintx key gemini|tmdb               store a key in the macOS Keychain (hidden input)
    paintx mascot [--file F] [--note N]  set or make the channel mascot sheet
    paintx doctor
"""

from __future__ import annotations

import argparse
import getpass
import shutil
import sys
import webbrowser
from pathlib import Path

from paintx import images, keys, render
from paintx.config import load_channel, mascot_file, root_dir
from paintx.pipeline import STEPS, build
from paintx.schema import blocks
from paintx.store import ProjectStore, all_projects, import_text, status


def _say(msg: str) -> None:
    print(msg, flush=True)


def _store(pid: str) -> ProjectStore:
    st = ProjectStore(pid)
    if not st.exists():
        sys.exit(f"no project {pid!r} (see `paintx list`)")
    return st


def _progress(f: float, msg: str) -> None:
    _say(f"[{f:4.0%}] {msg}")


def cmd_serve(a) -> None:
    import uvicorn

    url = f"http://127.0.0.1:{a.port}"
    _say(f"Paint Explainer Studio on {url}  (Ctrl+C to stop)")
    if not a.no_open:
        webbrowser.open(url)
    uvicorn.run("paintx.server:app", host="127.0.0.1", port=a.port, log_level="warning")


def cmd_import(a) -> None:
    for f in a.files:
        for r in import_text(Path(f).read_text(encoding="utf-8-sig"), Path(f).name):
            if r["status"] == "error":
                _say(f"✗ {r['source']}: {r['error']}")
            else:
                _say(f"✓ {r['status']}: {r['id']}  ({r['title']})")


def cmd_list(a) -> None:
    ch = load_channel()
    for st in all_projects():
        p = st.load()
        s = status(st, p, ch)
        _say(f"{p.id:50s} items {s['items']:2d}  pictures {s['images']}/{s['segments']}  icons {s['icons']}/{s['items']}"
             f"  voice {_voices(s)}  {' '.join(sorted(p.outputs))}")


def _voices(s: dict) -> str:
    """e.g. "en ✓ id ·" (✓ current, ~ out of date, · not made)."""
    return " ".join(f"{lg} {'✓' if v['current'] else '~' if v['made'] else '·'}" for lg, v in s["voices"].items())


def cmd_status(a) -> None:
    st = _store(a.project)
    s = status(st, st.load(), load_channel())
    _say(f"pictures {s['images']}/{s['segments']}, icons {s['icons']}/{s['items']}, voice {_voices(s)}")
    if s["images_stale"]:
        _say("prompt changed since made: " + ", ".join(s["images_stale"]))
    for b in s["blockers"]:
        _say(f"✗ {b}")
    if s["ready"]:
        _say("✓ ready to render")
    for k, o in s["outputs"].items():
        _say(f"  {k}: {st.dir / o['file']}")


def cmd_build(a) -> None:
    steps = a.steps.split(",") if a.steps else STEPS
    bad = [s for s in steps if s not in STEPS]
    if bad:
        sys.exit(f"unknown step(s) {bad}; use {STEPS}")
    ch = load_channel()
    targets = list(all_projects()) if a.project == "all" else [_store(a.project)]
    failed = 0
    for st in targets:
        _say(f"== {st.id}")
        try:
            rep = build(st, ch, steps, draft=a.draft, force=a.force, progress=_progress)
            for k, v in (rep.get("images") or {}).items():
                if v != "ok":
                    _say(f"  ✗ {k}: {v}")
            for k, v in (rep.get("icons") or {}).items():
                if v != "ok":
                    _say(f"  ✗ icon {k}: {v}")
            for f in rep.get("render") or []:
                _say(f"  → {f}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            _say(f"  ✗ {e}")
    if failed:
        sys.exit(1)


def cmd_images(a) -> None:
    st = _store(a.project)
    ch = load_channel()
    keys_ = a.segments.split(",") if a.segments else None
    todo = images.tasks(st, ch, keys_, force=a.force)
    _say(f"{len(todo)} picture(s) with {ch.images.model}, about ${images.estimate(len(todo), ch):.2f}"
         f"{'' if mascot_file() else '  (no mascot sheet yet: characters will not match)'}")
    if a.dry_run:
        for t in todo:
            _say(f"  {t.key}: {t.seg_prompt[:90]}")
        return
    for k, v in images.run(st, ch, todo, progress=_progress).items():
        if v != "ok":
            _say(f"  ✗ {k}: {v}")


def cmd_render(a) -> None:
    st = _store(a.project)
    ch = load_channel()
    p = st.load()
    langs = [a.lang] if a.lang else p.langs()
    if a.only == "thumb":
        _say("\n".join(str(x) for x in render.thumbnail(st, ch)))
    elif a.only == "long":
        for lg in langs:
            _say(str(render.render_long(st, ch, lg, a.draft, _progress)))
    elif a.only == "shorts":
        for lg in langs:
            for b in [b for b in blocks(p.manifest) if b.item and b.item.is_short_highlight]:
                _say(str(render.render_short(st, ch, b.id, lg, a.draft, _progress)))
    else:
        for f in render.render_all(st, ch, a.draft, _progress):
            _say(str(f))


def cmd_key(a) -> None:
    v = getpass.getpass(f"{a.provider} key (hidden): ")
    _say(f"stored in the {keys.set_key(a.provider, v)}")


def cmd_mascot(a) -> None:
    if a.file:
        _say(str(images.set_mascot(Path(a.file).read_bytes())))
    else:
        _say(str(images.make_mascot(load_channel(), a.note or "")))


def cmd_doctor(a) -> None:
    def ok(x) -> str:
        return "✓" if x else "✗"

    _say(f"app folder: {root_dir()}")
    _say(f" {ok(shutil.which('ffmpeg'))} ffmpeg      (brew install ffmpeg)")
    try:
        import edge_tts  # noqa: F401
        has_edge = True
    except ImportError:
        has_edge = False
    _say(f" {ok(has_edge)} edge-tts    Microsoft voice (needs internet)")
    for p in ("gemini", "tmdb", "brave"):
        k, src = keys.lookup(p)
        _say(f" {ok(k)} {p:10s}  {src or 'not set: paintx key ' + p}")
    _say(f" {ok(mascot_file())} mascot      {mascot_file() or 'none yet: Settings → Mascot, or paintx mascot'}")
    ui = Path(__file__).parent / "web" / "dist" / "index.html"
    _say(f" {ok(ui.exists())} web UI      {'built' if ui.exists() else 'cd ui && pnpm install && pnpm run build'}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="paintx", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        sp = sub.add_parser(name, help=help_)
        sp.set_defaults(fn=fn)
        return sp

    sp = add("serve", cmd_serve, "the web app")
    sp.add_argument("--port", type=int, default=5190)
    sp.add_argument("--no-open", action="store_true")
    sp = add("import", cmd_import, "import script JSON files")
    sp.add_argument("files", nargs="+")
    add("list", cmd_list, "every project")
    sp = add("status", cmd_status, "what is done, what blocks the render")
    sp.add_argument("project")
    sp = add("build", cmd_build, "run the steps (all by default) for a project or all")
    sp.add_argument("project")
    sp.add_argument("--steps", help=f"comma list of {','.join(STEPS)}")
    sp.add_argument("--draft", action="store_true", help="half size, grey placeholders allowed")
    sp.add_argument("--force", action="store_true", help="redo even what is up to date")
    sp = add("images", cmd_images, "make the reaction pictures")
    sp.add_argument("project")
    sp.add_argument("--segments", help="e.g. i01-s1,i03-s2")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--force", action="store_true")
    sp = add("render", cmd_render, "render the video, shorts and thumbnail")
    sp.add_argument("project")
    sp.add_argument("--draft", action="store_true")
    sp.add_argument("--only", choices=["long", "shorts", "thumb"])
    sp.add_argument("--lang", choices=["en", "id"], help="only this language (default: the video's languages)")
    sp = add("key", cmd_key, "store an API key")
    sp.add_argument("provider", choices=["gemini", "tmdb", "brave"])
    sp = add("mascot", cmd_mascot, "set (--file) or make the mascot sheet")
    sp.add_argument("--file")
    sp.add_argument("--note")
    add("doctor", cmd_doctor, "check what is installed")
    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:  # noqa: BLE001  (a known failure: say it, no traceback)
        from paintx import gemini, icons, tmdb
        from paintx.store import ImportError_
        known = (gemini.GeminiError, images.ImagesError, render.RenderError, icons.IconError, tmdb.TmdbError,
                 ImportError_, KeyError, FileNotFoundError)
        if not isinstance(e, known):
            raise
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
