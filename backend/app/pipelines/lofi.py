"""Lo-fi mix pipeline: tracks → ambience → loop → mix → final MP4 + thumbnail."""

from __future__ import annotations

import shutil
from typing import Any

from app.assets import asset_file, project_dir, save_asset
from app.config import settings
from app.audio.ambience import render_ambience
from app.audio.lofi_synth import render_track
from app.db import session_scope
from app.jobs import JobContext, handler
from app.content import create_from_render
from app.library import mark_used
from app.models import Asset, LibraryTrack
from app.providers import local_image
from app.schemas import AssetOut
from app.video import ffmpeg
from app.video.loop import render_loop
from app.video.thumbnail import render_thumbnail


def _out(a: Asset) -> dict[str, Any]:
    return AssetOut.model_validate(a).model_dump(mode="json")


@handler("lofi.render", queue="media")
def render_mix(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    pid = ctx.project_id or "_shared"
    work = project_dir(pid, "work", ctx.job_id)
    out_dir = project_dir(pid, "renders")
    tracks = p["tracks"]
    total = float(sum(t["durationSec"] for t in tracks))

    # 1. Background image: the chosen project image (Flow) or a placeholder scene
    ctx.progress(2, "Preparing background image")
    image_path = None
    if p.get("image_asset_id"):
        with session_scope() as db:
            a = db.get(Asset, p["image_asset_id"])
            if a and a.kind == "image":
                image_path = asset_file(a)
    if image_path is None or not image_path.exists():
        image_path = local_image.generate(p.get("scene_prompt") or p["mood_id"], work / "background.jpg", palette_key=p["mood_id"])

    # 2. Music — real library songs where linked, synth otherwise
    wavs = []
    used: list[str] = []
    tracklist: list[dict[str, Any]] = []
    for i, t in enumerate(tracks):
        lib = None
        if t.get("libraryTrackId"):
            with session_scope() as db:
                lib = db.get(LibraryTrack, t["libraryTrackId"])
                if lib:
                    db.expunge(lib)
        out = work / f"track-{i:03d}.wav"
        if lib:
            ctx.progress(4 + 40 * i / len(tracks), f"Preparing track {i + 1}/{len(tracks)}: {lib.title}")
            src = settings.media_dir / lib.path
            fade_st = max(0.0, lib.duration_sec - 3)
            ffmpeg.run(["-i", str(src), "-af", f"afade=t=in:d=1,afade=t=out:st={fade_st:.2f}:d=3",
                        "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(out)])
            used.append(lib.id)
        else:
            ctx.progress(4 + 40 * i / len(tracks), f"Composing track {i + 1}/{len(tracks)}: {t['title']}")
            render_track(out, mood_id=p["mood_id"], bpm=t["bpm"], seconds=t["durationSec"], seed=f"{t['id']}:{t['title']}")
        wavs.append(out)
    if used:
        mark_used(used)
    # real track lengths may differ from the plan → exact timestamps
    start = 0.0
    for t, w in zip(tracks, wavs):
        d = ffmpeg.probe_duration(w)
        tracklist.append({"title": t["title"], "start_sec": round(start, 2), "library_track_id": t.get("libraryTrackId")})
        start += d
    total = start

    # 3. Ambience bed
    ctx.progress(45, "Recording ambience")
    amb = render_ambience(work / "ambience.wav", p.get("ambience_id", "none"))

    # 4. Seamless visual loop
    ctx.progress(48, "Animating scene loop")
    loop = render_loop(image_path, out_dir / f"loop-{ctx.job_id}.mp4", animation=p.get("animation", "none"),
                       on_progress=lambda f: ctx.progress(48 + 17 * f))

    # 5. Audio mix
    ctx.progress(65, "Mixing & mastering audio")
    mix = ffmpeg.mix_audio(wavs, out_dir / f"mix-{ctx.job_id}.m4a", ambience=amb,
                           ambience_volume=p.get("ambience_volume", 35) / 100, total_sec=total,
                           on_progress=lambda f: ctx.progress(65 + 25 * f, "Mixing & mastering audio"))

    # 6. Final video (loop repeated under the full mix, no re-encode)
    ctx.progress(90, "Assembling final video")
    video = ffmpeg.mux_looped_video(loop, mix, out_dir / f"lofi-{ctx.job_id}.mp4", total_sec=total,
                                    on_progress=lambda f: ctx.progress(90 + 7 * f, "Assembling final video"))
    duration = ffmpeg.probe_duration(video)

    # 7. Thumbnail
    ctx.progress(97, "Making thumbnail")
    if p.get("thumb_text"):  # simple style: big short title in the mix's colour
        thumb = render_thumbnail(image_path, p["thumb_text"], out_dir / f"thumb-{ctx.job_id}.jpg", color=p.get("thumb_color"), big=True)
    else:
        thumb = render_thumbnail(image_path, p.get("title", ""), out_dir / f"thumb-{ctx.job_id}.jpg")

    shutil.rmtree(work, ignore_errors=True)

    meta = {"job_id": ctx.job_id, "mood_id": p["mood_id"], "tracks": len(tracks)}
    a_video = save_asset(project_id=pid, kind="video", source="ffmpeg", path=video, duration_sec=duration, meta=meta)
    a_audio = save_asset(project_id=pid, kind="audio", source="synth", path=mix, duration_sec=duration, meta=meta)
    a_loop = save_asset(project_id=pid, kind="loop", source="ffmpeg", path=loop, meta=meta)
    a_thumb = save_asset(project_id=pid, kind="thumbnail", source="ffmpeg", path=thumb, meta=meta)
    result = {"video": _out(a_video), "audio": _out(a_audio), "loop": _out(a_loop), "thumbnail": _out(a_thumb), "duration_sec": duration}
    result["content_id"] = create_from_render(project_id=pid, job_id=ctx.job_id, params=p, result=result, tracklist=tracklist)
    return result


@handler("lofi.preview", queue="media")
def preview_track(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    pid = ctx.project_id or "_shared"
    ctx.progress(20, "Composing preview")
    wav = render_track(project_dir(pid, "work") / f"preview-{ctx.job_id}.wav", mood_id=p["mood_id"], bpm=p["bpm"],
                       seconds=p["seconds"], seed=p.get("title", "preview"), fade_out=2.0)
    out = project_dir(pid, "previews") / f"preview-{ctx.job_id}.m4a"
    ffmpeg.run(["-i", str(wav), "-af", "loudnorm=I=-14:TP=-1.5", "-c:a", "aac", "-b:a", "160k", str(out)])
    wav.unlink(missing_ok=True)
    a = save_asset(project_id=pid, kind="audio", source="synth", path=out, duration_sec=float(p["seconds"]),
                   meta={"preview": True, "mood_id": p["mood_id"], "bpm": p["bpm"]})
    return {"audio": _out(a)}
