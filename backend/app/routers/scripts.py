"""Script writer: Claude asks questions, then writes the pack (see app/claude_writer.py)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import claude_writer as cw
from app.jobs import enqueue
from app.schemas import JobOut

router = APIRouter(prefix="/api/scripts")


class NewIn(BaseModel):
    format: str  # cinematic | explainer
    brief: dict[str, Any] = {}
    format_prompt: str = ""  # cinematic: the full pack prompt the app builds
    channel_id: str | None = None
    skip_questions: bool = False
    rewrite_of: str | None = None  # explainer project id: rewrite that video instead of writing a new one


class AnswersIn(BaseModel):
    answers: dict[str, Any] = {}
    skip: bool = False  # write without answering


class SettingsIn(BaseModel):
    model: str = ""


def _load(did: str) -> dict[str, Any]:
    try:
        return cw.load(did)
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, "No such draft") from e


def _out(d: dict[str, Any], job=None) -> dict[str, Any]:
    d = {k: v for k, v in d.items() if k != "format_prompt"}
    return {"draft": d, "job": JobOut.model_validate(job).model_dump(mode="json") if job else None}


@router.get("/claude")
def claude_status(fresh: bool = False):
    return {**cw.status(fresh), "models": cw.MODELS}


@router.put("/claude")
def claude_settings(body: SettingsIn):
    try:
        return cw.put_settings(body.model)
    except cw.WriterError as e:
        raise HTTPException(422, str(e)) from e


@router.get("")
def list_drafts(project_id: str | None = None):
    return cw.all_drafts(project_id)


@router.post("", status_code=202)
def new_draft(body: NewIn):
    try:
        d = cw.create(body.format, body.brief, body.format_prompt, body.channel_id, body.rewrite_of)
    except cw.WriterError as e:
        raise HTTPException(422, str(e)) from e
    if body.skip_questions:
        d.update(skipped=True, status="writing")
        cw.save(d)
        job = enqueue("script.write", {"draft_id": d["id"]}, project_id=f"script-{d['id']}")
    else:
        d.update(status="asking")
        cw.save(d)
        job = enqueue("script.questions", {"draft_id": d["id"]}, project_id=f"script-{d['id']}")
    return _out(d, job)


@router.get("/earlier/{project_id}")
def earlier(project_id: str):
    """The choices from the last time Claude wrote this project, so Rewrite can start from them."""
    return cw.earlier_choices(project_id)


@router.get("/{did}")
def get_draft(did: str):
    return _out(_load(did))


@router.post("/{did}/answers", status_code=202)
def answer(did: str, body: AnswersIn):
    d = _load(did)
    if d["status"] in ("asking", "writing"):
        raise HTTPException(409, "Claude is still working on this one")
    d.update(answers=body.answers, skipped=body.skip and not body.answers, status="writing", error=None)
    cw.save(d)
    job = enqueue("script.write", {"draft_id": did}, project_id=f"script-{did}")
    return _out(d, job)


@router.post("/{did}/ask", status_code=202)
def ask_again(did: str):
    """Ask the questions again (after a failure, or for new ones)."""
    d = _load(did)
    if d["status"] in ("asking", "writing"):
        raise HTTPException(409, "Claude is still working on this one")
    d.update(status="asking", error=None, session_id=None, questions=[], skipped=False)
    cw.save(d)
    job = enqueue("script.questions", {"draft_id": did}, project_id=f"script-{did}")
    return _out(d, job)
