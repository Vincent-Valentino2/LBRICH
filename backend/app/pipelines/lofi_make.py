"""Simple lo-fi: mood + theme + colour + format + length in → music, picture, rendered video out.

Music: library songs never used in a mix come first; the rest is generated fresh in Flow Music from a
prompt built from mood + theme + colour (with a varied lead instrument per batch), so mixes don't repeat.
Picture: one Flow image in the chosen format. Then the usual `lofi.render` job takes over.
"""

from __future__ import annotations

import random
from typing import Any

from sqlalchemy import select

from app.assets import project_dir, save_asset
from app.config import settings
from app.db import session_scope
from app.jobs import JobContext, enqueue, handler
from app.library import MOOD_PROMPTS, add_track, fill_mix
from app.models import LibraryTrack
from app.providers import flow_music
from app.providers.flow import FlowError, flow

# Colour palettes: words for the picture and the music, and the thumbnail text colour.
PALETTES: dict[str, dict[str, str]] = {
    "amber": {"name": "Warm amber", "hex": "#ffc46b", "image": "warm amber and golden lamp light, soft orange glow", "music": "warm, golden, tape-saturated"},
    "rose": {"name": "Dusty rose", "hex": "#ffb3c1", "image": "dusty pink and peach pastel tones", "music": "soft, tender, dreamy"},
    "ocean": {"name": "Ocean blue", "hex": "#8fd3ff", "image": "deep blue and teal tones, cool moonlight", "music": "cool, airy, washed-out reverb"},
    "forest": {"name": "Forest green", "hex": "#b5e3a1", "image": "muted forest green and earthy brown tones", "music": "organic, earthy, acoustic"},
    "lavender": {"name": "Lavender dusk", "hex": "#d6c2ff", "image": "lavender and violet dusk sky tones", "music": "hazy, floating, gentle chorus"},
    "mono": {"name": "Black & white", "hex": "#ffffff", "image": "monochrome black and white, high contrast, film grain", "music": "minimal, sparse, intimate"},
    "neon": {"name": "Neon night", "hex": "#ff7ad9", "image": "neon magenta and cyan city lights at night", "music": "nocturnal, synth-tinged, late-night"},
}

FORMATS: dict[str, dict[str, str]] = {
    "person": {"name": "Person studying", "prompt": "lofi anime illustration of a person quietly studying at a desk, {theme}, cozy room, soft light, {palette}, wide shot, calm, no text, no watermark"},
    "minimal": {"name": "Minimal / IDM", "prompt": "minimal abstract graphic artwork inspired by {theme}, simple geometric shapes, soft gradients, subtle film grain, lots of negative space, {palette}, no people, no text, no watermark"},
    "scenery": {"name": "Scenery", "prompt": "lofi illustration of {theme}, peaceful scenery, no people, cozy atmosphere, {palette}, wide shot, no text, no watermark"},
}

# Varied lead instruments so batches don't all sound alike.
LEADS = ["mellow Rhodes", "felt piano", "warm jazz guitar", "muted trumpet", "soft flute", "kalimba", "vibraphone",
         "clean electric guitar", "analog synth lead", "nylon guitar", "music box", "soft saxophone"]


def music_prompt(mood_id: str, theme: str, palette_id: str, rnd: random.Random) -> str:
    base = MOOD_PROMPTS.get(mood_id) or f"Instrumental {mood_id} lo-fi, no vocals"
    pal = PALETTES.get(palette_id, PALETTES["amber"])
    lead = rnd.choice(LEADS)
    theme_part = f", inspired by {theme}" if theme else ""
    return f"{base}, {lead} lead, {pal['music']} feel{theme_part}, every song different in melody and groove"


def image_prompt(fmt: str, theme: str, mood_name: str, palette_id: str) -> str:
    f = FORMATS.get(fmt, FORMATS["person"])
    pal = PALETTES.get(palette_id, PALETTES["amber"])
    return f["prompt"].format(theme=theme or f"a {mood_name.lower()} mood", palette=pal["image"])


def _unused(mood_id: str) -> list[LibraryTrack]:
    with session_scope() as db:
        rows = list(db.scalars(select(LibraryTrack).where(LibraryTrack.mood_id == mood_id, LibraryTrack.uses == 0)))
        for r in rows:
            db.expunge(r)
    random.shuffle(rows)
    return rows


@handler("lofi.make", queue="browser")
def make_mix(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    mood, theme, palette = p["mood_id"], (p.get("theme") or "").strip(), p.get("palette_id", "amber")
    target = p["minutes"] * 60
    rnd = random.Random()
    warnings: list[str] = []

    # 1. Music: unused library songs first
    ctx.progress(2, "Picking songs that haven't been used yet")
    picked: list[LibraryTrack] = []
    total = 0.0
    for r in _unused(mood):
        if total >= target:
            break
        picked.append(r)
        total += r.duration_sec

    # 2. Fresh songs for the rest
    failures = 0
    fresh = 0
    while total < target:
        need = max(1, min(4, round((target - total) / flow_music.AVG_SONG_SEC + 0.5)))
        prompt = music_prompt(mood, theme, palette, rnd)
        done_pct = 5 + 55 * total / target

        def say(pct: float, msg: str, _base=done_pct) -> None:
            ctx.progress(min(60, _base + 55 * (need * flow_music.AVG_SONG_SEC / target) * pct / 100),
                         f"New music: {msg} · {int(total // 60)}/{p['minutes']} min")

        try:
            songs = flow_music.generate(prompt, need, settings.media_dir / "tmp" / f"{ctx.job_id}-{len(picked)}", on_progress=say)
        except flow_music.FlowMusicLimit as e:
            warnings.append(f"Flow Music limit reached ({e}) — filled the rest with your least-used library songs.")
            break
        except FlowError as e:
            failures += 1
            if failures >= 2:
                warnings.append(f"Flow Music kept failing ({e}) — filled the rest with your least-used library songs.")
                break
            continue
        for path, title in songs:
            row = add_track(mood_id=mood, src=path, title=title, source="flow_music", prompt=prompt,
                            meta={"theme": theme, "palette": palette})
            picked.append(row)
            total += row.duration_sec
            fresh += 1

    if total < target:  # top up with least-used songs (not already in this mix) rather than failing
        have = {r.id for r in picked}
        for r in fill_mix(mood, max(1, int((target - total) // 60) + 1)):
            if total >= target:
                break
            if r.id in have:
                continue
            have.add(r.id)
            picked.append(r)
            total += r.duration_sec
    if not picked:
        raise FlowError("No music available — sign in to Flow Music (Settings → Flow) or add songs to the library")

    # 3. Picture
    fmt = p.get("format", "person")
    prompt = image_prompt(fmt, theme, p.get("mood_name", mood), palette)
    image_asset_id = None
    ctx.progress(62, "Drawing the picture in Flow")
    try:
        out_dir = project_dir(ctx.project_id or "_shared", "images")
        paths = flow.generate(prompt, 1, "16:9", out_dir, on_progress=lambda pct, msg="": ctx.progress(62 + 30 * pct / 100, f"Picture: {msg}"))
        if paths:
            a = save_asset(project_id=ctx.project_id or "_shared", kind="image", source="flow", path=paths[0], prompt=prompt)
            image_asset_id = a.id
    except FlowError as e:
        warnings.append(f"Flow couldn't draw the picture ({e}) — used a simple placeholder; replace it in the editor.")

    # 4. Render
    bpm = int(p.get("bpm", 75))
    tracks = [{"id": f"t{i}", "title": r.title, "durationSec": max(10, min(900, round(r.duration_sec))), "bpm": bpm, "libraryTrackId": r.id}
              for i, r in enumerate(picked)]
    render = {
        "title": p["title"], "mood_id": mood, "tracks": tracks,
        "ambience_id": p.get("ambience_id", "vinyl"), "ambience_volume": p.get("ambience_volume", 30),
        "animation": p.get("animation", "dust"), "image_asset_id": image_asset_id, "scene_prompt": prompt,
        "description": p.get("description", ""), "tags": p.get("tags", []), "channel_id": p.get("channel_id"),
        "thumb_text": p.get("thumb_text") or theme or p.get("mood_name", ""), "thumb_color": PALETTES.get(palette, PALETTES["amber"])["hex"],
    }
    job = enqueue("lofi.render", render, project_id=ctx.project_id)
    msg = f"{len(picked)} songs ({int(total // 60)} min), picture ready — rendering"
    ctx.progress(100, msg)
    return {"render_job_id": job.id, "image_asset_id": image_asset_id, "songs": len(picked), "fresh_songs": fresh, "warnings": warnings}
