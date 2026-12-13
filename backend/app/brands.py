"""Brands group one identity's platform accounts (channels)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import session_scope
from app.models import Brand, Channel


def brand_for_new_channel(db: Session, ch: Channel) -> None:
    """Give a channel created without a brand a brand of its own, named after it."""
    if ch.brand_id and db.get(Brand, ch.brand_id):
        return
    b = Brand(name=ch.name, niche_id=ch.niche_id, color=ch.color)
    db.add(b)
    db.flush()
    ch.brand_id = b.id


def ensure_brands() -> int:
    """Startup backfill: every channel belongs to a brand. Returns how many brands were made."""
    made = 0
    with session_scope() as db:
        for ch in db.scalars(select(Channel).where(Channel.brand_id.is_(None))):
            brand_for_new_channel(db, ch)
            made += 1
    return made
