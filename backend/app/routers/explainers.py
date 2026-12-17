"""Explainer videos (PaintExplainer engine inside LBRich)."""

from __future__ import annotations

import shutil

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import explainer as ex
from app.db import get_db
from app.jobs import enqueue
from app.models import Channel, ExplainerProject
from app.schemas import JobOut

router = APIRouter(prefix="/api/explainers")


def _ch(db: Session, pid: str):
    ep = db.get(ExplainerProject, pid)
    row = db.get(Channel, ep.channel_id) if ep and ep.channel_id else None
    return ep, ex.engine_channel(row)


def _url(st, rel: str | None) -> str | None:
    if not rel:
        return None
    f = st.path(rel)
    try:
        return "/media/" + f.resolve().relative_to(ex.settings.media_dir.resolve()).as_posix()
    except ValueError:
        return None


@router.get("/script-format")
def script_format():
    """The script JSON format (paste into an AI chat to have it write scripts)."""
    from pathlib import Path

    import paintx

    return {"markdown": (Path(paintx.__file__).parent / "SCRIPT_FORMAT.md").read_text(encoding="utf-8")}


# ---------------- style lab ----------------
class LabIn(BaseModel):
    styles: list[dict[str, str]] = Field(min_length=1, max_length=16)  # [{id, name, prompt}]
    samples: list[str] = Field(min_length=1, max_length=6)
    model: str | None = None  # Flow model family; None = whatever Flow has selected


@router.get("/stylelab/defaults")
def lab_defaults():
    from app import stylelab

    return {"styles": stylelab.CANDIDATES, "samples": stylelab.SAMPLES, "models": stylelab.FLOW_MODELS}


@router.get("/stylelab/runs")
def lab_runs():
    from app import stylelab

    return stylelab.all_runs()


@router.post("/stylelab/runs", status_code=202)
def lab_start(body: LabIn):
    from app import stylelab

    run = stylelab.create(body.styles, body.samples, model=body.model)
    job = enqueue("explainer.stylelab", {"run_id": run["id"]})
    return {"run": run, "job": JobOut.model_validate(job).model_dump(mode="json")}


@router.post("/stylelab/runs/{run_id}/redraw", response_model=JobOut, status_code=202)
def lab_redraw(run_id: str, styles: list[str], missing_only: bool = False, model: str | None = None):
    from app import stylelab

    if model is not None:  # draw the rest of this run with another Flow model
        run = stylelab.load(run_id)
        run["model"] = model or None
        stylelab._save(run)
    return enqueue("explainer.stylelab", {"run_id": run_id, "styles": styles, "missing_only": missing_only})


class SaveStyleIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    prompt: str = Field(min_length=10)
    channel_id: str | None = None  # also make it this channel's explainer style


@router.post("/styles")
def save_style(body: SaveStyleIn, db: Session = Depends(get_db)):
    """Keep a style: saved as an image style (category Explainer); optionally set on a channel."""
    import re
    import uuid

    from app.models import ImageStyle

    sid = "explainer-" + (re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-") or "style")
    if db.get(ImageStyle, sid):
        sid = f"{sid}-{uuid.uuid4().hex[:4]}"
    db.add(ImageStyle(id=sid, name=body.name, category="Explainer", prompt_template=body.prompt, aspect_ratio="1:1", builtin=False))
    if body.channel_id:
        ch = db.get(Channel, body.channel_id)
        if ch:
            exp = dict((ch.visual or {}).get("explainer") or {})
            exp.setdefault("images", {})
            exp["images"] = {**exp["images"], "style": body.prompt}
            exp["_style_id"] = sid
            ch.visual = {**(ch.visual or {}), "explainer": exp}
    db.commit()
    return {"id": sid}


class ChannelStyleIn(BaseModel):
    style_id: str


@router.put("/channels/{channel_id}/style")
def set_channel_style(channel_id: str, body: ChannelStyleIn, db: Session = Depends(get_db)):
    from app.models import ImageStyle

    ch, style = db.get(Channel, channel_id), db.get(ImageStyle, body.style_id)
    if not ch or not style:
        raise HTTPException(404, "Unknown channel or style")
    exp = dict((ch.visual or {}).get("explainer") or {})
    exp["images"] = {**(exp.get("images") or {}), "style": style.prompt_template}
    exp["_style_id"] = style.id
    ch.visual = {**(ch.visual or {}), "explainer": exp}
    db.commit()
    return {"style_id": style.id}


@router.get("/picture-styles")
def picture_styles(db: Session = Depends(get_db)):
    """Every picture style to choose from (the lab's list + styles you saved), with the lab's sample pictures."""
    from app import stylelab
    from app.models import ImageStyle

    samples = stylelab.samples_by_prompt()
    out: list[dict] = []
    seen: set[str] = set()
    saved = db.query(ImageStyle).filter(ImageStyle.category == "Explainer").all()
    for st in saved:  # yours first
        seen.add(st.prompt_template.strip())
        out.append({"id": st.id, "name": st.name, "prompt": st.prompt_template, "saved": True,
                    "samples": ["/media/" + f for f in samples.get(st.prompt_template.strip(), [])]})
    for c in stylelab.CANDIDATES:
        if c["prompt"].strip() in seen:
            continue
        seen.add(c["prompt"].strip())
        out.append({"id": c["id"], "name": c["name"], "prompt": c["prompt"], "saved": False,
                    "samples": ["/media/" + f for f in samples.get(c["prompt"].strip(), [])]})
    return out


class PictureStyleIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    prompt: str = Field(min_length=10)


@router.put("/channels/{channel_id}/picture-style")
def set_picture_style(channel_id: str, body: PictureStyleIn, db: Session = Depends(get_db)):
    """Use this picture style on the channel; it's kept as an image style first if it isn't one yet."""
    from app.models import ImageStyle

    if not db.get(Channel, channel_id):
        raise HTTPException(404, "Channel not found")
    row = db.query(ImageStyle).filter(ImageStyle.category == "Explainer", ImageStyle.prompt_template == body.prompt).first()
    if row:
        return set_channel_style(channel_id, ChannelStyleIn(style_id=row.id), db)
    return save_style(SaveStyleIn(name=body.name, prompt=body.prompt, channel_id=channel_id), db)


class VoiceSetIn(BaseModel):
    lang: str = Field(pattern="^(en|id)$")
    voice: str | None = None  # None with reset=True: back to the look's voice
    rate: str = Field(default="+0%", pattern=r"^[+-]\d{1,2}%$")
    pitch: str = Field(default="+0Hz", pattern=r"^[+-]\d{1,2}Hz$")
    reset: bool = False


@router.put("/channels/{channel_id}/voice")
def set_voice(channel_id: str, body: VoiceSetIn, db: Session = Depends(get_db)):
    """The channel's narrator for one language (voice, speed, pitch); reset = use the look's voice again."""
    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    exp = dict((ch.visual or {}).get("explainer") or {})
    voices = dict(exp.get("_voice") or {})
    if body.reset:
        voices.pop(body.lang, None)
    else:
        if not body.voice:
            raise HTTPException(422, "Pick a voice")
        voices[body.lang] = {"voice": body.voice, "rate": body.rate, "pitch": body.pitch}
    if voices:
        exp["_voice"] = voices
    else:
        exp.pop("_voice", None)
    ch.visual = {**(ch.visual or {}), "explainer": exp}
    db.commit()
    return {lg: v.model_dump() for lg, v in ex.engine_channel(ch).voice.voices.items()}


class ModelIn(BaseModel):
    model: str = ""  # "" = whatever Flow has selected


@router.put("/channels/{channel_id}/flow-model")
def set_flow_model(channel_id: str, body: ModelIn, db: Session = Depends(get_db)):
    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    exp = dict((ch.visual or {}).get("explainer") or {})
    exp["images"] = {**(exp.get("images") or {}), "flow_model": body.model}
    ch.visual = {**(ch.visual or {}), "explainer": exp}
    db.commit()
    return {"model": body.model}


@router.get("/looks")
def looks():
    return {"paint": "Paint Explainer — white page, crude doodles, round colour icons, the grid between items, a subtitle line under each title, soft music",
            "classic": "Classic — coloured cartoons, yellow keywords, word-by-word captions"}


class LookIn(BaseModel):
    look: str


@router.put("/channels/{channel_id}/look")
def set_look(channel_id: str, body: LookIn, db: Session = Depends(get_db)):
    ch = db.get(Channel, channel_id)
    if not ch or body.look not in ex.LOOKS:
        raise HTTPException(404, "Unknown channel or look")
    # only the choice is stored: the look itself is applied when the engine runs, so look updates reach this channel
    over: dict = {"_look": body.look}
    prev = (ch.visual or {}).get("explainer") or {}
    if prev.get("music"):
        over["music"] = prev["music"]
    if (prev.get("images") or {}).get("flow_model"):
        over["images"] = {**(over.get("images") or {}), "flow_model": prev["images"]["flow_model"]}
    if prev.get("_voice"):  # the channel's own narrator survives a change of look
        over["_voice"] = prev["_voice"]
    if prev.get("_style_id"):  # a style picked in the style lab wins over the look's default
        over["images"] = {**(over.get("images") or {}), "style": (prev.get("images") or {}).get("style")}
        over["_style_id"] = prev["_style_id"]
    ch.visual = {**(ch.visual or {}), "explainer": over}
    db.commit()
    return {"look": body.look}


@router.get("/{pid}/checks")
def project_checks(pid: str, db: Session = Depends(get_db)):
    try:
        st = ex.store(pid)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    ep, ch = _ch(db, pid)
    return ex.checks(st, ch)


@router.get("")
def list_projects(db: Session = Depends(get_db)):
    from app import project_bin as pbin

    out = []
    binned = pbin.binned_keys(db)
    for st in ex.pstore.all_projects():
        if pbin.key("explainer", st.id) in binned:  # in the Bin: hidden until restored
            continue
        ep, ch = _ch(db, st.id)
        try:
            s = ex.project_summary(st, ch)
        except Exception as e:  # noqa: BLE001 - a broken project shouldn't hide the others
            s = {"id": st.id, "title": st.id, "error": str(e)}
        s["channel_id"] = ep.channel_id if ep else None
        out.append(s)
    return sorted(out, key=lambda x: x.get("updated") or "", reverse=True)


class ImportIn(BaseModel):
    text: str = Field(min_length=2)
    channel_id: str | None = None
    source: str = ""


@router.post("/import")
def import_projects(body: ImportIn, db: Session = Depends(get_db)):
    try:
        res = ex.import_scripts(body.text, body.source)
    except Exception as e:  # noqa: BLE001 - show the engine's explanation of what's wrong
        raise HTTPException(400, str(e)) from e
    for r in res:
        pid = r.get("id")
        if not pid:
            continue
        ep = db.get(ExplainerProject, pid) or ExplainerProject(id=pid)
        if body.channel_id:
            ep.channel_id = body.channel_id
        db.add(ep)
    db.commit()
    return res


@router.get("/{pid}")
def get_project(pid: str, db: Session = Depends(get_db)):
    try:
        st = ex.store(pid)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    ep, ch = _ch(db, pid)
    p = st.load()
    data = ex.project_summary(st, ch)
    data["channel_id"] = ep.channel_id if ep else None
    data["content_ids"] = ep.content_ids if ep else {}
    row = db.get(Channel, ep.channel_id) if ep and ep.channel_id else None
    data["look"] = ex.look_of(row)
    data["flow_model"] = ch.images.flow_model
    data["outputs"] = {k: {**o.model_dump(), "url": _url(st, o.file)} for k, o in p.outputs.items()}
    data["style"] = ch.images.style
    data["voices"] = {lg: v.model_dump() for lg, v in ch.voice.voices.items()}
    data["voice_custom"] = bool(((row.visual or {}).get("explainer") or {}).get("_voice")) if row else False
    data["intro"] = ex.intro_state(st)
    data["shorts"] = ex.shorts_state(st)
    data["layout"] = ex.layout_state(st)
    blocks_out = []
    for b in ex.blocks(p.manifest):
        icon = p.icons.get(b.id)
        beats = []
        for i, beat in enumerate(b.segments):
            key = b.key(i)
            slot = p.images.get(key)
            cur = slot.current() if slot else None
            beats.append({
                "key": key, "say": beat.narration, "say_id": beat.narration_id, "picture": beat.image_prompt,
                "text": beat.onscreen, "camera": beat.camera, "more": len(beat.more),
                "image_url": _url(st, (cur.cut or cur.file) if cur else None), "versions": len(slot.versions) if slot else 0,
                "error": slot.error if slot else None,
            })
        blocks_out.append({"id": b.id, "kind": b.kind, "name": b.name, "number": b.number,
                           "wants_icon": bool(b.item) and p.wants_icon(b.id),
                           "icon_url": _url(st, icon.file) if icon and icon.file else None,
                           "icon_error": icon.error if icon else None, "beats": beats})
    data["blocks"] = blocks_out
    return data


class ProjectPatch(BaseModel):
    channel_id: str | None = None


@router.patch("/{pid}")
def patch_project(pid: str, body: ProjectPatch, db: Session = Depends(get_db)):
    ep = db.get(ExplainerProject, pid) or ExplainerProject(id=pid)
    ep.channel_id = body.channel_id or None
    db.add(ep)
    db.commit()
    return {"ok": True}


class ShortsIn(BaseModel):
    every: bool


@router.put("/{pid}/shorts")
def put_shorts(pid: str, body: ShortsIn):
    """A short for every item, or only the items the script picked (kept aside, so it can go back)."""
    try:
        return ex.set_shorts_every(ex.store(pid), body.every)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e


class LayoutIn(BaseModel):
    item_layout: str | None = None  # zoom | grouped
    group_style: str | None = None  # grid | list
    item_icons: str | None = None  # all | none | some
    icon_items: list[str] | None = None  # with "some": the items that get an icon


@router.put("/{pid}/layout")
def put_layout(pid: str, body: LayoutIn):
    """How items come on screen (one by one, or grouped in pages) and which items get icons."""
    from pydantic import ValidationError

    try:
        return ex.set_layout(ex.store(pid), **body.model_dump())
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except ValidationError as e:
        raise HTTPException(422, "; ".join(x["msg"] for x in e.errors())) from e


class IntroIn(BaseModel):
    on: bool


@router.put("/{pid}/intro")
def put_intro(pid: str, body: IntroIn):
    """No intro: the video starts straight at #1 (the intro is kept aside and can be put back)."""
    try:
        return ex.set_intro(ex.store(pid), body.on)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.delete("/{pid}", status_code=204)
def delete_project(pid: str, db: Session = Depends(get_db)):
    """Deletes the project folder (script, voice, pictures, renders). Content records stay."""
    try:
        st = ex.store(pid)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    shutil.rmtree(st.dir, ignore_errors=True)
    ep = db.get(ExplainerProject, pid)
    if ep:
        db.delete(ep)
        db.commit()


class BuildIn(BaseModel):
    steps: list[str] | None = None  # voice | icons | images | render
    draft: bool = False
    force: bool = False
    keys: list[str] | None = None  # only these pictures


@router.post("/{pid}/build", response_model=JobOut, status_code=202)
def build(pid: str, body: BuildIn):
    try:
        ex.store(pid)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    return enqueue("explainer.build", {"pid": pid, **body.model_dump()}, project_id=f"explainer-{pid}")


@router.post("/{pid}/images/{key}/upload")
def upload_picture(pid: str, key: str, file: UploadFile = File(...)):
    from paintx import images

    st = ex.store(pid)
    v = images.upload(st, key, file.file.read(20_000_000))
    return {"n": v.n}


# ---------------------------------------------------------------- thumbnails (the engine's designs, one per style)
class ThumbPick(BaseModel):
    style: str
    words: dict[str, str] = Field(default_factory=dict)  # lang -> words, for templates that write some


def _thumbs_out(st, p) -> dict:
    from paintx import thumbs

    d = st.dir / "out" / "thumbs"
    opts = []
    for style, label in thumbs.STYLES.items():
        files = {lg: _url(st, f"out/thumbs/{style}-{lg}.png") for lg in p.langs() if (d / f"{style}-{lg}.png").exists()}
        opts.append({"style": style, "label": label, "urls": files, "writes": style in thumbs.WORDS,
                     "words": {lg: p.thumb_words.get(f"{style}:{lg}") for lg in p.langs()}})
    chosen = {lg: _url(st, o.file) for lg in p.langs() if (o := p.outputs.get(f"thumb-{lg}"))}
    return {"style": p.thumb_style, "chosen": chosen, "options": opts}


@router.get("/{pid}/thumbnails")
def thumbnails(pid: str, db: Session = Depends(get_db)):
    st = ex.store(pid)
    _, ch = _ch(db, pid)
    p = st.load()
    out = _thumbs_out(st, p)
    out["default_style"] = ch.thumb.style
    return out


@router.post("/{pid}/thumbnails")
def make_thumbnails(pid: str, db: Session = Depends(get_db)):
    """Draw every thumbnail style in every language, to pick one."""
    from paintx import render

    st = ex.store(pid)
    _, ch = _ch(db, pid)
    try:
        render.thumbnail_options(st, ch)
    except render.RenderError as e:
        raise HTTPException(409, str(e)) from e
    return thumbnails(pid, db)


@router.put("/{pid}/thumbnail")
def pick_thumbnail(pid: str, body: ThumbPick, db: Session = Depends(get_db)):
    """Use this style (and words) for the video's thumbnails; the Content items made from it follow."""
    from paintx import render, thumbs

    if body.style not in thumbs.STYLES:
        raise HTTPException(404, "Unknown thumbnail style")
    st = ex.store(pid)
    _, ch = _ch(db, pid)

    def change(p):
        p.thumb_style = body.style
        for lg, w in body.words.items():
            key = f"{body.style}:{lg}"
            if w and w.strip():
                p.thumb_words[key] = w.strip()
            else:
                p.thumb_words.pop(key, None)
    st.update(change)
    try:
        render.thumbnail_options(st, ch, only=[body.style])
    except render.RenderError as e:
        raise HTTPException(409, str(e)) from e
    from app.pipelines.explainer_build import register_outputs

    if any(k.startswith(("long-", "short-")) and not o.draft for k, o in st.load().outputs.items()):
        register_outputs(pid)
    return thumbnails(pid, db)
