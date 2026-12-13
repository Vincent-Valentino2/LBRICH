"""The Planner's idea backlog."""

from __future__ import annotations

from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Idea

router = APIRouter(prefix="/api/ideas")
FORMATS = ("explainer", "cinematic", "lofi")


class IdeaIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    format: str = "explainer"
    notes: str = ""
    channel_id: str | None = None
    target_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class IdeaPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    format: str | None = None
    notes: str | None = None
    channel_id: str | None = None
    target_date: str | None = Field(default=None, pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    started: bool | None = None


def _out(i: Idea) -> dict:
    return {"id": i.id, "title": i.title, "format": i.format, "notes": i.notes, "channel_id": i.channel_id,
            "target_date": i.target_date, "started": i.started, "created_at": (i.created_at if i.created_at.tzinfo else i.created_at.replace(tzinfo=timezone.utc)).isoformat()}


@router.get("")
def list_ideas(db: Session = Depends(get_db)):
    return [_out(i) for i in db.query(Idea).order_by(Idea.created_at.desc()).all()]


@router.post("")
def add_idea(body: IdeaIn, db: Session = Depends(get_db)):
    if body.format not in FORMATS:
        raise HTTPException(422, f"format must be one of {', '.join(FORMATS)}")
    i = Idea(**body.model_dump())
    db.add(i)
    db.commit()
    return _out(i)


@router.patch("/{idea_id}")
def update_idea(idea_id: str, body: IdeaPatch, db: Session = Depends(get_db)):
    i = db.get(Idea, idea_id)
    if not i:
        raise HTTPException(404, "No such idea")
    data = body.model_dump(exclude_unset=True)
    if data.get("format") and data["format"] not in FORMATS:
        raise HTTPException(422, "unknown format")
    if "target_date" in data and not data["target_date"]:
        data["target_date"] = None
    for k, v in data.items():
        setattr(i, k, v)
    db.commit()
    return _out(i)


@router.delete("/{idea_id}")
def delete_idea(idea_id: str, db: Session = Depends(get_db)):
    i = db.get(Idea, idea_id)
    if i:
        db.delete(i)
        db.commit()
    return {"ok": True}
