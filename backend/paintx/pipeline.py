"""The steps from a script JSON to finished files, and running them in order.

voice → icons → images → render (16:9 video, 9:16 shorts, grid thumbnail)

Every step skips work that is already done and up to date, so "build" can be run again after
any change and only redoes what changed.
"""

from __future__ import annotations

from typing import Callable, Optional

from paintx import icons, images, render, voice
from paintx.config import Channel
from paintx.schema import LANG_NAMES, Project, blocks, short_hash
from paintx.store import ProjectStore, script_text, status, voice_hash, voice_id

STEPS = ["voice", "icons", "images", "render"]
Progress = Callable[[float, str], None]


def make_voice(st: ProjectStore, ch: Channel, force: bool = False, progress: Progress = lambda f, m: None) -> bool:
    """For every language of the video: the narration (one read of the whole script) and each short's hook
    line. False if all were already current. A language whose lines are not all written yet is skipped."""
    p = st.load()
    langs = [lg for lg in p.langs() if not p.manifest.missing_lines(lg)]
    made = False
    for li, lg in enumerate(langs):
        made |= _voice_one(st, ch, lg, force, lambda f, m, li=li: progress((li + f) / len(langs), m))
    if made:
        for lg in langs:
            try:
                render.timeline(st, st.load(), ch, lg)  # writes out/timing-<lang>.json for the app
            except render.RenderError:
                pass
    progress(1.0, "voice: done" if made else "voice: already up to date")
    return made


def _voice_one(st: ProjectStore, ch: Channel, lg: str, force: bool, progress: Progress) -> bool:
    p = st.load()
    sp = ch.voice.speaker(lg)
    name = LANG_NAMES[lg]
    vh = voice_hash(p.manifest, sp, lg)
    made = False
    cur = p.voices.get(lg)
    if force or not (cur and cur.text_hash == vh and st.path(cur.file).is_file()):
        progress(0.1, f"voice ({name}): reading the whole script")
        d = st.dir / "audio" / lg
        wav, wf = d / "narration.wav", d / "narration.words.json"
        voice.speak(script_text(p.manifest, lg), wav, wf, sp, log=lambda m: progress(0.6, f"{name} {m}"))
        state = voice.make_state(st, wav, wf, vh, sp)

        def ch_(p: Project) -> None:
            p.voices[lg] = state
        st.update(ch_)
        made = True
    if ch.render.say_titles:
        made |= _voice_titles(st, ch, lg, force, progress)
    p = st.load()
    hooks = [b for b in blocks(p.manifest) if b.item and b.item.is_short_highlight and b.item.hook(lg)]
    for n, b in enumerate(hooks):
        text = b.item.hook(lg)
        h = short_hash(text, *voice_id(sp))
        cur = p.hooks.get(lg, {}).get(b.id)
        if not force and cur and cur.text_hash == h and st.path(cur.file).is_file():
            continue
        progress(0.7 + 0.3 * n / len(hooks), f"voice ({name}): hook line of {b.name}")
        wav = st.dir / "audio" / lg / f"hook-{b.id}.wav"
        wf = wav.with_suffix(".words.json")
        voice.speak(text, wav, wf, sp, log=lambda m: None)
        state = voice.make_state(st, wav, wf, h, sp)

        def chh(p: Project, bid=b.id, state=state) -> None:
            p.hooks.setdefault(lg, {})[bid] = state
        st.update(chh)
        made = True
    return made


def _voice_titles(st: ProjectStore, ch: Channel, lg: str, force: bool, progress: Progress) -> bool:
    """Each item's spoken name and year ("Infernal Affairs, 2002."), said over its title card."""
    p = st.load()
    sp = ch.voice.speaker(lg)
    items = [b for b in blocks(p.manifest) if b.item]
    made = False
    for n, b in enumerate(items):
        text = b.item.spoken_title(lg)
        h = short_hash(text, *voice_id(sp))
        cur = p.titles.get(lg, {}).get(b.id)
        if not force and cur and cur.text_hash == h and st.path(cur.file).is_file():
            continue
        progress(0.6 + 0.1 * n / len(items), f"voice ({LANG_NAMES[lg]}): title of {b.name}")
        wav = st.dir / "audio" / lg / f"title-{b.id}.wav"
        voice.speak(text, wav, wav.with_suffix(".words.json"), sp, log=lambda m: None)
        state = voice.make_state(st, wav, wav.with_suffix(".words.json"), h, sp)

        def cht(p: Project, bid=b.id, state=state) -> None:
            p.titles.setdefault(lg, {})[bid] = state
        st.update(cht)
        made = True
    return made


def build(st: ProjectStore, ch: Channel, steps: Optional[list[str]] = None, *, draft: bool = False,
          force: bool = False, progress: Progress = lambda f, m: None, engine: Optional[str] = None,
          keys: Optional[list[str]] = None,
          cancelled: Callable[[], bool] = lambda: False) -> dict:
    steps = [s for s in STEPS if s in (steps or STEPS)]
    report: dict = {}
    n = len(steps)

    def sub(i):
        return lambda f, m: progress((i + max(0.0, min(1.0, f))) / n, m)

    for i, step in enumerate(steps):
        if cancelled():
            report["cancelled"] = True
            break
        if step == "voice":
            report["voice"] = make_voice(st, ch, force=force, progress=sub(i))
        elif step == "icons":
            sub(i)(0.0, "icons: searching")
            report["icons"] = icons.fetch(st, force=force, log=lambda m: sub(i)(0.5, m))
        elif step == "images":
            todo = images.tasks(st, ch, keys=keys, force=force)
            eng = images.engine_of(ch, engine)
            how = {"local": "on this Mac", "flow": "in Google Flow"}.get(eng) or f"~${images.estimate(len(todo), ch):.2f}"
            sub(i)(0.0, f"pictures: {len(todo)} to make ({how})")
            report["images"] = images.run(st, ch, todo, progress=sub(i), cancelled=cancelled, engine=engine)
        elif step == "render":
            s = status(st, st.load(), ch)
            if s["blockers"] and not draft:
                raise render.RenderError("cannot render yet: " + "; ".join(s["blockers"]))
            report["render"] = [str(x) for x in render.render_all(st, ch, draft=draft, progress=sub(i),
                                                                   cancelled=cancelled)]
    progress(1.0, "finished")
    return report
