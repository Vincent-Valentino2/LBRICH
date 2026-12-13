from __future__ import annotations

from typing import Any

from app import cinematic
from app.jobs import JobContext, handler


@handler("cinematic.keyframes", queue="browser")
def draw_keyframes(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    r = cinematic.draw(p["id"], ctx.progress, keys=p.get("keys"), missing_only=p.get("missing_only", True), model=p.get("model"))
    ctx.progress(100, f"{r['drawn']} pictures drawn" + (f", {r['failed']} failed" if r["failed"] else ""))
    return r


@handler("cinematic.clips", queue="browser")
def make_clips(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    r = cinematic.make_clips(p["id"], ctx.progress, keys=p.get("keys"), missing_only=p.get("missing_only", True),
                             veo=p.get("veo", True), model=p.get("model"))
    parts = [f"{r['effects']} effects clips"] + ([f"{r['veo']} Veo clips"] if p.get("veo", True) else [])
    parts.append(f"{r['push_in']} push-ins")
    if r["veo_failed"]:
        parts.append(f"{r['veo_failed']} Veo shots fell back to a push-in")
    ctx.progress(100, ", ".join(parts))
    return r


@handler("cinematic.cut", queue="media")
def rough_cut(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    from app import cinematic_edit

    r = cinematic_edit.rough_cut(p["id"], ctx.progress, force_voice=p.get("force_voice", False))
    note = f", {len(r['missing_clips'])} shots shown as stills (no clip yet)" if r["missing_clips"] else ""
    ctx.progress(100, f"Rough cut ready: {r['duration'] / 60:.1f} min, {r['shots']} shots{note}")
    return r


@handler("cinematic.final", queue="media")
def final_edit(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    from app import cinematic_final

    r = cinematic_final.final_edit(p["id"], ctx.progress)
    ctx.progress(100, f"Final edit ready: {r['duration'] / 60:.1f} min, {r['shorts']} shorts, {r['subtitles']} subtitle lines. "
                      f"In Finished videos.")
    return r
