"""Channel settings (channel.json) and the app's folders.

Everything that is the same for every video lives here: the voice, the locked drawing style,
the mascot, caption look, layout, mix levels and render settings. The script JSON of each video
only carries what changes per video.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, model_validator

STYLE = (
    "Minimalist 2D MS Paint style cartoon drawing, like a quick doodle made with the mouse. "
    "Thick uneven black outlines, flat solid colors, no shading, no gradients, no shadows, no text, "
    "no letters, no speech bubbles. Pure solid white background (#FFFFFF) with nothing else in it. "
    "The character is centered with a wide empty white margin around it; nothing touches the edges."
)

MASCOT_PROMPT = (
    "Character reference sheet of ONE recurring cartoon mascot: a simple stick-figure person with a "
    "big round white head, two dot eyes, a small mouth, black stick body, arms and legs. "
    "Standing straight, neutral friendly expression, front view, full body."
)


def root_dir() -> Path:
    """The app folder: $PAINTX_HOME, else the repo this package is installed from."""
    env = os.environ.get("PAINTX_HOME")
    if env:
        return Path(env).expanduser()
    repo = Path(__file__).resolve().parents[2]
    if (repo / "pyproject.toml").exists():
        return repo
    return Path.home() / "PaintExplainer"


def projects_dir() -> Path:
    return root_dir() / "projects"


def channel_dir() -> Path:
    """Shared assets: mascot sheet, sfx/, music/."""
    return root_dir() / "channel"


class LangVoice(BaseModel):
    voice: str
    rate: str = "+0%"
    pitch: str = "+0Hz"


def _default_voices() -> dict[str, LangVoice]:
    return {"en": LangVoice(voice="en-US-BrianNeural", rate="+5%", pitch="-2Hz"),
            "id": LangVoice(voice="id-ID-ArdiNeural", rate="+5%", pitch="-6Hz")}


class Speaker(BaseModel):
    """One language's voice, as voice.speak() needs it."""
    engine: str
    voice: str
    rate: str
    pitch: str


class VoiceCfg(BaseModel):
    engine: str = "edge"  # "edge" (Microsoft neural voice via edge-tts) or "fake" (offline beeps, for tests)
    voices: dict[str, LangVoice] = Field(default_factory=_default_voices)  # per language: "en", "id"
    lead_s: float = 0.12  # a picture appears this long before its first word
    tail_s: float = 0.8  # silence kept after the last word

    @model_validator(mode="before")
    @classmethod
    def _old_single_voice(cls, d):
        """channel.json from before languages: one Indonesian voice at the top level."""
        if isinstance(d, dict) and "voice" in d and "voices" not in d:
            d = dict(d)
            vs = {k: v.model_dump() for k, v in _default_voices().items()}
            vs["id"] = {"voice": d.pop("voice"), "rate": d.pop("rate", "+5%"), "pitch": d.pop("pitch", "-6Hz")}
            d["voices"] = vs
        return d

    def speaker(self, lang: str) -> Speaker:
        v = self.voices.get(lang) or _default_voices()[lang]
        return Speaker(engine=self.engine, voice=v.voice, rate=v.rate, pitch=v.pitch)


class ImagesCfg(BaseModel):
    engine: str = "gemini"  # gemini (paid API) | local (free: FLUX.2 Klein on this Mac) | flow (Google Flow in Chrome)
    flow_concurrency: int = 12  # prompts Flow draws at the same time (12 at once: 12 pictures in 55 s)
    flow_model: str = ""  # Flow's model family, e.g. "Nano Banana 2 Lite"; empty = whatever Flow has selected
    local_model: str = "RunPod/FLUX.2-klein-4B-mflux-4bit"
    local_size: int = 512  # long side in pixels; 512 is enough for a doodle and ~4x faster than 1024
    local_steps: int = 4
    local_python: str = ""  # mflux's Python; empty = find the `uv tool install mflux` one
    model: str = "gemini-nano-banana-2.1"
    image_size: str = "1K"
    aspect: str = "1:1"
    concurrency: int = 4
    api: str = "auto"
    prices: dict[str, float] = Field(default_factory=lambda: {
        "gemini-nano-banana-2.1": 0.067,
        "gemini-3.1-flash-image": 0.067,
        "gemini-3.1-flash-lite-image": 0.03,
        "gemini-3-pro-image": 0.134,
        "fake": 0.0,
    })
    style: str = STYLE
    mascot_prompt: str = MASCOT_PROMPT
    use_mascot: bool = False  # attach channel/mascot.png to every picture (a recurring character)


class CaptionsCfg(BaseModel):
    """Captions: dark ink words on the paper background, the spoken word on a yellow marker."""
    font: str = "InterDisplay-ExtraBold.otf"
    size: int = 62  # 16:9 video (1920x1080)
    short_size: int = 72  # 9:16 shorts (1080x1920)
    color: str = "#1B1A17"
    highlight: str = "#1B1A17"  # the spoken word's text
    highlight_bg: Optional[str] = "#FFD84D"  # the marker behind the spoken word (None = no marker)
    outline_color: str = "#FFFFFF"  # a soft halo so words stay readable over a picture
    outline: int = 5
    max_words: int = 4
    max_chars: int = 26
    uppercase: bool = False
    long_enabled: bool = True  # captions burned into the 16:9 video (shorts always have them); LBRich uploads subtitles instead
    long_position: str = "bottom"  # 16:9 captions: "bottom", or "top" (a plain line under the item's title)
    long_size: Optional[int] = None  # 16:9 caption size when it differs from `size`


class LayoutCfg(BaseModel):
    label: str = "name"  # under the icon: "name", "index_name" ("3. Name") or "none"
    label_font: str = "Inter-Bold.otf"
    label_size: int = 54
    label_color: str = "#151515"
    title_font: str = "InterDisplay-Black.otf"  # intro/outro: the video title instead of an icon
    title_size: int = 92
    icon_radius: int = 26
    icon_outline: int = 6  # black frame around the icon (0 = none)
    card_number: bool = True  # "#3" above the item's name on its title card
    overlay_font: str = "InterDisplay-Black.otf"  # on-screen keyword text ("text" of a beat)
    overlay_size: int = 112
    overlay_color: str = "#FFD84D"
    overlay_outline_color: str = "#111111"
    overlay_outline: int = 10
    overlay_angle: float = -4.0  # degrees, a little tilt
    icon_shape: str = "rounded"  # "rounded" (picture in a framed card) or "circle" (round icons made by LBRich)
    grid_labels: bool = False  # names under the icons in the grid
    header: bool = False  # 16:9 item beats: the item's name at the top centre and its icon at the top right
    header_font: str = "Comic Sans MS Bold.ttf"
    header_size: int = 64


class RenderCfg(BaseModel):
    fps: int = 30
    crf: int = 20
    preset: str = "veryfast"
    draft_scale: float = 0.5
    draft_crf: int = 28
    pop_frames: int = 6  # length of the pop-in animation
    pop_from: float = 0.86  # starting scale of a pop-in (lower = a bigger jump)
    pop_overshoot: float = 1.04
    end_hold_s: float = 1.0
    workers: int = 4  # threads drawing frames
    card_s: float = 1.6  # each item's title card (icon + name); 0 = none
    say_titles: bool = True  # the narrator says each item's name and year over its title card (long video)
    title_gap_s: float = 0.5  # the card stays this long after its spoken name
    mini_title: bool = True  # the item's poster and name stay in the top-left corner during its beats (long video)
    zoom: float = 0.08  # how far zoom_in / zoom_out move over a beat
    pan: float = 0.035  # how far pan_left / pan_right move, share of the width
    shake_px: int = 18
    shake_s: float = 0.35
    overview: bool = True  # the intro shows every item's picture in a grid (no intro pictures needed)
    card_zoom_s: float = 0.6  # each title card starts on that grid and zooms into the item (0 = no zoom)
    transition: str = "card"  # 16:9 between items: "card" (title card) or "gridpan" (back to the grid, pan to the next)
    pan_s: float = 0.9  # gridpan: how long the camera takes to move from one icon to the next
    grid_hold_s: float = 1.2  # gridpan: the whole grid is shown this long before zooming into the first item
    grid_cols: int = 6  # gridpan: icons per row


class MixCfg(BaseModel):
    sfx_db: float = -9.0
    music_db: float = -27.0
    music_fade_s: float = 3.0
    lufs: float = -14.0
    true_peak_db: float = -1.0


class ThumbCfg(BaseModel):
    style: str = "fan"  # fan | wall | number | grid (see thumbs.py); a video can pick its own
    width: int = 1280
    height: int = 720
    grid: str = "auto"  # "auto" picks the grid that fits the icons' shape best, or e.g. "4x3"
    max_icons: int = 12
    gap: int = 6
    gap_color: str = "#111111"


class ShortsCfg(BaseModel):
    enabled: bool = True
    hook_gap_s: float = 0.25  # pause between the hook line and the item
    tail_s: float = 0.5
    end_hold_s: float = 0.6


class Channel(BaseModel):
    schema_version: int = 1
    name: str = "My channel"
    default_bg: str = "#F8F9FA"
    default_sfx: Optional[str] = "pop"  # at the first beat of each paragraph that names no sound; null = silent
    card_sfx: Optional[str] = "whoosh"  # when an item's title card comes in
    music: Optional[str] = None  # a file in channel/music used under every video without its own
    voice: VoiceCfg = Field(default_factory=VoiceCfg)
    images: ImagesCfg = Field(default_factory=ImagesCfg)
    captions: CaptionsCfg = Field(default_factory=CaptionsCfg)
    layout: LayoutCfg = Field(default_factory=LayoutCfg)
    render: RenderCfg = Field(default_factory=RenderCfg)
    mix: MixCfg = Field(default_factory=MixCfg)
    thumb: ThumbCfg = Field(default_factory=ThumbCfg)
    shorts: ShortsCfg = Field(default_factory=ShortsCfg)


_lock = threading.Lock()


def channel_file() -> Path:
    return root_dir() / "channel.json"


def load_channel() -> Channel:
    f = channel_file()
    if f.exists():
        return Channel.model_validate_json(f.read_text(encoding="utf-8"))
    return Channel()


def save_channel(ch: Channel) -> None:
    f = channel_file()
    with _lock:
        tmp = f.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(ch.model_dump(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, f)


def mascot_file() -> Optional[Path]:
    f = channel_dir() / "mascot.png"
    return f if f.exists() else None
