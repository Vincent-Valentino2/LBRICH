"""The script JSON you upload (Manifest) and the project state the app keeps (Project).

A video is a list of blocks: an optional intro, the items, an optional outro. Each block has segments
(paragraphs), and each segment has beats: one spoken phrase and the picture on screen while it is said,
with optional on-screen text and a camera move. A segment written the old way (one narration and one
image_prompt) is one beat.

Block ids: "intro", "i01", "i02", ..., "outro". Beat keys: "<block>-s<segment>b<beat>", e.g. "i03-s2b1".
A beat can have more pictures ("more"), shown beside its first one while it is spoken: "i03-s2b1+2", "+3", ...

Languages: English is the main one (`say`, `text`, `short_hook`, `video_title`, `name`). Indonesian is optional
(`say_id`, `text_id`, `short_hook_id`, `video_title_id`, `name_id`); with it, the same pictures and icons render a
second version of every video. LANGS lists them in order.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Optional

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
LANGS = ("en", "id")
LANG_NAMES = {"en": "English", "id": "Indonesian"}
CAMERAS = ("auto", "none", "zoom_in", "zoom_out", "pan_left", "pan_right", "shake")
ICON_SOURCES = ("web", "wiki", "fandom", "tmdb", "openverse")
ITEM_LAYOUTS = ("zoom", "grouped")
GROUP_STYLES = ("grid", "list")
ITEM_ICONS = ("all", "none", "some")
GROUP_PAGE = {"grid": 12, "list": 10}  # items on one page of the grouped layout
LARGE_LIST = 40  # from this many items, the app suggests grouped with icons off


def _clean(v: Optional[str]) -> Optional[str]:
    v = " ".join((v or "").split())
    return v or None


class Extra(BaseModel):
    """One more picture in a beat: it pops in beside the beat's picture(s) when the word `at` is spoken
    (without `at`, the beat's time is shared out evenly). It can be made later: a beat shows what it has."""
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    image_prompt: str = Field(default="", validation_alias=AliasChoices("picture", "image_prompt", "image"))
    at: Optional[str] = None  # a word (or words) of the beat's English line
    refs: list[str] = Field(default_factory=list)  # character sheets attached when it is made ("REF-INF-A")
    aspect: Optional[str] = None  # its own shape ("1:1"), else the channel's

    @field_validator("image_prompt")
    @classmethod
    def _prompt(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("at")
    @classmethod
    def _at(cls, v: Optional[str]) -> Optional[str]:
        return _clean(v)


MAX_MORE = 3  # a beat shows at most 4 pictures


def words_of(text: str) -> list[str]:
    """Lower-case words without punctuation, to find `at` in a line."""
    return [w for w in (re.sub(r"[^\w'-]+", "", t.lower()) for t in text.split()) if w]


class Beat(BaseModel):
    """One phrase and the picture(s) shown while it is spoken."""
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    narration: str = Field(validation_alias=AliasChoices("say", "narration", "narration_en", "line"))  # English
    narration_id: Optional[str] = Field(default=None, validation_alias=AliasChoices("say_id", "narration_id"))
    image_prompt: str = Field(default="", validation_alias=AliasChoices("picture", "image_prompt", "image"))
    onscreen: Optional[str] = Field(default=None, validation_alias=AliasChoices("text", "onscreen"))
    onscreen_id: Optional[str] = Field(default=None, validation_alias=AliasChoices("text_id", "onscreen_id"))
    camera: str = "auto"
    sfx: Optional[str] = None
    more: list[Extra] = Field(default_factory=list, max_length=MAX_MORE)  # pictures shown beside the first
    refs: list[str] = Field(default_factory=list)  # character sheets attached when its picture is made
    aspect: Optional[str] = None  # the picture's own shape ("16:9"), else the channel's

    @field_validator("narration")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("a beat needs its words (say)")
        return v

    @field_validator("narration_id", "onscreen", "onscreen_id")
    @classmethod
    def _tidy(cls, v: Optional[str]) -> Optional[str]:
        return _clean(v)

    @field_validator("camera", mode="before")
    @classmethod
    def _camera(cls, v) -> str:
        v = str(v or "auto").strip().lower().replace("-", "_").replace(" ", "_")
        if v not in CAMERAS:
            raise ValueError(f"camera must be one of {', '.join(CAMERAS)}")
        return v

    def text(self, lang: str) -> Optional[str]:
        """The spoken words in `lang`."""
        return self.narration if lang == "en" else self.narration_id

    def at_fraction(self, j: int) -> tuple[Optional[int], float]:
        """When extra picture j comes in: (index of its `at` word in the English line or None, the fraction of the
        line before it)."""
        ws = words_of(self.narration)
        at = words_of(self.more[j].at or "")
        if at:
            for i in range(len(ws) - len(at) + 1):
                if ws[i:i + len(at)] == at:
                    return i, i / max(1, len(ws))
        return None, (j + 1) / (len(self.more) + 1)

    def overlay(self, lang: str) -> Optional[str]:
        """The on-screen keyword in `lang` (Indonesian falls back to the English one: often a name or number)."""
        return (self.onscreen_id if lang == "id" else None) or self.onscreen


class Segment(BaseModel):
    """A paragraph: one or more beats. {"narration", "image_prompt"} without "beats" is one beat."""
    model_config = ConfigDict(extra="ignore")

    beats: list[Beat] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _one_beat(cls, d):
        if isinstance(d, dict) and "beats" not in d:
            return {"beats": [d]}
        return d


class Character(BaseModel):
    """A recurring character: its reference sheet is made first and attached to every picture that names it."""
    model_config = ConfigDict(extra="ignore")

    ref: str  # "REF-INF-A": also the key of its sheet in the project's pictures
    name: str = ""
    look: str = ""
    sheet_prompt: str


class Item(BaseModel):
    model_config = ConfigDict(extra="ignore")

    index: Optional[int] = None
    name: str
    name_id: Optional[str] = None  # the name shown in the Indonesian version, if it differs
    icon_query: Optional[str] = None  # what to search for (defaults to the name)
    icon_url: Optional[str] = None  # or a direct link to the icon/logo image
    icon_source: Optional[str] = None  # web | wiki | fandom | tmdb | openverse; empty = the first that finds something
    fandom: Optional[str] = None  # the Fandom wiki to search, e.g. "batman" for batman.fandom.com
    is_short_highlight: bool = False  # also make a 9:16 short of this item
    short_hook: Optional[str] = None  # spoken before the item in its short (English)
    short_hook_id: Optional[str] = None  # the same in Indonesian
    segments: list[Segment] = Field(min_length=1)
    characters: list[Character] = Field(default_factory=list)  # their sheets keep faces the same in every picture

    @field_validator("name_id", "short_hook", "short_hook_id", "icon_query", "icon_url", "fandom")
    @classmethod
    def _tidy(cls, v: Optional[str]) -> Optional[str]:
        return _clean(v)

    @field_validator("icon_source", mode="before")
    @classmethod
    def _source(cls, v) -> Optional[str]:
        v = _clean(v)
        if v is None or v == "auto":
            return None
        v = {"wikipedia": "wiki", "brave": "web", "search": "web", "free": "openverse", "commons": "openverse"}.get(v.lower(), v.lower())
        if v not in ICON_SOURCES:
            raise ValueError(f"icon_source must be one of {', '.join(ICON_SOURCES)}")
        return v

    def label(self, lang: str) -> str:
        return (self.name_id if lang == "id" else None) or self.name

    def year(self) -> Optional[str]:
        """The film's year, from its picture search ("Infernal Affairs 2002")."""
        m = re.search(r"\b(19|20)\d\d\b", self.icon_query or "")
        return m.group(0) if m else None

    def spoken_title(self, lang: str) -> str:
        """What the narrator says over the item's title card: "Infernal Affairs, 2002." """
        y = self.year()
        return f"{self.label(lang)}, {y}." if y else f"{self.label(lang)}."

    def hook(self, lang: str) -> Optional[str]:
        return self.short_hook if lang == "en" else self.short_hook_id


class Manifest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    video_title: str
    video_title_id: Optional[str] = None  # shown on the intro/outro of the Indonesian version
    theme_bg_color: Optional[str] = None
    prompt_style: Optional[str] = None  # the drawing style added to prompts; None = the channel's, "" = as written
    full_frame: bool = False  # pictures fill their frame (painted scenes): kept whole, no white cut-out
    intro: list[Segment] = Field(default_factory=list)
    items: list[Item] = Field(min_length=1)
    outro: list[Segment] = Field(default_factory=list)

    @field_validator("theme_bg_color")
    @classmethod
    def _hex(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        if not HEX.match(v):
            raise ValueError(f"theme_bg_color must look like #F8F9FA, got {v!r}")
        return v.upper()

    def title(self, lang: str) -> str:
        return (self.video_title_id if lang == "id" else None) or self.video_title

    def missing_lines(self, lang: str) -> list[str]:
        """Beat keys without words in `lang`."""
        return [k for b in blocks(self) for k, s in zip(b.keys(), b.segments) if not s.text(lang)]

    def langs_available(self) -> list[str]:
        """English always; Indonesian when at least one line is in Indonesian."""
        has_id = any(s.narration_id for b in blocks(self) for s in b.segments)
        return ["en", "id"] if has_id else ["en"]


@dataclass
class Block:
    """An intro, item or outro. `segments` lists its beats in order (the units with a picture);
    `groups` the paragraphs they belong to."""
    id: str
    kind: str  # "intro" | "item" | "outro"
    groups: list[Segment]
    item: Optional[Item] = None
    number: int = 0  # 1-based item number (0 for intro/outro)
    segments: list[Beat] = field(default_factory=list)
    _keys: list[str] = field(default_factory=list)
    group_of: list[int] = field(default_factory=list)  # paragraph index of each beat

    def __post_init__(self) -> None:
        for gi, g in enumerate(self.groups):
            for bi, beat in enumerate(g.beats):
                self.segments.append(beat)
                self._keys.append(f"{self.id}-s{gi + 1}b{bi + 1}")
                self.group_of.append(gi)

    @property
    def name(self) -> str:
        return self.item.name if self.item else self.kind.title()

    def key(self, n: int) -> str:
        return self._keys[n]

    def keys(self) -> list[str]:
        return list(self._keys)


def blocks(m: Manifest) -> list[Block]:
    out: list[Block] = []
    if m.intro:
        out.append(Block("intro", "intro", m.intro))
    for i, it in enumerate(m.items, 1):
        out.append(Block(f"i{i:02d}", "item", it.segments, it, i))
    if m.outro:
        out.append(Block("outro", "outro", m.outro))
    return out


def find_block(m: Manifest, block_id: str) -> Block:
    for b in blocks(m):
        if b.id == block_id:
            return b
    raise KeyError(f"no block {block_id!r}")


def find_segment(m: Manifest, key: str) -> tuple[Block, int, Beat]:
    """The beat with this key (and its block and position in the block)."""
    bid = key.split("-s")[0]
    for b in blocks(m):
        if b.id == bid and key in b._keys:
            i = b._keys.index(key)
            return b, i, b.segments[i]
    raise KeyError(f"no beat {key!r}")


def extra_key(key: str, j: int) -> str:
    """The key of a beat's extra picture j (0-based): "i03-s2b1+2" is its second picture."""
    return f"{key}+{j + 2}"


def picture_keys(key: str, beat: Beat) -> list[tuple[str, str]]:
    """(key, prompt) of every picture of a beat: its own, then its extras."""
    return [(key, beat.image_prompt)] + [(extra_key(key, j), e.image_prompt) for j, e in enumerate(beat.more)]


def find_picture(m: Manifest, key: str) -> tuple[Block, Beat, str]:
    """The beat a picture key belongs to (a beat's own or one of its extras), and that picture's prompt."""
    base, _, n = key.partition("+")
    b, _, beat = find_segment(m, base)
    if not n:
        return b, beat, beat.image_prompt
    j = int(n) - 2 if n.isdigit() else -1
    if not 0 <= j < len(beat.more):
        raise KeyError(f"no picture {key!r}")
    return b, beat, beat.more[j].image_prompt


def picture_refs(key: str, beat: Beat) -> list[str]:
    """The character sheets a picture (a beat's own or an extra) is made with."""
    base, _, n = key.partition("+")
    if not n:
        return list(beat.refs)
    j = int(n) - 2
    return list(beat.more[j].refs) if 0 <= j < len(beat.more) else []


def picture_aspect(key: str, beat: Beat) -> Optional[str]:
    base, _, n = key.partition("+")
    if not n:
        return beat.aspect
    j = int(n) - 2
    return beat.more[j].aspect if 0 <= j < len(beat.more) else None


def sheets(m: Manifest) -> dict[str, Character]:
    """Every character sheet of the video, by its ref."""
    return {c.ref: c for it in m.items for c in it.characters}


def short_hash(*parts: str) -> str:
    return hashlib.sha1("\x1f".join(parts).encode()).hexdigest()[:12]


# ---- project state ---------------------------------------------------------------------------


class ImageVersion(BaseModel):
    n: int
    file: str  # relative to the project folder, the picture as made/uploaded
    cut: Optional[str] = None  # the same with its white background removed (what the render uses)
    source: str = "gemini"  # gemini | local | flow | upload | fake
    prompt_hash: str = ""  # of the segment's image_prompt when made ("" for uploads)
    created: str = ""
    notes: list[str] = Field(default_factory=list)


class ImageSlot(BaseModel):
    versions: list[ImageVersion] = Field(default_factory=list)
    chosen: Optional[int] = None
    error: Optional[str] = None  # last generation error (refusal etc.)

    def current(self) -> Optional[ImageVersion]:
        for v in self.versions:
            if v.n == self.chosen:
                return v
        return None


class IconState(BaseModel):
    file: str
    source: str  # web | wiki | fandom | tmdb | openverse | url | upload
    query: Optional[str] = None
    title: Optional[str] = None  # what the search matched, so a wrong match is easy to spot
    page: Optional[str] = None  # the page the picture came from
    tmdb_id: Optional[int] = None
    error: Optional[str] = None


class AudioState(BaseModel):
    file: str
    words: str
    text_hash: str
    engine: str
    voice: str
    duration: float


class Output(BaseModel):
    kind: str  # long | short | thumb
    file: str
    created: str
    draft: bool = False
    block: Optional[str] = None
    seconds: Optional[float] = None
    lang: Optional[str] = None  # None for the thumbnail (no words on it)


class Project(BaseModel):
    schema_version: int = 2
    id: str
    created: str = ""
    updated: str = ""
    source_file: Optional[str] = None
    manifest: Manifest
    images: dict[str, ImageSlot] = Field(default_factory=dict)
    icons: dict[str, IconState] = Field(default_factory=dict)
    voices: dict[str, AudioState] = Field(default_factory=dict)  # lang -> the narration
    hooks: dict[str, dict[str, AudioState]] = Field(default_factory=dict)  # lang -> block id -> its short's hook
    titles: dict[str, dict[str, AudioState]] = Field(default_factory=dict)  # lang -> item id -> its spoken name
    outputs: dict[str, Output] = Field(default_factory=dict)  # "long-en", "short-i03-id", "thumb-en", ...
    music: Optional[str] = None  # this video's own music file (relative), else the channel's
    languages: Optional[list[str]] = None  # what to render; None = every language the script has
    thumb_style: Optional[str] = None  # a thumbs.STYLES key; None = the channel's default
    thumb_words: dict[str, str] = Field(default_factory=dict)  # "<template>:<lang>" -> its words on this video
    thumb_films: list[str] = Field(default_factory=list)  # item ids the templates feature, in order (empty = automatic)
    # How items come on screen. "zoom": one by one, each with its own title card (zooming into its icon);
    # "grouped": pages of items (a grid or a list) with the current one lit, no zoom. Big lists suit grouped.
    item_layout: str = "zoom"
    group_style: str = "grid"  # grouped only: "grid" (pictures and names) or "list" (numbered names)
    # Per-item icons. "all": every item has one (as before); "none": no icons, an item shows its own first
    # picture, or just its name; "some": only the items in icon_items (e.g. the starters and legendaries).
    item_icons: str = "all"
    icon_items: list[str] = Field(default_factory=list)

    @field_validator("item_layout")
    @classmethod
    def _layout(cls, v: str) -> str:
        if v not in ITEM_LAYOUTS:
            raise ValueError(f"item_layout must be one of {', '.join(ITEM_LAYOUTS)}")
        return v

    @field_validator("group_style")
    @classmethod
    def _gstyle(cls, v: str) -> str:
        if v not in GROUP_STYLES:
            raise ValueError(f"group_style must be one of {', '.join(GROUP_STYLES)}")
        return v

    @field_validator("item_icons")
    @classmethod
    def _icons(cls, v: str) -> str:
        if v not in ITEM_ICONS:
            raise ValueError(f"item_icons must be one of {', '.join(ITEM_ICONS)}")
        return v

    def wants_icon(self, bid: str) -> bool:
        """Does this item get its own icon (searched or drawn)?"""
        return self.item_icons == "all" or (self.item_icons == "some" and bid in self.icon_items)

    @property
    def grouped(self) -> bool:
        return self.item_layout == "grouped"

    @field_validator("languages")
    @classmethod
    def _langs(cls, v: Optional[list[str]]) -> Optional[list[str]]:
        if v is None:
            return None
        v = [lg for lg in LANGS if lg in v]
        if not v:
            raise ValueError("pick at least one language")
        return v

    def bg(self, default: str) -> str:
        return self.manifest.theme_bg_color or default

    def langs(self) -> list[str]:
        """The languages to make and render (a chosen one without its lines yet still counts: status says so)."""
        return self.languages or self.manifest.langs_available()
