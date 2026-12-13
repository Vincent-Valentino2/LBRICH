"""Spoken word timings."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Word:
    text: str
    start: float
    end: float


def save_words(words: list[Word], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(w) for w in words], ensure_ascii=False, indent=0), encoding="utf-8")


def load_words(path: Path) -> list[Word]:
    return [Word(d["text"], float(d["start"]), float(d["end"])) for d in json.loads(path.read_text(encoding="utf-8"))]
