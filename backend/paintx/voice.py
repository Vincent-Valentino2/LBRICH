"""Narration: the whole script read in one request by a Microsoft neural voice (edge-tts).

One continuous read sounds natural (separately made sentences each restart their intonation),
and the service returns the exact time of every word, so each segment's start and end come from
the words themselves. Needs internet: the text is sent to Microsoft's speech service.

engine "fake" makes offline beeps with evenly spaced word times, for tests and dry runs.
"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Callable, Optional

from paintx import media
from paintx.schema import AudioState
from paintx.words import Word, save_words

TICKS = 10_000_000  # edge-tts offsets are in 100 ns units


async def _speak(text: str, voice: str, rate: str, pitch: str, mp3: Path) -> list[Word]:
    import edge_tts

    words: list[Word] = []
    com = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary",
                               connect_timeout=20, receive_timeout=180, max_retries=4, retry_delay=3.0)
    with mp3.open("wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / TICKS
                words.append(Word(chunk["text"], round(start, 3), round(start + chunk["duration"] / TICKS, 3)))
    # long texts are sent in pieces; keep the times rising even if a piece's offsets restart
    shift, last = 0.0, 0.0
    for w in words:
        if w.start + shift < last - 0.05:
            shift = last - w.start + 0.05
        w.start, w.end = round(w.start + shift, 3), round(w.end + shift, 3)
        last = w.end
    return words


def _fake(text: str, wav: Path) -> list[Word]:
    words, t = [], 0.25
    for tok in text.split():
        d = 0.12 + 0.045 * len(tok)
        words.append(Word(tok, round(t, 3), round(t + d, 3)))
        t += d + (0.35 if tok[-1] in ".!?" else 0.08)
    total = t + 0.3
    media.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
               f"aevalsrc=0.15*sin(2*PI*220*t)*(0.5+0.5*sin(2*PI*3*t)):s=48000:d={total:.3f}",
               "-ac", "1", "-c:a", "pcm_s16le", str(wav)])
    return words


def speak(text: str, wav: Path, words_file: Path, vc, log: Callable[[str], None] = print) -> list[Word]:
    """Write `wav` (48 kHz mono) and its word timings."""
    text = " ".join(text.split())
    if not text:
        raise ValueError("nothing to say")
    wav.parent.mkdir(parents=True, exist_ok=True)
    if vc.engine == "fake":
        words = _fake(text, wav)
    else:
        try:
            import edge_tts  # noqa: F401
        except ImportError as e:
            raise RuntimeError("the Microsoft voice needs the edge-tts package") from e
        with tempfile.TemporaryDirectory() as tmp:
            mp3 = Path(tmp) / "voice.mp3"
            for attempt in range(3):  # a long read can stall once; start it over rather than fail
                try:
                    words = asyncio.run(_speak(text, vc.voice, vc.rate, vc.pitch, mp3))
                    break
                except Exception as e:  # noqa: BLE001
                    if attempt == 2:
                        raise RuntimeError(f"the Microsoft voice failed (internet?): {e!r}") from e
                    log(f"voice: stalled ({type(e).__name__}), trying again")
            if not mp3.exists() or mp3.stat().st_size == 0:
                raise RuntimeError("the Microsoft voice returned no audio (check the internet connection)")
            media.to_wav(mp3, wav)
    if not words:
        raise RuntimeError("the voice returned no word timings")
    save_words(words, words_file)
    log(f"voice: {len(words)} words, {media.duration(wav):.1f} s")
    return words


def make_state(st, wav: Path, words_file: Path, text_hash: str, vc) -> AudioState:
    return AudioState(file=str(wav.relative_to(st.dir)), words=str(words_file.relative_to(st.dir)),
                      text_hash=text_hash, engine=vc.engine, voice=vc.voice if vc.engine != "fake" else "fake",
                      duration=round(media.duration(wav), 3))


def preview(text: str, out: Path, vc) -> Path:
    speak(text, out, out.with_suffix(".words.json"), vc, log=lambda s: None)
    return out


def list_voices(locale_prefix: Optional[str] = "id-") -> list[dict]:
    try:
        import edge_tts

        vs = asyncio.run(edge_tts.list_voices())
    except Exception:  # noqa: BLE001
        return []
    out = [{"name": v["ShortName"], "gender": v.get("Gender"), "locale": v.get("Locale")} for v in vs]
    return [v for v in out if not locale_prefix or v["locale"].startswith(locale_prefix.rstrip("-"))]

