"""Cinematic Storytelling projects: one story.json (see docs/cinematic-storytelling.md) told as a short film.

Pictures: Flow draws one character sheet per cast member first (REF-...), then one keyframe per shot. A shot
whose keyframe names REF-X gets X's sheet attached in Flow as an ingredient, so faces stay the same.

Clips: a "video" shot is animated from its keyframe by Veo in Flow (start frame + motion prompt); a "still" shot,
and any video shot Veo can't make, becomes a slow push-in / drift on the keyframe. Later steps add narration
and the edit.

Files: media/cinematic/<slug>/story.json, state.json (each picture and clip, or why it failed), refs/,
keyframes/, clips/.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable

from app.config import settings

ROOT = settings.media_dir / "cinematic"
REF_RE = re.compile(r"REF-[A-Z0-9]+")
DRAWN = ("video", "still")  # shot kinds that need a keyframe; black / title / card don't


class StoryError(ValueError):
    pass


# ---------------- story files ----------------
def _slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48].strip("-")
    return s or time.strftime("story-%Y%m%d-%H%M%S")


def _dir(slug: str) -> Path:
    if not re.fullmatch(r"[a-z0-9-]+", slug):
        raise StoryError("bad project id")
    return ROOT / slug


def _write(f: Path, data: Any) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    tmp.replace(f)


def hard_errors(story: Any) -> list[str]:
    """Problems that stop the story from being saved at all (empty when fine)."""
    if not isinstance(story, dict):
        return ["The file must be one JSON object"]
    errs: list[str] = []
    if not str(story.get("title") or "").strip():
        errs.append("title is missing")
    scenes = story.get("scenes", [])
    if not isinstance(scenes, list):
        return errs + ["scenes must be a list"]
    seen: set[str] = set()
    for s in scenes:
        if not isinstance(s, dict) or not s.get("id"):
            errs.append("every scene needs an id")
            continue
        for sh in s.get("shots") or []:
            sid = sh.get("id") if isinstance(sh, dict) else None
            if not sid:
                errs.append(f"a shot in {s.get('id')} has no id")
                continue
            if sid in seen:
                errs.append(f"shot id {sid} is used twice")
            seen.add(sid)
    return errs


def problems(story: dict[str, Any]) -> list[dict[str, str]]:
    """Things to fix before every picture can be drawn: [{where, what}]. Saving still works."""
    out: list[dict[str, str]] = []
    refs = {c.get("ref") for c in story.get("cast") or [] if isinstance(c, dict)}
    for c in story.get("cast") or []:
        if not (c.get("design") or "").strip():
            out.append({"where": c.get("ref") or c.get("id") or "cast", "what": "has no look description, so no sheet can be drawn"})
    if not story.get("scenes"):
        out.append({"where": "scenes", "what": "no scenes yet"})
    for s in story.get("scenes") or []:
        if not s.get("shots"):
            out.append({"where": s["id"], "what": "has no shots"})
        for sh in s.get("shots") or []:
            if sh.get("kind") in DRAWN and not (sh.get("keyframe") or "").strip():
                out.append({"where": sh["id"], "what": "needs a picture description"})
            for r in REF_RE.findall(sh.get("keyframe") or ""):
                if r not in refs:
                    out.append({"where": sh["id"], "what": f"names {r}, who isn't in the cast"})
    if not any((l.get("say") or "").strip() for s in story.get("scenes") or [] for l in s.get("lines") or []):
        out.append({"where": "narration", "what": "no narration written yet"})
    out.extend(pov_problems(story))
    return out


# ---------------------------------------------------------------- first-person narration
# A Cinematic story is told from inside one character's head: the narrator says "I" from the first
# line to the last. These checks catch the usual slip, the narrator turning into "Takabe walks in".
FIRST_PERSON = re.compile(r"\b(I|me|my|mine|myself)\b")  # "I'm", "I've" match on the I
QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”")


def narrator(story: dict[str, Any]) -> dict[str, Any] | None:
    """The point-of-view character (the one who says "I"), if the story names one."""
    cast = [c for c in story.get("cast") or [] if isinstance(c, dict)]
    return next((c for c in cast if c.get("id") and c.get("id") == story.get("pov")), None) \
        or next((c for c in cast if "point of view" in str(c.get("role") or "").lower()), None)


def pov_problems(story: dict[str, Any]) -> list[dict[str, str]]:
    """Narration lines that leave first person: the narrator called by name, or a script that never says I."""
    out: list[dict[str, str]] = []
    who = narrator(story)
    names = {w for w in str((who or {}).get("name") or "").split() if len(w) > 2 and w[0].isupper()}
    name_re = re.compile(r"\b(" + "|".join(map(re.escape, sorted(names))) + r")\b") if names else None
    lines = [(s.get("id") or "scene", str(l.get("say") or "").strip())
             for s in story.get("scenes") or [] for l in s.get("lines") or []]
    lines = [(sid, t) for sid, t in lines if t]
    if not lines:
        return out
    for sid, t in lines:
        told = QUOTED.sub("", t)  # someone else saying the narrator's name out loud is fine
        if name_re and name_re.search(told):
            out.append({"where": sid, "what": f"narration calls the narrator \"{name_re.search(told).group(1)}\": "
                                              f"say \"I\" instead (\"{t[:70]}\")"})
    first = sum(1 for _, t in lines if FIRST_PERSON.search(QUOTED.sub("", t)))
    if len(lines) >= 4 and first / len(lines) < 0.3:
        out.append({"where": "narration", "what": f"only {first} of {len(lines)} lines say I/me/my: a POV story is "
                                                  "told in first person from start to finish"})
    return out


def import_story(text: str) -> dict[str, Any]:
    try:
        story = json.loads(text)
    except json.JSONDecodeError as e:
        raise StoryError(f"Not valid JSON: {e}") from e
    errs = hard_errors(story)
    if errs:
        raise StoryError("; ".join(errs[:8]))
    story.setdefault("scenes", [])
    slug = _slug(story["title"])
    created = not (_dir(slug) / "story.json").exists()
    _write(_dir(slug) / "story.json", story)  # re-importing the same title updates it; pictures already drawn stay
    return {"id": slug, "title": story["title"], "created": created}


GENRES: dict[str, dict[str, Any]] = {  # starting look + sound for a new story
    "horror": {"style": "35mm film still, deep shadows, cold practical light, desaturated, heavy grain, static composition, dread in empty space",
               "grade": "cold-green", "grain": 0.35, "voice": "en-US-AndrewNeural", "rate": "-10%",
               "music": "Almost none. A low drone under the second half. No melody until the end card."},
    "mystery": {"style": "35mm film still, overcast daylight and lamp light, muted colour, careful composition, shallow focus on details",
                "grade": "cold-green", "grain": 0.25, "voice": "en-GB-RyanNeural", "rate": "-5%",
                "music": "A low drone under the reveals. Sparse piano on the end card."},
    "psychological": {"style": "35mm film still, fluorescent and sodium light, faded colour, off-centre framing, a lot of negative space",
                      "grade": "cold-green", "grain": 0.3, "voice": "en-US-AndrewNeural", "rate": "-10%",
                      "music": "Room tone carries it. A drone only when the character loses grip."},
    "movie": {"style": "cinematic film still, natural light, rich but restrained colour, classic composition",
              "grade": "warm", "grain": 0.2, "voice": "en-US-GuyNeural", "rate": "-5%",
              "music": "Light drone under the turning points. Piano on the end card."},
    "reddit": {"style": "photographic film still, ordinary modern homes and streets at night, phone-screen glow, realistic, muted colour",
               "grade": "cold-green", "grain": 0.2, "voice": "en-US-ChristopherNeural", "rate": "+0%",
               "music": "Room tone and a low drone. No melody."},
}


def new_story(f: dict[str, Any]) -> dict[str, Any]:
    """A blank story from the New story form; scenes are added in the editor."""
    title = str(f.get("title") or "").strip()
    if not title:
        raise StoryError("Give the story a title")
    g = GENRES.get(f.get("genre") or "", GENRES["horror"])
    slug = base = _slug(title)
    n = 2
    while (_dir(slug) / "story.json").exists():
        slug, n = f"{base}-{n}"[:56], n + 1
    pov = str(f.get("pov") or "").strip()
    pov_id = _slug(pov).split("-")[0] if pov else ""
    film = f.get("film") or None
    story: dict[str, Any] = {
        "format": "cinematic", "version": 1, "title": title, "subtitle": (f.get("subtitle") or "").strip(),
        "genre": f.get("genre") or "horror",
        "film": film if film and film.get("title") else None,
        "spoilers": f.get("spoilers") or "full",
        "pov": pov_id or None,
        "channel_id": f.get("channel_id") or None,
        "voice": {"engine": "edge", "id": f.get("voice") or g["voice"], "rate": g["rate"], "pitch": "+0Hz"},
        "look": {"aspect": "16:9", "letterbox": "2.39", "grade": g["grade"], "grain": g["grain"],
                 "style": g["style"]},
        "bible": {"logline": (f.get("logline") or "").strip(),
                  "pov_rule": (f"Told by {pov} in the first person (\"I\") from start to finish. "
                               f"We only see what {pov} sees or is told.") if pov else
                              "Told in the first person (\"I\") from start to finish."},
        "cast": [], "locations": [], "music": {"rule": g["music"], "end_card": "sparse piano, 3 notes, repeat"},
        "scenes": [], "shorts": [], "thumbnail": {"keyframe": "", "text": ""},
    }
    if isinstance(f.get("look"), dict):  # the New story form's "Make it yours" choices
        for k in ("style", "grade", "grain", "letterbox"):
            if k in f["look"] and (f["look"][k] is not None or k == "letterbox"):  # letterbox None = no cinema bars
                story["look"][k] = f["look"][k]
    if f.get("rate"):
        story["voice"]["rate"] = f["rate"]
    if f.get("target_minutes"):
        story["target_minutes"] = f["target_minutes"]
    if pov:
        story["cast"].append({"id": pov_id, "ref": f"REF-{pov_id.upper()}", "name": pov, "role": "point of view", "design": ""})
    _write(_dir(slug) / "story.json", story)
    return {"id": slug, "title": title, "created": True}


def save_story(slug: str, story: Any) -> dict[str, Any]:
    load_story(slug)  # must exist
    errs = hard_errors(story)
    if errs:
        raise StoryError("; ".join(errs[:8]))
    _write(_dir(slug) / "story.json", story)
    return {"id": slug, "problems": problems(story)}


def load_story(slug: str) -> dict[str, Any]:
    f = _dir(slug) / "story.json"
    if not f.exists():
        raise FileNotFoundError(slug)
    return json.loads(f.read_text())


def load_state(slug: str) -> dict[str, Any]:
    f = _dir(slug) / "state.json"
    return json.loads(f.read_text()) if f.exists() else {"pictures": {}}


def _save_state(slug: str, st: dict[str, Any]) -> None:
    _write(_dir(slug) / "state.json", st)


def all_ids() -> list[str]:
    if not ROOT.exists():
        return []
    return sorted((d.name for d in ROOT.iterdir() if (d / "story.json").exists()),
                  key=lambda n: -(ROOT / n / "story.json").stat().st_mtime)


# ---------------- prompts ----------------
def _names(story: dict[str, Any]) -> dict[str, str]:
    """REF-TAKABE -> Takabe."""
    return {c["ref"]: c.get("name") or c["id"].replace("-", " ").title() for c in story.get("cast") or [] if c.get("ref")}


def sheet_prompt(story: dict[str, Any], member: dict[str, Any]) -> str:
    style = (story.get("look") or {}).get("style", "")
    return (f"Character reference sheet of one person, shown twice side by side: full body front view on the left, "
            f"head-and-shoulders three-quarter view on the right. Plain mid-grey studio background, even soft light, "
            f"neutral expression, nothing else in the picture, no text.\n\nThe person: {member['design']}\n\n"
            f"Look: {style}. Original character, not a real person or actor.")


def shot_prompt(story: dict[str, Any], shot: dict[str, Any]) -> str:
    """The keyframe prompt with REF-X turned into names; the sheets ride along as Flow ingredients."""
    names = _names(story)
    refs = list(dict.fromkeys(REF_RE.findall(shot["keyframe"])))
    scene = REF_RE.sub(lambda m: names.get(m.group(0), m.group(0)), shot["keyframe"])
    style = (story.get("look") or {}).get("style", "")
    who = ""
    if refs:
        who = "\n\n" + " ".join(f"{names.get(r, r)} looks exactly like the person in the attached reference sheet of {names.get(r, r)}." for r in refs)
    frame = f"{shot['frame']}. " if shot.get("frame") else ""
    return f"Cinematic film still. {style}\n\nShot: {frame}{scene}{who}"


def thumb_prompt(story: dict[str, Any]) -> str | None:
    t = story.get("thumbnail") or {}
    return shot_prompt(story, {"keyframe": t["keyframe"], "frame": "close-up, YouTube thumbnail composition with empty space on one side"}) if t.get("keyframe") else None


def picture_list(story: dict[str, Any]) -> list[dict[str, Any]]:
    """Every picture this story needs, in order: sheets, then shots, then the thumbnail."""
    out: list[dict[str, Any]] = []
    for c in story.get("cast") or []:
        if not c.get("ref") or not (c.get("design") or "").strip():
            continue
        out.append({"key": c["ref"], "group": "sheet", "label": _names(story)[c["ref"]], "prompt": sheet_prompt(story, c), "refs": []})
    for s in story["scenes"]:
        for sh in s.get("shots") or []:
            if sh.get("kind") not in DRAWN or not (sh.get("keyframe") or "").strip():
                continue
            out.append({"key": sh["id"], "group": "shot", "scene": s["id"], "label": sh["id"], "kind": sh["kind"],
                        "prompt": shot_prompt(story, sh), "refs": list(dict.fromkeys(REF_RE.findall(sh["keyframe"])))})
    tp = thumb_prompt(story)
    if tp:
        out.append({"key": "thumbnail", "group": "thumbnail", "label": "Thumbnail", "prompt": tp,
                    "refs": list(dict.fromkeys(REF_RE.findall(story["thumbnail"]["keyframe"])))})
    return out


def _file_for(slug: str, key: str) -> Path:
    sub = "refs" if key.startswith("REF-") else "keyframes"
    return _dir(slug) / sub / f"{key}.png"


def _url(f: Path) -> str:
    return "/media/" + f.relative_to(settings.media_dir).as_posix() + f"?v={int(f.stat().st_mtime)}"


def _clip_file(slug: str, shot_id: str) -> Path:
    return _dir(slug) / "clips" / f"{shot_id}.mp4"


def motion_prompt(story: dict[str, Any], shot: dict[str, Any]) -> str:
    """What Veo is asked to do with the start frame."""
    names = _names(story)
    motion = REF_RE.sub(lambda m: names.get(m.group(0), m.group(0)), shot.get("motion") or "subtle natural movement")
    frame = shot.get("frame") or ""
    return (f"{motion}. Camera: {frame}, locked off unless the shot says otherwise. Keep the start frame's "
            f"composition, faces, lighting and colour exactly; slow, restrained movement; one continuous shot, "
            f"no cuts, no text, no speech, no gore.")


def clip_list(story: dict[str, Any]) -> list[dict[str, Any]]:
    """Every shot that becomes a clip from its keyframe."""
    out = []
    for s in story["scenes"]:
        for sh in s.get("shots") or []:
            if sh.get("kind") not in DRAWN or not (sh.get("keyframe") or "").strip():
                continue
            out.append({"key": sh["id"], "kind": sh["kind"], "seconds": float(sh.get("dur") or 6),
                        "move": sh.get("move") or "push-in slow", "fx": list(sh.get("fx") or []),
                        "prompt": motion_prompt(story, sh) if sh["kind"] == "video" else None})
    return out


# ---------------- summary for the app ----------------
def summary(slug: str) -> dict[str, Any]:
    story = load_story(slug)
    pics = load_state(slug)["pictures"]
    items = []
    for p in picture_list(story):
        f = _file_for(slug, p["key"])
        rec = pics.get(p["key"]) or {}
        items.append({**p, "url": _url(f) if f.exists() else None, "error": rec.get("error"),
                      "stale": bool(f.exists() and rec.get("prompt") and rec["prompt"] != p["prompt"])})
    sheets = [i for i in items if i["group"] == "sheet"]
    recs = load_state(slug).get("clips", {})
    clips = {}
    for c in clip_list(story):
        f = _clip_file(slug, c["key"])
        r = recs.get(c["key"]) or {}
        clips[c["key"]] = {"url": _url(f) if f.exists() else None, "source": r.get("source") if f.exists() else None,
                           "error": r.get("error"), "veo_prompt": c["prompt"], "fx": c["fx"], "plan": plan_of(c)}
    return {
        "id": slug, "title": story["title"], "subtitle": story.get("subtitle"), "film": story.get("film"),
        "genre": story.get("genre"), "problems": problems(story), "channel_id": story.get("channel_id"),
        "shot_total": sum(len(s.get("shots") or []) for s in story["scenes"]),
        "aspect": (story.get("look") or {}).get("aspect", "16:9"),
        "scenes": [{"id": s["id"], "act": s.get("act"), "name": s.get("name"),
                    "lines": [l.get("say", "") for l in s.get("lines") or [] if (l.get("say") or "").strip()],
                    "shots": [{"id": sh["id"], "kind": sh.get("kind"), "frame": sh.get("frame"), "cue": sh.get("cue"),
                               "motion": sh.get("motion"), "move": sh.get("move"), "text": sh.get("text"), "dur": sh.get("dur")}
                              for sh in s.get("shots") or []]}
                   for s in story["scenes"]],
        "pictures": items,
        "clips": clips,
        "cut": _cut_info(slug),
        "final": _final_info(slug),
        "clip_counts": {"total": len(clips), "done": sum(1 for c in clips.values() if c["url"]),
                        "veo": sum(1 for c in clips.values() if c["source"] == "veo"),
                        "fx": sum(1 for c in clips.values() if c["source"] == "effects"),
                        "upload": sum(1 for c in clips.values() if c["source"] == "upload"),
                        "fallback": sum(1 for c in clips.values() if c["source"] == "push-in (Veo failed)")},
        "counts": {"total": len(items), "done": sum(1 for i in items if i["url"]),
                   "failed": sum(1 for i in items if i["error"] and not i["url"]),
                   "sheets_done": all(i["url"] for i in sheets)},
    }


def _final_info(slug: str) -> dict[str, Any] | None:
    from app.cinematic_final import final_info

    return final_info(slug)


def _cut_info(slug: str) -> dict[str, Any] | None:
    """The rough cut and timeline, when made."""
    tf = _dir(slug) / "timeline.json"
    if not tf.exists():
        return None
    tl = json.loads(tf.read_text())
    rough = _dir(slug) / "cut" / "rough.mp4"
    nar = _dir(slug) / "audio" / "narration.wav"
    return {"duration": tl["duration"], "voice": (tl.get("voice") or {}).get("voice"),
            "rough_url": _url(rough) if rough.exists() else None, "narration_url": _url(nar) if nar.exists() else None,
            "timing": {s["id"]: [s["start"], s["length"]] for s in tl["shots"]},
            "scenes": {s["id"]: [s["start"], s["end"]] for s in tl["scenes"]}}


def list_summaries() -> list[dict[str, Any]]:
    out = []
    for slug in all_ids():
        try:
            s = summary(slug)
        except Exception:  # noqa: BLE001 - one broken file shouldn't hide the rest
            continue
        cover = next((p["url"] for p in s["pictures"] if p["group"] == "thumbnail" and p["url"]), None) or \
            next((p["url"] for p in s["pictures"] if p["group"] == "shot" and p["url"]), None)
        out.append({"id": s["id"], "title": s["title"], "subtitle": s["subtitle"], "counts": s["counts"], "cover": cover,
                    "genre": s["genre"], "scenes": len(s["scenes"]), "shot_total": s["shot_total"], "problems": len(s["problems"]),
                    "clip_counts": s["clip_counts"], "has_cut": bool(s["cut"]), "has_final": bool(s["final"])})
    return out


# ---------------- drawing ----------------
def draw(slug: str, progress: Callable[[float, str], None], *, keys: list[str] | None = None,
         missing_only: bool = True, model: str | None = None) -> dict[str, Any]:
    """Draw sheets first (their shots need them), then keyframes. keys limits it to those pictures."""
    from app.explainer import flow_images
    from app.providers.flow import flow

    story = load_story(slug)
    pics = picture_list(story)
    state_pictures = load_state(slug).get("pictures", {})
    want = [p for p in pics if (keys is None or p["key"] in keys)
            and not (missing_only and _file_for(slug, p["key"]).exists())]
    # A previous Flow result may already exist in the Flow project. Exclude successful local
    # files when explicitly retrying failed slots, so they aren't generated a second time.
    if missing_only and keys is not None:
        failed_keys = {key for key in keys if state_pictures.get(key, {}).get("error")}
        if failed_keys:
            want = [p for p in want if p["key"] in failed_keys or not _file_for(slug, p["key"]).exists()]
    sheets = [p for p in want if p["group"] == "sheet"]
    rest = [p for p in want if p["group"] != "sheet"]
    aspect = (story.get("look") or {}).get("aspect", "16:9")
    total = max(1, len(want))
    done = {"n": 0, "ok": 0}

    def on_done(key: str, data: bytes | None, msg: str) -> None:
        st = load_state(slug)
        prompt = next(p["prompt"] for p in pics if p["key"] == key)
        if data:
            f = _file_for(slug, key)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
            st["pictures"][key] = {"prompt": prompt, "error": None, "at": time.time()}
            done["ok"] += 1
        else:
            st["pictures"][key] = {**st["pictures"].get(key, {}), "error": msg, "at": time.time()}
        _save_state(slug, st)
        done["n"] += 1
        progress(100 * done["n"] / total, f"{done['n']}/{len(want)} pictures")

    if not want:
        return {"drawn": 0, "failed": 0}
    try:
        return _draw_all(slug, aspect, sheets, rest, on_done, progress, done, total, model)
    except Exception as e:
        if flow_images.lost_chrome(e):
            raise RuntimeError(flow_images.RELAUNCH_HELP) from e
        raise


def _draw_all(slug, aspect, sheets, rest, on_done, progress, done, total, model) -> dict[str, Any]:
    from app.explainer import flow_images
    from app.providers.flow import flow

    flow.close()  # the batch drawer attaches to the same Flow Chrome
    if sheets:
        progress(0, f"Drawing {len(sheets)} character sheets")
        flow_images.draw(aspect, [(p["key"], p["prompt"]) for p in sheets], on_done, timeout=300, model=model,
                         progress=lambda m: progress(100 * done["n"] / total, m))
    if rest:
        missing = sorted({r for p in rest for r in p["refs"] if not _file_for(slug, r).exists()})
        if missing:
            raise RuntimeError(f"Character sheets missing for {', '.join(missing)}: draw those first (or redraw the failed ones)")
        refs = {p["key"]: [_file_for(slug, r) for r in p["refs"]] for p in rest if p["refs"]}
        progress(100 * done["n"] / total, f"Drawing {len(rest)} keyframes")
        flow_images.draw(aspect, [(p["key"], p["prompt"]) for p in rest], on_done, timeout=300, model=model, refs=refs,
                         progress=lambda m: progress(100 * done["n"] / total, m))
    return {"drawn": done["ok"], "failed": done["n"] - done["ok"]}


# ---------------- clips ----------------
# How each shot becomes a clip:
#   upload    a clip you made elsewhere (e.g. a free web app) and uploaded: always kept
#   effects   shots with "fx": the free effects engine (app/video/fx.py)
#   veo       other "video" shots, when Veo is on
#   push-in   "still" shots, and video shots when Veo is off or fails
SOURCES = ("upload", "effects", "veo", "push-in", "push-in (Veo failed)")


def plan_of(c: dict[str, Any], veo: bool = True) -> str:
    if c["fx"]:
        return "effects"
    if c["kind"] == "video" and veo:
        return "veo"
    return "push-in"


def make_clips(slug: str, progress: Callable[[float, str], None], *, keys: list[str] | None = None,
               missing_only: bool = True, veo: bool = True, model: str | None = None) -> dict[str, Any]:
    from app.video.fx import make_fx_clip
    from app.video.kenburns import make_clip

    story = load_story(slug)
    recs = load_state(slug).get("clips", {})

    def have(c: dict[str, Any]) -> bool:
        """Already made the way this run would make it. Uploads always count; a push-in doesn't stand in for Veo."""
        if not _clip_file(slug, c["key"]).exists():
            return False
        src = (recs.get(c["key"]) or {}).get("source")
        return src in ("upload", plan_of(c, veo))

    # missing_only=False remakes the shots named, uploads included (the story page's "Remake clip")
    want = [c for c in clip_list(story) if (keys is None or c["key"] in keys) and not (missing_only and have(c))]
    no_frame = [c["key"] for c in want if not _file_for(slug, c["key"]).exists()]
    if no_frame:
        raise RuntimeError(f"No keyframe yet for {', '.join(no_frame[:8])}: draw the pictures first")
    total = max(1, len(want))
    done = {"n": 0, "veo": 0, "fx": 0, "push": 0, "fell_back": 0}

    def record(key: str, **rec: Any) -> None:
        st = load_state(slug)
        st.setdefault("clips", {})[key] = {**rec, "at": time.time()}
        _save_state(slug, st)

    def step(msg: str) -> None:
        done["n"] += 1
        progress(100 * done["n"] / total, f"{done['n']}/{len(want)} clips · {msg}")

    # effects first: free, quick, no Flow
    for c in [c for c in want if plan_of(c, veo) == "effects"]:
        make_fx_clip(_file_for(slug, c["key"]), _clip_file(slug, c["key"]), seconds=c["seconds"], fx=c["fx"],
                     seed=sum(map(ord, c["key"])))
        record(c["key"], source="effects", error=None)
        done["fx"] += 1
        step(f"effects {c['key']}")

    vids = [c for c in want if plan_of(c, veo) == "veo"]
    failed_veo: dict[str, str] = {}
    if vids:
        from app.explainer import flow_images  # noqa: F401  (points the Flow driver at the app's Chrome)
        from app.providers import flow_video
        from app.providers.flow import flow

        def on_video(key: str, data: bytes | None, msg: str) -> None:
            if data:
                f = _clip_file(slug, key)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(data)
                record(key, source="veo", error=None)
                done["veo"] += 1
                step(f"Veo {key}")
            else:
                failed_veo[key] = msg

        flow.close()
        progress(100 * done["n"] / total, f"Animating {len(vids)} shots with Veo")
        try:
            flow_video.animate((story.get("look") or {}).get("aspect", "16:9"),
                               [(c["key"], _file_for(slug, c["key"]), c["prompt"], c["seconds"]) for c in vids],
                               on_video, progress=lambda m: progress(100 * done["n"] / total, m), model=model)
        except Exception as e:  # noqa: BLE001 - no credits, sign-out, page changes: the rest still get push-ins
            if flow_images.lost_chrome(e):
                e = RuntimeError(flow_images.RELAUNCH_HELP)
            for c in vids:
                if (recs.get(c["key"]) or {}).get("source") != "veo" or not _clip_file(slug, c["key"]).exists():
                    failed_veo.setdefault(c["key"], f"Veo: {e}")

    for c in want:
        plan = plan_of(c, veo)
        if plan == "effects" or (plan == "veo" and c["key"] not in failed_veo):
            continue
        fell_back = plan == "veo"
        make_clip(_file_for(slug, c["key"]), _clip_file(slug, c["key"]), seconds=c["seconds"],
                  move="push-in slow" if fell_back else c["move"])
        record(c["key"], source="push-in (Veo failed)" if fell_back else "push-in", error=failed_veo.get(c["key"]))
        done["push"] += 1
        done["fell_back"] += fell_back
        step(f"push-in {c['key']}")
    return {"veo": done["veo"], "effects": done["fx"], "push_in": done["push"], "veo_failed": done["fell_back"]}


UPLOAD_TYPES = (".mp4", ".mov", ".webm", ".m4v", ".mkv")


def save_upload(slug: str, shot_id: str, data: bytes, filename: str) -> dict[str, Any]:
    """A clip made elsewhere (a free web app, an editor): normalised to 720p / 24 fps H.264, no sound."""
    from app.video.ffmpeg import probe_duration, run

    story = load_story(slug)
    if shot_id not in {c["key"] for c in clip_list(story)}:
        raise StoryError(f"{shot_id} isn't a shot with a picture")
    ext = Path(filename or "").suffix.lower()
    if ext not in UPLOAD_TYPES:
        raise StoryError(f"Upload a video file ({', '.join(UPLOAD_TYPES)})")
    src = _dir(slug) / "uploads" / f"{shot_id}{ext}"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(data)
    out = _clip_file(slug, shot_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.mp4")
    try:
        run(["-i", str(src), "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=24,format=yuv420p",
             "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-movflags", "+faststart", "-an", str(tmp)])
    except Exception as e:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        raise StoryError(f"Couldn't read that video: {e}") from e
    tmp.replace(out)
    st = load_state(slug)
    st.setdefault("clips", {})[shot_id] = {"source": "upload", "error": None, "file": src.name, "at": time.time()}
    _save_state(slug, st)
    return {"shot": shot_id, "seconds": round(probe_duration(out), 2)}


def set_channel(slug: str, channel_id: str | None) -> None:
    """The channel this story is for; its finished videos follow."""
    from app.db import session_scope
    from app.models import Content

    story = load_story(slug)
    story["channel_id"] = channel_id
    _write(_dir(slug) / "story.json", story)
    with session_scope() as db:
        for c in db.query(Content).filter(Content.project_id == f"cinematic-{slug}").all():
            c.channel_id = channel_id
