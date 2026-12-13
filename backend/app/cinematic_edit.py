"""Cinematic Storytelling: narration, timing and the rough cut.

Narration: the whole script is read in one continuous pass (separately voiced lines restart their intonation),
with the time of every word. It is then cut at each line's end, and the line's `hold_after` silence goes in.

Timing: scenes play one after another. A scene's narration starts after any black / title shots that open it.
Each shot starts on its `cue` word (a beat early, so the cut lands as the word does); a shot without a cue
follows the previous one after that shot's `dur`. A scene lasts as long as its narration, or its shots if those
need longer; a scene with no narration lasts its shots' `dur`.

Rough cut: every shot's clip trimmed or held to its slot, black / title / card shots drawn, narration on top.
No sound design, grade or subtitles yet: it is for checking the timing.

Files in media/cinematic/<slug>/: audio/raw.wav + raw-words.json (the read), audio/narration.wav,
timeline.json, cut/rough.mp4.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import numpy as np
from scipy.io import wavfile

from app import cinematic as cin

RATE = 48000
SCENE_GAP = 0.35  # silence between one scene's narration and the next
CUE_LEAD = 0.12  # a cut lands this much before its cue word starts
MIN_SHOT = 1.2  # no shot shorter than this
MIN_HOLD = 2.5  # ...and a shot planned long gets at least this, so a cue right after it doesn't flash it by
OPENERS = ("black", "title")  # shots that play before a scene's narration starts
FONT = Path(__file__).resolve().parents[1] / "paintx" / "fonts" / "Inter-SemiBold.otf"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


# ---------------- narration ----------------
def _lines(story: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for s in story["scenes"]:
        for i, ln in enumerate(s.get("lines") or []):
            out.append({"scene": s["id"], "i": i, "say": " ".join(ln["say"].split()), "hold": float(ln.get("hold_after") or 0.35)})
    return out


def _voice(story: dict[str, Any]) -> SimpleNamespace:
    v = story.get("voice") or {}
    return SimpleNamespace(engine=v.get("engine", "edge"), voice=v.get("id", "en-US-AndrewNeural"),
                           rate=v.get("rate", "+0%"), pitch=v.get("pitch", "+0Hz"))


def _align(lines: list[dict[str, Any]], words: list[Any]) -> list[tuple[int, int]]:
    """(first word index, last word index) of each line in the TTS words, matching normalised tokens in order."""
    spans, j = [], 0
    for ln in lines:
        toks = [t for t in (_norm(x) for x in ln["say"].split()) if t]
        first = last = None
        for t in toks:
            for k in range(j, min(j + 4, len(words))):  # small look-ahead: TTS may split or skip a token
                if _norm(words[k].text) == t or (t.startswith(_norm(words[k].text)) and _norm(words[k].text)):
                    first = k if first is None else first
                    last, j = k, k + 1
                    break
        if first is None:  # nothing matched: take the next word so timing stays monotonic
            first = last = min(j, len(words) - 1)
            j += 1
        spans.append((first, last))
    return spans


def narrate(slug: str, log: Callable[[str], None] = print, force: bool = False) -> dict[str, Any]:
    """Read the script once (cached by text + voice), cut it into lines. Returns per-line audio + word times."""
    from paintx import voice as pvoice
    from paintx.words import load_words

    story = cin.load_story(slug)
    lines = _lines(story)
    if not lines:
        raise RuntimeError("The story has no narration lines")
    vc = _voice(story)
    text = " ".join(ln["say"] for ln in lines)
    h = hashlib.sha256(json.dumps([text, vars(vc)]).encode()).hexdigest()[:16]
    d = cin._dir(slug) / "audio"
    raw, wfile, meta = d / "raw.wav", d / "raw-words.json", d / "raw.json"
    if force or not (raw.exists() and meta.exists() and json.loads(meta.read_text()).get("hash") == h):
        log(f"Narration: reading {len(text.split())} words with {vc.voice}")
        pvoice.speak(text, raw, wfile, vc, log=log)
        meta.write_text(json.dumps({"hash": h, "voice": vars(vc)}))
    words = load_words(wfile)
    rate, pcm = wavfile.read(raw)
    if rate != RATE:
        raise RuntimeError(f"narration is {rate} Hz, expected {RATE}")
    pcm = pcm.astype(np.float32) / 32768 if pcm.dtype == np.int16 else pcm.astype(np.float32)
    spans = _align(lines, words)
    # cut points: halfway through the gap between one line's last word and the next line's first
    cuts = [0.0]
    for a, b in zip(spans, spans[1:]):
        cuts.append((words[a[1]].end + words[b[0]].start) / 2)
    cuts.append(len(pcm) / RATE)
    out = []
    for n, (ln, (a, b)) in enumerate(zip(lines, spans)):
        t0, t1 = cuts[n], cuts[n + 1]
        seg = pcm[int(t0 * RATE):int(t1 * RATE)]
        tail = max(0.0, t1 - words[b].end)  # natural pause already in the read after the last word
        out.append({**ln, "audio": seg, "speech_end": words[b].end - t0,
                    "extra_hold": max(0.0, ln["hold"] - tail),
                    "words": [{"text": w.text, "start": round(w.start - t0, 3), "end": round(w.end - t0, 3)}
                              for w in words[a:b + 1]]})
    return {"lines": out, "voice": vars(vc), "hash": h}


# ---------------- timeline ----------------
def build_timeline(slug: str, log: Callable[[str], None] = print, force_voice: bool = False) -> dict[str, Any]:
    story = cin.load_story(slug)
    nar = narrate(slug, log=log, force=force_voice)
    by_scene: dict[str, list[dict[str, Any]]] = {}
    for ln in nar["lines"]:
        by_scene.setdefault(ln["scene"], []).append(ln)

    t = 0.0
    scenes, shots_out, audio_blocks, subs = [], [], [], []
    for s in story["scenes"]:
        shots = s.get("shots") or []
        lines = by_scene.get(s["id"], [])
        lead = 0.0
        for sh in shots:  # openers play before the narration
            if sh.get("kind") in OPENERS and not sh.get("cue"):
                lead += float(sh.get("dur") or 3)
            else:
                break
        start = t
        narr_at = start + lead
        # this scene's words on the absolute clock
        words, cursor = [], narr_at
        for ln in lines:
            audio_blocks.append((cursor, ln["audio"]))
            for w in ln["words"]:
                words.append({**w, "start": round(cursor + w["start"], 3), "end": round(cursor + w["end"], 3)})
            subs.append({"start": round(cursor + ln["words"][0]["start"], 3), "end": round(cursor + ln["speech_end"], 3), "text": ln["say"]})
            cursor += len(ln["audio"]) / RATE + ln["extra_hold"]
        narr_end = cursor

        # place shots
        starts: list[float] = []
        wi = 0
        for k, sh in enumerate(shots):
            if k == 0:
                starts.append(start)
                continue
            # the previous shot gets at least half its planned length (up to MIN_HOLD), even if this cue comes sooner
            prev = starts[-1] + max(MIN_SHOT, min(MIN_HOLD, 0.5 * float(shots[k - 1].get("dur") or 0)))
            cue = sh.get("cue")
            at = None
            if cue:
                c = _norm(cue)
                for m in range(wi, len(words)):
                    if _norm(words[m]["text"]).startswith(c) or c.startswith(_norm(words[m]["text"]) or "\0"):
                        at, wi = words[m]["start"] - CUE_LEAD, m + 1
                        break
            if at is None:  # no cue, or the cue word wasn't found: follow the previous shot
                at = starts[-1] + float(shots[k - 1].get("dur") or 6)
                if cue:
                    log(f"Timing: cue {cue!r} of {sh['id']} not found in {s['id']}'s narration; placed after the previous shot")
            starts.append(max(prev, at))
        last = shots[-1] if shots else {}
        last_min = float(last.get("dur") or 3) if last.get("kind") in ("black", "title", "card") else 3.0
        end = max(narr_end, (starts[-1] + last_min) if starts else narr_end)
        if not lines:
            end = max(end, start + sum(float(sh.get("dur") or 6) for sh in shots))
        end = round(end + (SCENE_GAP if lines else 0), 3)
        for k, sh in enumerate(shots):
            a, b = starts[k], (starts[k + 1] if k + 1 < len(shots) else end)
            shots_out.append({"id": sh["id"], "scene": s["id"], "kind": sh.get("kind"), "start": round(a, 3),
                              "end": round(b, 3), "length": round(b - a, 3), "text": sh.get("text"),
                              "planned": float(sh.get("dur") or 0)})
        scenes.append({"id": s["id"], "name": s.get("name"), "start": round(start, 3), "end": end,
                       "narration": [round(narr_at, 3), round(narr_end, 3)] if lines else None})
        t = end

    total = t
    mix = np.zeros(int(total * RATE) + RATE, np.float32)
    for at, seg in audio_blocks:
        i = int(at * RATE)
        mix[i:i + len(seg)] += seg[: len(mix) - i]
    mix = mix[: int(total * RATE)]
    d = cin._dir(slug) / "audio"
    wavfile.write(d / "narration.wav", RATE, (np.clip(mix, -1, 1) * 32767).astype(np.int16))
    tl = {"duration": round(total, 3), "voice": nar["voice"], "scenes": scenes, "shots": shots_out, "subtitles": subs}
    cin._write(cin._dir(slug) / "timeline.json", tl)
    log(f"Timeline: {len(shots_out)} shots, {total / 60:.1f} min")
    return tl


def load_timeline(slug: str) -> dict[str, Any] | None:
    f = cin._dir(slug) / "timeline.json"
    return json.loads(f.read_text()) if f.exists() else None


# ---------------- rough cut ----------------
def _ff(args: list[str]) -> None:
    from app.video.ffmpeg import run

    run(args)


def _card(text: str, seconds: float, out: Path) -> None:
    """White text on black, fading in and out. Drawn with PIL: this FFmpeg build has no drawtext filter."""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (1280, 720), "black")
    d = ImageDraw.Draw(img)
    lines = text.split("\n")
    fonts = [ImageFont.truetype(str(FONT), 46 if n == 0 else 30) for n in range(len(lines))]
    sizes = [d.textbbox((0, 0), ln, font=f) for ln, f in zip(lines, fonts)]
    heights = [b[3] - b[1] for b in sizes]
    gap = 22
    y = (720 - (sum(heights) + gap * (len(lines) - 1))) / 2
    for ln, f, b, h in zip(lines, fonts, sizes, heights):
        d.text(((1280 - (b[2] - b[0])) / 2 - b[0], y - b[1]), ln, font=f, fill=(235, 235, 230) if f is fonts[0] else (160, 160, 155))
        y += h + gap
    png = out.with_suffix(".png")
    img.save(png)
    fade = min(0.6, seconds / 4)
    _ff(["-loop", "1", "-i", str(png), "-t", f"{seconds:.3f}",
         "-vf", f"fps=24,fade=in:st=0:d={fade:.2f},fade=out:st={seconds - fade:.3f}:d={fade:.2f},format=yuv420p",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an", str(out)])


def _black(seconds: float, out: Path) -> None:
    _ff(["-f", "lavfi", "-i", f"color=c=black:s=1280x720:r=24:d={seconds:.3f}", "-vf", "format=yuv420p",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an", str(out)])


def _fit(clip: Path, seconds: float, out: Path) -> None:
    """The clip trimmed to `seconds`, or held on its last frame when it's shorter."""
    _ff(["-i", str(clip), "-vf", f"fps=24,scale=1280:720,tpad=stop_mode=clone:stop_duration={seconds:.3f},format=yuv420p",
         "-t", f"{seconds:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an", str(out)])


def rough_cut(slug: str, progress: Callable[[float, str], None], force_voice: bool = False) -> dict[str, Any]:
    tl = build_timeline(slug, log=lambda m: progress(2, m), force_voice=force_voice)
    d = cin._dir(slug)
    missing = [s["id"] for s in tl["shots"] if s["kind"] in cin.DRAWN and not cin._clip_file(slug, s["id"]).exists()]
    out = d / "cut" / "rough.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cine-cut-") as tmp:
        tmpd = Path(tmp)
        parts = []
        for n, s in enumerate(tl["shots"]):
            seg = tmpd / f"{n:03d}.mp4"
            # whole frames from the rounded start and end on the film's clock, so rounding never adds up
            L = (round(s["end"] * 24) - round(s["start"] * 24)) / 24
            clip = cin._clip_file(slug, s["id"])
            if s["kind"] in ("title", "card") and s.get("text"):
                _card(s["text"], L, seg)
            elif s["kind"] in cin.DRAWN and clip.exists():
                _fit(clip, L, seg)
            elif s["kind"] in cin.DRAWN and cin._file_for(slug, s["id"]).exists():  # no clip yet: the still
                from app.video.kenburns import make_clip

                make_clip(cin._file_for(slug, s["id"]), seg, seconds=L, move="none")
            else:
                _black(L, seg)
            parts.append(seg)
            progress(5 + 85 * (n + 1) / len(tl["shots"]), f"Rough cut: shot {n + 1}/{len(tl['shots'])}")
        lst = tmpd / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts))
        progress(92, "Rough cut: joining shots and adding narration")
        tmp_out = tmpd / "rough.mp4"
        _ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(d / "audio" / "narration.wav"),
             "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
             "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-shortest", "-movflags", "+faststart", str(tmp_out)])
        shutil.move(str(tmp_out), out)
    return {"duration": tl["duration"], "shots": len(tl["shots"]), "missing_clips": missing}
