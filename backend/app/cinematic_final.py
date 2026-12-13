"""Cinematic Storytelling: the final edit.

Sound: each scene's location bed (room tone, rain, hospital hum...) under the whole scene; each shot's "sfx"
(beds for the length of the shot, hits on its first frame; "silence" pulls everything else down); a low drone
under acts 3-5; the end card's sparse piano. Everything but the voice ducks while the narrator speaks.
Loudness: -14 LUFS (YouTube).

Picture: every shot graded (look.grade), with film grain (look.grain), a soft vignette, the 2.39:1 letterbox
(look.letterbox) and subtitles drawn in the lower bar, from the narration's own word timings.

Out (media/cinematic/<slug>/final/): <slug>.mp4 (16:9), subtitles.srt, short-N.mp4 (9:16: the picture centred over
a blurred copy, the hook on top), thumbnail.jpg. Each video is registered in Content ("Finished videos").
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import signal
from scipy.io import wavfile

from app import cinematic as cin
from app import cinematic_edit as ce
from app.audio import cine_sfx as sx

SR = sx.SR
FONTS = Path(__file__).resolve().parents[1] / "paintx" / "fonts"
W, H, FPS = 1280, 720, 24

# levels (linear, on peak-normalised sounds)
BED = 0.07
SHOT_BED = 0.11
HIT = 0.32
DRONE = 0.045
PIANO = 0.16
DUCK = 0.45  # beds and music drop to this while the narrator speaks

GRADES = {  # FFmpeg filter chains for look.grade
    "cold-green": "colorbalance=rs=-0.04:gs=0.03:bs=0.01:rm=-0.03:gm=0.02:bm=-0.01:rh=0.0:gh=0.01:bh=-0.02,"
                  "eq=contrast=1.06:saturation=0.82:gamma=0.97",
    "warm": "colorbalance=rs=0.03:bs=-0.03:rm=0.02:bm=-0.02,eq=saturation=0.95",
    "none": "null",
}


# ---------------- sound ----------------
def _place(mix: np.ndarray, x: np.ndarray, at: float, gain: float, fade: float = 0.25) -> None:
    i = int(at * SR)
    if i >= len(mix):
        return
    x = x[: len(mix) - i].astype(np.float32) * gain
    f = min(int(fade * SR), len(x) // 2)
    if f > 0:
        r = np.linspace(0, 1, f, dtype=np.float32)
        x[:f] *= r
        x[-f:] *= r[::-1]
    mix[i:i + len(x)] += x


def _voice_envelope(voice: np.ndarray) -> np.ndarray:
    """1 while the narrator speaks, 0 in the gaps, smoothed so the ducking breathes rather than pumps."""
    win = int(0.05 * SR)
    rms = np.sqrt(np.maximum(0, signal.convolve(voice ** 2, np.ones(win) / win, mode="same")))
    on = (rms > 0.01).astype(np.float32)
    att = signal.butter(1, 4, "lowpass", fs=SR, output="sos")
    return np.clip(signal.sosfiltfilt(att, on), 0, 1).astype(np.float32)


def mix_sound(slug: str, story: dict[str, Any], tl: dict[str, Any]) -> Path:
    d = cin._dir(slug)
    rate, voice = wavfile.read(d / "audio" / "narration.wav")
    voice = voice.astype(np.float32) / 32768
    n = int(tl["duration"] * SR)
    voice = np.pad(voice, (0, max(0, n - len(voice))))[:n]
    under = np.zeros(n, np.float32)  # everything that ducks
    hits = np.zeros(n, np.float32)  # one-shots: don't duck (they're the point)
    quiet = np.ones(n, np.float32)  # "silence" shots

    locs = {l["id"]: l.get("ambience") for l in story.get("locations") or []}
    scenes = {s["id"]: s for s in story["scenes"]}
    shots = {sh["id"]: sh for s in story["scenes"] for sh in s.get("shots") or []}
    for k, sc in enumerate(tl["scenes"]):
        amb = locs.get(scenes[sc["id"]].get("location"))
        L = sc["end"] - sc["start"]
        if amb:
            _place(under, sx.sound(amb, L + 0.6, seed=k + 1), sc["start"] - 0.3 if sc["start"] > 0.3 else 0, BED, fade=0.6)
        act = scenes[sc["id"]].get("act") or 0
        if 3 <= act <= 5:
            _place(under, sx.sound("drone-low", L + 1.0, seed=7), max(0, sc["start"] - 0.5), DRONE, fade=1.0)
    for s in tl["shots"]:
        sh = shots.get(s["id"], {})
        for name in sh.get("sfx") or []:
            if name == "silence":
                a, b = int(s["start"] * SR), int(s["end"] * SR)
                quiet[a:b] = 0.12
            elif name in sx.BEDS:
                _place(under, sx.sound(name, s["length"], seed=len(s["id"])), s["start"], SHOT_BED, fade=0.3)
            else:
                _place(hits, sx.sound(name), s["start"], HIT, fade=0.005)
        if sh.get("music") == "end_card":
            _place(under, sx.piano(tl["duration"] - s["start"]), s["start"], PIANO, fade=0.05)
    q = signal.sosfiltfilt(signal.butter(1, 3, "lowpass", fs=SR, output="sos"), quiet).astype(np.float32)
    env = _voice_envelope(voice)
    duck = 1 - (1 - DUCK) * env
    out = voice + under * duck * q + hits
    # fade the very end
    f = int(1.5 * SR)
    out[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    raw = d / "final" / "mix-raw.wav"
    raw.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(raw, SR, (np.clip(out, -1, 1) * 32767).astype(np.int16))
    return raw


# ---------------- subtitles ----------------
def subtitle_chunks(slug: str, tl: dict[str, Any], max_chars: int = 44) -> list[dict[str, Any]]:
    """Short subtitle lines from the narration's word timings: split at sentence ends, commas when long, or length."""
    nar = ce.narrate(slug, log=lambda m: None)
    by_scene = {sc["id"]: sc for sc in tl["scenes"]}
    chunks: list[dict[str, Any]] = []
    # rebuild absolute word times the same way the timeline did
    cursor_by_scene: dict[str, float] = {}
    for ln in nar["lines"]:
        sc = by_scene[ln["scene"]]
        if ln["scene"] not in cursor_by_scene:
            cursor_by_scene[ln["scene"]] = (sc["narration"] or [sc["start"]])[0]
        at = cursor_by_scene[ln["scene"]]
        toks = ln["say"].split()
        words = ln["words"]
        # map display tokens onto timed words in order (same normalisation as the alignment)
        cur: list[str] = []
        t0 = None
        wi = 0

        def flush(t_end: float) -> None:
            nonlocal cur, t0
            if cur and t0 is not None:
                chunks.append({"start": round(t0, 3), "end": round(t_end, 3), "text": " ".join(cur)})
            cur, t0 = [], None

        for tok in toks:
            nt = ce._norm(tok)
            w = None
            if nt:
                for m in range(wi, min(wi + 4, len(words))):
                    if ce._norm(words[m]["text"]) and (ce._norm(words[m]["text"]) == nt or nt.startswith(ce._norm(words[m]["text"]))):
                        w, wi = words[m], m + 1
                        break
            if t0 is None:
                t0 = at + (w["start"] if w else (words[wi - 1]["end"] if wi else 0))
            cur.append(tok)
            end = at + (w["end"] if w else (words[wi - 1]["end"] if wi else 0))
            text = " ".join(cur)
            if tok[-1:] in ".?!" or (tok[-1:] in ",:;—" and len(text) > max_chars * 0.55) or len(text) > max_chars:
                flush(end)
        flush(at + ln["speech_end"])
        cursor_by_scene[ln["scene"]] = at + len(ln["audio"]) / ce.RATE + ln["extra_hold"]
    # each stays up a beat after its last word, but never into the next one
    for a, b in zip(chunks, chunks[1:]):
        a["end"] = round(min(b["start"] - 0.04, max(a["end"] + 0.35, a["start"] + 1.0)), 3)
    if chunks:
        chunks[-1]["end"] = round(chunks[-1]["end"] + 0.6, 3)
    return chunks


def _srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_srt(chunks: list[dict[str, Any]], out: Path) -> Path:
    out.write_text("".join(f"{i}\n{_srt_time(c['start'])} --> {_srt_time(c['end'])}\n{c['text']}\n\n"
                           for i, c in enumerate(chunks, 1)), encoding="utf-8")
    return out


def _sub_png(text: str, out: Path, bar: int) -> None:
    """One subtitle line, centred in the lower letterbox bar (or above the bottom edge when there's no bar)."""
    img = Image.new("RGBA", (W, max(bar, 80)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(str(FONTS / "Inter-SemiBold.otf"), 26)
    b = d.textbbox((0, 0), text, font=f)
    x, y = (W - (b[2] - b[0])) / 2 - b[0], (img.height - (b[3] - b[1])) / 2 - b[1]
    if not bar:  # over picture: a soft shadow
        d.text((x + 2, y + 2), text, font=f, fill=(0, 0, 0, 200))
    d.text((x, y), text, font=f, fill=(238, 236, 228, 255))
    img.save(out)


# ---------------- picture ----------------
def _bar(look: dict[str, Any]) -> int:
    lb = str(look.get("letterbox") or "")
    try:
        ratio = float(lb)
    except ValueError:
        return 0
    return max(0, int(round((H - W / ratio) / 2 / 2)) * 2) if ratio > W / H else 0


def _shot_segment(src_args: list[str], L: float, out: Path, look: dict[str, Any], subs: list[tuple[float, float, Path]],
                  graded: bool) -> None:
    bar = _bar(look)
    grain = float(look.get("grain") or 0)
    chain = ["fps=24", "scale=1280:720", f"tpad=stop_mode=clone:stop_duration={L:.3f}"]
    if graded:
        chain.append(GRADES.get(look.get("grade") or "none", "null"))
        if grain:
            # strength ~5 at grain 0.35: much stronger temporal noise multiplies the file size (9 -> 10x bigger)
            chain.append(f"noise=alls={int(2 + grain * 9)}:allf=t")
        chain.append("vignette=angle=PI/5")
    if bar:
        chain.append(f"crop=1280:{H - 2 * bar}:0:{bar},pad=1280:720:0:{bar}:black")
    chain.append("format=yuv420p")
    inputs, fc, last = list(src_args), [f"[0:v]{','.join(chain)}[v0]"], "v0"
    for k, (a, b, png) in enumerate(subs, 1):
        inputs += ["-loop", "1", "-t", f"{L:.3f}", "-i", str(png)]
        y = H - bar if bar else H - 110
        fc.append(f"[{last}][{k}:v]overlay=0:{y}:enable='between(t,{a:.3f},{b:.3f})'[v{k}]")
        last = f"v{k}"
    ce._ff([*inputs, "-filter_complex", ";".join(fc), "-map", f"[{last}]", "-t", f"{L:.3f}", "-r", "24",
            "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-tune", "film", "-an", str(out)])


def render_long(slug: str, story: dict[str, Any], tl: dict[str, Any], chunks: list[dict[str, Any]], mix: Path,
                progress: Callable[[float, str], None]) -> Path:
    d = cin._dir(slug)
    look = story.get("look") or {}
    bar = _bar(look)
    out = d / "final" / f"{slug}.mp4"
    with tempfile.TemporaryDirectory(prefix="cine-final-") as tmp:
        tmpd = Path(tmp)
        pngs: dict[int, Path] = {}
        for i, c in enumerate(chunks):
            pngs[i] = tmpd / f"sub{i:04d}.png"
            _sub_png(c["text"], pngs[i], bar)
        parts = []
        for n, s in enumerate(tl["shots"]):
            a, b = round(s["start"] * FPS) / FPS, round(s["end"] * FPS) / FPS
            L = b - a
            subs = [(max(0, c["start"] - a), min(L, c["end"] - a), pngs[i]) for i, c in enumerate(chunks)
                    if c["end"] > a and c["start"] < b]
            seg = tmpd / f"{n:03d}.mp4"
            clip = cin._clip_file(slug, s["id"])
            if s["kind"] in ("title", "card") and s.get("text"):
                card = tmpd / f"card{n}.mp4"
                ce._card(s["text"], L, card)
                _shot_segment(["-i", str(card)], L, seg, look, subs, graded=False)
            elif s["kind"] in cin.DRAWN and clip.exists():
                _shot_segment(["-i", str(clip)], L, seg, look, subs, graded=True)
            elif s["kind"] in cin.DRAWN and cin._file_for(slug, s["id"]).exists():
                _shot_segment(["-loop", "1", "-i", str(cin._file_for(slug, s["id"]))], L, seg, look, subs, graded=True)
            else:
                _shot_segment(["-f", "lavfi", "-i", f"color=c=black:s=1280x720:r=24:d={L:.3f}"], L, seg, look, subs, graded=False)
            parts.append(seg)
            progress(10 + 70 * (n + 1) / len(tl["shots"]), f"Final: shot {n + 1}/{len(tl['shots'])}")
        lst = tmpd / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts))
        progress(82, "Final: joining shots, mixing to -14 LUFS")
        tmp_out = tmpd / "final.mp4"
        ce._ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(mix), "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k",
                "-shortest", "-movflags", "+faststart", str(tmp_out)])
        shutil.move(str(tmp_out), out)
    return out


# ---------------- shorts + thumbnail ----------------
def _wrap(d: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if d.textbbox((0, 0), t, font=font)[2] > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def _text_png(text: str, out: Path, size: int, width: int, w: int, h: int, weight: str = "InterDisplay-ExtraBold.otf") -> None:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(str(FONTS / weight), size)
    lines = _wrap(d, text, f, width)
    lh = int(size * 1.18)
    y = (h - lh * len(lines)) / 2
    for ln in lines:
        b = d.textbbox((0, 0), ln, font=f)
        x = (w - (b[2] - b[0])) / 2 - b[0]
        d.text((x + 3, y + 3), ln, font=f, fill=(0, 0, 0, 180))
        d.text((x, y), ln, font=f, fill=(245, 243, 235, 255))
        y += lh
    img.save(out)


def render_short(slug: str, long_video: Path, start: float, end: float, hook: str, end_card: str, out: Path, bar: int = 0) -> Path:
    """9:16: the letterboxed picture centred over a blurred, darkened copy; the hook up top; an end line at the end."""
    L = end - start
    with tempfile.TemporaryDirectory(prefix="cine-short-") as tmp:
        hook_png, end_png = Path(tmp) / "hook.png", Path(tmp) / "end.png"
        _text_png(hook, hook_png, 62, 940, 1080, 520)
        _text_png(end_card, end_png, 46, 900, 1080, 300, "Inter-Bold.otf")
        fc = ("[0:v]split[a][b];"
              f"[a]crop=1280:{720 - 2 * bar}:0:{bar},"  # blur only the picture, not the bars and their subtitles
              "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=28,eq=brightness=-0.18:saturation=0.7[bg];"
              "[b]scale=1080:-2[fg];"
              "[bg][fg]overlay=0:(H-h)/2[v1];"
              f"[v1][1:v]overlay=0:150:enable='lt(t,{min(L, 6.0):.2f})'[v2];"
              f"[v2][2:v]overlay=0:1430:enable='gt(t,{max(0.0, L - 3.0):.2f})',format=yuv420p[v]")
        ce._ff(["-ss", f"{start:.3f}", "-t", f"{L:.3f}", "-i", str(long_video), "-loop", "1", "-i", str(hook_png),
                "-loop", "1", "-i", str(end_png), "-filter_complex", fc, "-map", "[v]", "-map", "0:a", "-t", f"{L:.3f}",
                "-r", "30", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
                "-af", f"afade=in:st=0:d=0.3,afade=out:st={max(0, L - 0.8):.2f}:d=0.8", "-movflags", "+faststart", str(out)])
    return out


def render_thumbnail(slug: str, story: dict[str, Any], out: Path) -> Path | None:
    t = story.get("thumbnail") or {}
    src = cin._file_for(slug, "thumbnail")
    if not src.exists():
        return None
    from app.video.loop import cover

    img = cover(Image.open(src).convert("RGB"), 1280, 720)
    # darken the side the text sits on
    grad = Image.linear_gradient("L").rotate(90).resize((1280, 720))
    img = Image.composite(Image.new("RGB", img.size, (0, 0, 0)), img, grad.point(lambda v: int(v * 0.75)))
    d = ImageDraw.Draw(img)
    big = ImageFont.truetype(str(FONTS / "InterDisplay-Black.otf"), 128)
    small = ImageFont.truetype(str(FONTS / "Inter-Bold.otf"), 40)
    text = (t.get("text") or story["title"]).upper()
    lines = _wrap(d, text, big, 560)
    y = 720 / 2 - len(lines) * 140 / 2
    for ln in lines:
        b = d.textbbox((0, 0), ln, font=big)
        x = 1280 - 60 - (b[2] - b[0]) - b[0]
        d.text((x + 4, y + 4), ln, font=big, fill=(0, 0, 0))
        d.text((x, y), ln, font=big, fill=(242, 238, 226))
        y += 140
    film = story.get("film") or {}
    if film:
        label = f"{film.get('title', '').upper()} ({film.get('year', '')})"
        b = d.textbbox((0, 0), label, font=small)
        d.text((1280 - 60 - (b[2] - b[0]) - b[0], y + 10), label, font=small, fill=(200, 60, 50))
    img.save(out, quality=92)
    return out


# ---------------- Content ----------------
def register(slug: str, story: dict[str, Any], long_video: Path, shorts: list[tuple[dict[str, Any], Path]],
             thumb: Path | None, srt: Path, tl: dict[str, Any]) -> list[str]:
    from app.db import session_scope
    from app.models import Asset, Content, new_id
    from app.pipelines.explainer_build import _asset
    from app.video import ffmpeg

    st = cin.load_state(slug)
    ids: dict[str, str] = dict(st.get("content_ids") or {})
    pid = f"cinematic-{slug}"
    made = []
    film = story.get("film") or {}
    chapters = "\n".join(f"{int(sc['start'] // 60)}:{int(sc['start'] % 60):02d} {s.get('name') or sc['id']}"
                         for sc, s in zip(tl["scenes"], story["scenes"]) if s.get("act") is not None and (s.get("lines") or s.get("act") == 0))
    credit = f"{film.get('title')} ({film.get('year')}), directed by {film.get('director')}." if film else ""
    with session_scope() as db:
        items = [("long", long_video, None)] + [(sh["id"], f, sh) for sh, f in shorts]
        for key, video, sh in items:
            c = db.get(Content, ids[key]) if key in ids else None
            if c is None:
                c = Content(id=new_id(), project_id=pid, kind="cinematic_long" if key == "long" else "cinematic_short",
                            title="", status="ready")
                db.add(c)
            if story.get("channel_id"):
                c.channel_id = story["channel_id"]
            dur = ffmpeg.probe_duration(video)
            if key == "long":
                c.title = story["title"][:100]
                c.description = c.description or "\n\n".join(x for x in [story.get("subtitle") or "", credit, chapters] if x)
            else:
                c.title = f"{sh.get('title') or sh['hook']} #shorts"[:100]
                c.description = c.description or "\n\n".join(x for x in [sh.get("hook", ""), credit] if x)
            c.duration_sec, c.size_bytes = dur, video.stat().st_size
            rel = video.resolve().relative_to(cin.settings.media_dir.resolve()).as_posix()
            old = db.get(Asset, c.video_asset_id) if c.video_asset_id else None
            if not old or old.path != rel:
                c.video_asset_id = _asset(db, pid, "video", video, duration_sec=dur, meta={"cinematic": slug, "output": key}).id
            if not c.thumbnail_spec:
                tf = thumb if (key == "long" and thumb) else video.with_suffix(".jpg")
                if tf == video.with_suffix(".jpg"):
                    ffmpeg.run(["-ss", str(min(2.0, dur / 2)), "-i", str(video), "-frames:v", "1", "-q:v", "3", str(tf)])
                c.thumbnail_asset_id = _asset(db, pid, "thumbnail", tf, meta={"cinematic": slug}).id
            if key == "long":
                for a in db.query(Asset).filter(Asset.kind == "subtitles", Asset.project_id == pid).all():
                    db.delete(a)
                _asset(db, pid, "subtitles", srt, meta={"content_id": c.id, "lang": "en"})
            ids[key] = c.id
            made.append(c.id)
    st = cin.load_state(slug)
    st["content_ids"] = ids
    cin._save_state(slug, st)
    return made


# ---------------- all of it ----------------
def final_edit(slug: str, progress: Callable[[float, str], None]) -> dict[str, Any]:
    story = cin.load_story(slug)
    progress(1, "Final: timing")
    tl = ce.build_timeline(slug, log=lambda m: progress(2, m))
    d = cin._dir(slug) / "final"
    d.mkdir(parents=True, exist_ok=True)
    progress(4, "Final: sound design")
    mix = mix_sound(slug, story, tl)
    chunks = subtitle_chunks(slug, tl)
    srt = write_srt(chunks, d / "subtitles.srt")
    progress(8, f"Final: {len(chunks)} subtitle lines")
    long_video = render_long(slug, story, tl, chunks, mix, progress)
    scenes = {sc["id"]: sc for sc in tl["scenes"]}
    shorts = []
    for k, sh in enumerate(story.get("shorts") or [], 1):
        a, b = scenes.get(sh.get("from")), scenes.get(sh.get("to"))
        if not a or not b:
            continue
        progress(88 + 2 * k, f"Final: short {k}")
        f = render_short(slug, long_video, a["start"], b["end"], sh.get("hook") or "", sh.get("end_card") or "", d / f"{sh['id']}.mp4",
                         bar=_bar(story.get("look") or {}))
        shorts.append((sh, f))
    progress(96, "Final: thumbnail")
    thumb = render_thumbnail(slug, story, d / "thumbnail.jpg")
    progress(98, "Final: adding to Finished videos")
    content = register(slug, story, long_video, shorts, thumb, srt, tl)
    return {"duration": tl["duration"], "subtitles": len(chunks), "shorts": len(shorts), "content_ids": content}


def final_info(slug: str) -> dict[str, Any] | None:
    d = cin._dir(slug) / "final"
    long_video = d / f"{slug}.mp4"
    if not long_video.exists():
        return None
    story = cin.load_story(slug)
    return {
        "video_url": cin._url(long_video),
        "srt_url": cin._url(d / "subtitles.srt") if (d / "subtitles.srt").exists() else None,
        "thumbnail_url": cin._url(d / "thumbnail.jpg") if (d / "thumbnail.jpg").exists() else None,
        "shorts": [{"id": sh["id"], "title": sh.get("title"), "url": cin._url(d / f"{sh['id']}.mp4")}
                   for sh in story.get("shorts") or [] if (d / f"{sh['id']}.mp4").exists()],
    }
