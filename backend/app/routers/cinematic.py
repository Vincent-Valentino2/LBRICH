"""Cinematic Storytelling projects (story.json → character sheets + keyframes for now)."""

from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from app import cinematic as cin
from app.jobs import enqueue
from app.schemas import JobOut

router = APIRouter(prefix="/api/cinematic")


class ImportIn(BaseModel):
    text: str


class NewIn(BaseModel):
    title: str
    subtitle: str = ""
    genre: str = "horror"
    pov: str = ""
    logline: str = ""
    spoilers: str = "full"
    voice: str | None = None
    film: dict | None = None
    channel_id: str | None = None
    look: dict | None = None  # overrides of the genre's look: style, grade, grain, letterbox
    rate: str | None = None  # narrator speed, e.g. "-10%"
    target_minutes: float | None = None


class ChannelIn(BaseModel):
    channel_id: str | None = None


class VoiceIn(BaseModel):
    id: str
    rate: str = "+0%"
    pitch: str = "+0Hz"
    text: str = ""


class DrawIn(BaseModel):
    keys: list[str] | None = None  # None = every picture
    missing_only: bool = True  # False redraws what's already there
    model: str | None = None  # Flow model; None = whatever Flow has selected


def _get(slug: str) -> dict:
    try:
        return cin.summary(slug)
    except (FileNotFoundError, cin.StoryError) as e:
        raise HTTPException(404, "No such story") from e


class ClipsIn(BaseModel):
    keys: list[str] | None = None  # None = every shot
    missing_only: bool = True
    veo: bool = True  # False: push-ins only, no Flow
    model: str | None = None  # Flow video model; None = Veo 3.1 - Lite


class CutIn(BaseModel):
    force_voice: bool = False  # read the narration again even if the script and voice didn't change


@router.get("")
def list_stories():
    from app import project_bin as pbin
    from app.db import session_scope

    with session_scope() as db:
        binned = pbin.binned_keys(db)
    return [s for s in cin.list_summaries() if pbin.key("cinematic", s["id"]) not in binned]


@router.post("")
def new_story(body: NewIn):
    try:
        return cin.new_story(body.model_dump())
    except cin.StoryError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/options")
def options():
    """Lists the editor offers: genres, effects, sounds, grades, camera moves."""
    from app.audio.cine_sfx import BEDS, HITS
    from app.cinematic_final import GRADES
    from app.video.fx import EFFECTS

    return {"genres": {k: {"style": v["style"], "grade": v["grade"], "voice": v["voice"], "music": v["music"],
                          "grain": v["grain"], "rate": v["rate"]} for k, v in cin.GENRES.items()},
            "effects": list(EFFECTS), "beds": sorted(BEDS), "hits": sorted(HITS), "grades": list(GRADES),
            "moves": ["push-in slow", "push-out slow", "drift left", "drift right", "drift up", "drift down", "none"]}


@router.get("/sfx/{name}")
def sfx_preview(name: str):
    """A few seconds of one sound (your file in media/cinematic/_sfx/ if there is one, else the synthesized one)."""
    import re

    import numpy as np
    from fastapi.responses import FileResponse
    from scipy.io import wavfile

    from app.audio import cine_sfx

    if not re.fullmatch(r"[a-z0-9-]+", name) or name not in cine_sfx.BEDS | cine_sfx.HITS:
        raise HTTPException(404, "No such sound")
    out = cin.ROOT / "_preview" / f"sfx-{name}.wav"
    custom = cine_sfx._custom(name)
    if not out.exists() or (custom and custom.stat().st_mtime > out.stat().st_mtime):
        x = cine_sfx.sound(name, 6.0)
        out.parent.mkdir(parents=True, exist_ok=True)
        wavfile.write(out, cine_sfx.SR, (np.clip(x * 0.8, -1, 1) * 32767).astype(np.int16))
    return FileResponse(out, media_type="audio/wav")


@router.post("/voice-preview")
async def voice_preview(body: VoiceIn):
    """One sentence in the chosen voice, so the narrator can be picked by ear."""
    import hashlib

    import edge_tts

    text = (body.text.strip() or "He had always found the reason. This time, there wasn't one.")[:300]
    key = hashlib.sha1(f"{body.id}|{body.rate}|{body.pitch}|{text}".encode()).hexdigest()[:16]
    out = cin.ROOT / "_preview" / f"voice-{key}.mp3"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            await edge_tts.Communicate(text, body.id, rate=body.rate, pitch=body.pitch).save(str(out))
        except Exception as e:  # noqa: BLE001
            out.unlink(missing_ok=True)
            raise HTTPException(502, f"The Microsoft voice didn't answer (internet?): {e}") from e
    return {"url": cin._url(out)}


@router.post("/import")
def import_story(body: ImportIn):
    try:
        return cin.import_story(body.text)
    except cin.StoryError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/{slug}")
def get_story(slug: str):
    return _get(slug)


@router.put("/{slug}/channel")
def put_channel(slug: str, body: ChannelIn):
    _get(slug)
    cin.set_channel(slug, body.channel_id)
    return {"channel_id": body.channel_id}


@router.get("/{slug}/story")
def get_story_file(slug: str):
    """The story.json itself, for the editor."""
    try:
        return cin.load_story(slug)
    except (FileNotFoundError, cin.StoryError) as e:
        raise HTTPException(404, "No such story") from e


@router.put("/{slug}/story")
def put_story_file(slug: str, story: dict):
    try:
        return cin.save_story(slug, story)
    except FileNotFoundError as e:
        raise HTTPException(404, "No such story") from e
    except cin.StoryError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/{slug}/draw", response_model=JobOut, status_code=202)
def draw(slug: str, body: DrawIn):
    _get(slug)
    return enqueue("cinematic.keyframes", {"id": slug, "keys": body.keys, "missing_only": body.missing_only, "model": body.model}, project_id=f"cinematic-{slug}")


@router.post("/{slug}/clips", response_model=JobOut, status_code=202)
def clips(slug: str, body: ClipsIn):
    _get(slug)
    return enqueue("cinematic.clips", {"id": slug, "keys": body.keys, "missing_only": body.missing_only,
                                       "veo": body.veo, "model": body.model}, project_id=f"cinematic-{slug}")


@router.post("/{slug}/clips/{shot}/upload")
async def upload_clip(slug: str, shot: str, file: UploadFile = File(...)):
    """A clip made elsewhere (e.g. a free web app) for this shot. Kept by later clip runs."""
    from starlette.concurrency import run_in_threadpool

    _get(slug)
    data = await file.read()
    if len(data) > 300 * 1024 * 1024:
        raise HTTPException(413, "That file is over 300 MB")
    try:
        return await run_in_threadpool(cin.save_upload, slug, shot, data, file.filename or "")
    except cin.StoryError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/{slug}/cut", response_model=JobOut, status_code=202)
def cut(slug: str, body: CutIn):
    _get(slug)
    return enqueue("cinematic.cut", {"id": slug, "force_voice": body.force_voice}, project_id=f"cinematic-{slug}")


@router.post("/{slug}/final", response_model=JobOut, status_code=202)
def final(slug: str):
    _get(slug)
    return enqueue("cinematic.final", {"id": slug}, project_id=f"cinematic-{slug}")
