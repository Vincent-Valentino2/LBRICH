"""From the script and the spoken word times to a timeline: when each block and segment starts.

The script's words are matched to the spoken words in order (difflib), so small differences
("6" vs "enam", punctuation, accents) do not shift anything. Script words the voice did not
report get times shared out between their matched neighbours. Each segment's picture appears
`lead_s` before its first word, but never before the previous segment's last word ends.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Optional

from paintx.schema import Manifest, Segment, blocks
from paintx.words import Word

PUNCT_END = re.compile(r"[.,!?;:…]$")


def norm(tok: str) -> str:
    t = unicodedata.normalize("NFKD", tok.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t)


@dataclass
class TWord:
    text: str  # as written in the script (keeps casing and punctuation, for captions)
    start: float
    end: float
    matched: bool = True


@dataclass
class TSeg:
    key: str
    block: str
    index: int
    start: float  # picture on screen
    end: float
    speech_start: float
    speech_end: float
    words: list[TWord] = field(default_factory=list)
    match: float = 1.0  # share of its words found in the audio


@dataclass
class TBlock:
    id: str
    kind: str
    name: str
    start: float
    end: float
    speech_start: float
    speech_end: float
    segments: list[TSeg] = field(default_factory=list)
    card: Optional[tuple[float, float]] = None  # the item's title card (start, end), before its first beat


@dataclass
class Piece:
    """A stretch of the voice file (src_start..src_end, None = to the end) played from `at` in the video."""
    src_start: float
    src_end: Optional[float]
    at: float


@dataclass
class Timeline:
    duration: float
    blocks: list[TBlock]
    warnings: list[str] = field(default_factory=list)
    audio: list[Piece] = field(default_factory=lambda: [Piece(0.0, None, 0.0)])

    def segments(self) -> list[TSeg]:
        return [s for b in self.blocks for s in b.segments]

    def block(self, bid: str) -> TBlock:
        return next(b for b in self.blocks if b.id == bid)

    def to_json(self) -> dict:
        return asdict(self)


def _script_tokens(segs: list[tuple[str, Segment]], lang: str = "en") -> list[tuple[int, str]]:
    """(segment number, display word) for every word, punctuation-only tokens glued to the previous word."""
    out: list[tuple[int, str]] = []
    for si, (_, s) in enumerate(segs):
        for tok in (s.text(lang) or "").split():
            if not norm(tok) and out and out[-1][0] == si:
                out[-1] = (si, out[-1][1] + tok)
            elif norm(tok):
                out.append((si, tok))
    return out


def time_words(display: list[str], spoken: list[Word], audio_end: float) -> list[TWord]:
    a = [norm(t) for t in display]
    b = [norm(w.text) for w in spoken]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    times: list[Optional[tuple[float, float]]] = [None] * len(a)
    for i, j, n in sm.get_matching_blocks():
        for k in range(n):
            w = spoken[j + k]
            times[i + k] = (w.start, w.end)
    # fill unmatched runs between neighbours, by word length
    out: list[TWord] = []
    i = 0
    while i < len(a):
        if times[i] is not None:
            out.append(TWord(display[i], *times[i]))
            i += 1
            continue
        j = i
        while j < len(a) and times[j] is None:
            j += 1
        lo = times[i - 1][1] if i > 0 and times[i - 1] else (out[-1].end if out else 0.0)
        hi = times[j][0] if j < len(a) else max(lo + 0.3 * (j - i), audio_end)
        weights = [max(len(a[k]), 1) for k in range(i, j)]
        total = sum(weights)
        t = lo
        for k, wgt in zip(range(i, j), weights):
            d = (hi - lo) * wgt / total
            out.append(TWord(display[k], round(t, 3), round(t + d, 3), matched=False))
            t += d
        i = j
    return out


def build(m: Manifest, spoken: list[Word], audio_dur: float, vc, end_hold: float = 1.0,
          lang: str = "en") -> Timeline:
    bl = blocks(m)
    segs = [(b.key(i), s) for b in bl for i, s in enumerate(b.segments)]
    toks = _script_tokens(segs, lang)
    tw = time_words([t for _, t in toks], spoken, audio_dur)
    per: list[list[TWord]] = [[] for _ in segs]
    for (si, _), w in zip(toks, tw):
        per[si].append(w)
    warnings: list[str] = []
    tsegs: list[TSeg] = []
    prev_end = 0.0
    for n, ((key, _), words) in enumerate(zip(segs, per)):
        if not words:  # cannot happen (validator), but keep going
            words = [TWord("", prev_end, prev_end + 0.5, False)]
        ss, se = words[0].start, words[-1].end
        start = 0.0 if n == 0 else max(ss - vc.lead_s, prev_end, tsegs[-1].start + 0.2)
        match = sum(w.matched for w in words) / len(words)
        if match < 0.6:
            warnings.append(f"{key}: only {match:.0%} of its words were found in the voice")
        bid = key.rpartition("-s")[0]
        index = sum(1 for x in tsegs if x.block == bid)  # position of the beat in its block
        tsegs.append(TSeg(key, bid, index, round(start, 3), 0.0,
                          ss, se, words, round(match, 2)))
        prev_end = se
    last_speech = tsegs[-1].speech_end
    duration = round(max(audio_dur, last_speech + vc.tail_s) + end_hold, 3)
    for a, b in zip(tsegs, tsegs[1:]):
        a.end = b.start
    tsegs[-1].end = duration
    tblocks: list[TBlock] = []
    for b in bl:
        mine = [s for s in tsegs if s.block == b.id]
        tblocks.append(TBlock(b.id, b.kind, b.item.label(lang) if b.item else b.name, mine[0].start, mine[-1].end,
                              mine[0].speech_start, mine[-1].speech_end, mine))
    return Timeline(duration, tblocks, warnings)


def add_cards(tl: Timeline, card_s: float, lengths: Optional[dict[str, float]] = None) -> Timeline:
    """Open every item with a title card: the video pauses for `card_s` seconds at the item's start (the voice is
    cut in the silence before the item's first word and the rest is played later). `lengths` gives some items a
    longer card (the time their spoken name takes)."""
    lengths = lengths or {}
    if card_s <= 0 and not lengths:
        return tl
    shift = 0.0
    cursor = 0.0
    audio: list[Piece] = []
    prev: Optional[TBlock] = None
    for b in tl.blocks:
        if b.kind == "item":
            first = b.segments[0]
            # `prev` has already been shifted onto the program timeline, while this
            # block is still in narration time. Compare both sides in narration
            # time or the cut can land after the next item's first words, splitting
            # that sentence across the title card.
            prev_end_audio = prev.speech_end - shift if prev else 0.0
            cut = round((prev_end_audio + first.speech_start) / 2, 3) if prev else 0.0
            cut = max(cut, cursor)
            audio.append(Piece(cursor, cut, round(cursor + shift, 3)))
            cursor = cut
            if prev:  # the previous picture stays until the card (prev is already in video time)
                prev.segments[-1].end = round(cut + shift, 3)
                prev.end = round(cut + shift, 3)
            first.start = cut
            b.start = cut
            d = max(card_s, lengths.get(b.id, 0.0))
            b.card = (round(cut + shift, 3), round(cut + shift + d, 3))
            shift += d
        _shift_block(b, shift)
        if b.card:  # the card is already in video time; the block starts with it
            b.start = b.card[0]
        prev = b
    audio.append(Piece(cursor, None, round(cursor + shift, 3)))
    tl.audio = audio
    tl.duration = round(tl.duration + shift, 3)
    tl.blocks[-1].segments[-1].end = tl.duration
    tl.blocks[-1].end = tl.duration
    return tl


def _shift_block(b: TBlock, d: float) -> None:
    if not d:
        return
    b.start, b.end = round(b.start + d, 3), round(b.end + d, 3)
    b.speech_start, b.speech_end = round(b.speech_start + d, 3), round(b.speech_end + d, 3)
    for sg in b.segments:
        sg.start, sg.end = round(sg.start + d, 3), round(sg.end + d, 3)
        sg.speech_start, sg.speech_end = round(sg.speech_start + d, 3), round(sg.speech_end + d, 3)
        for w in sg.words:
            w.start, w.end = round(w.start + d, 3), round(w.end + d, 3)


# ---- captions ---------------------------------------------------------------------------------


@dataclass
class Chunk:
    words: list[TWord]
    start: float
    end: float


def chunks(seg_words: list[TWord], max_words: int, max_chars: int, hold: float = 0.6) -> list[Chunk]:
    groups: list[list[TWord]] = []
    cur: list[TWord] = []
    for w in seg_words:
        if cur and (len(cur) >= max_words or len(" ".join(x.text for x in cur + [w])) > max_chars):
            groups.append(cur)
            cur = []
        cur.append(w)
        if PUNCT_END.search(w.text) and len(cur) >= 2:
            groups.append(cur)
            cur = []
    if cur:
        if groups and len(cur) == 1 and len(groups[-1]) < max_words:
            groups[-1].extend(cur)  # no lonely last word
        else:
            groups.append(cur)
    out: list[Chunk] = []
    for i, g in enumerate(groups):
        nxt = groups[i + 1][0].start if i + 1 < len(groups) else None
        end = g[-1].end + hold
        if nxt is not None:
            end = nxt
        out.append(Chunk(g, g[0].start, end))
    return out
