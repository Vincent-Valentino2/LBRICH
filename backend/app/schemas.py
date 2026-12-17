from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, computed_field, field_validator

from app.config import media_url

# SQLite drops the timezone, and every time is stored in UTC: say so, or browsers read it as local time.
UTCDatetime = Annotated[datetime, PlainSerializer(
    lambda d: (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat(), return_type=str, when_used="json")]


class StyleIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = "Custom"
    prompt_template: str = Field(min_length=3)
    negative: str = ""
    aspect_ratio: Literal["16:9", "9:16", "1:1", "4:3", "3:4"] = "16:9"


class StyleOut(StyleIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    builtin: bool


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    kind: str
    source: str
    path: str
    prompt: str | None
    style_id: str | None
    width: int | None
    height: int | None
    duration_sec: float | None
    meta: dict[str, Any]
    created_at: UTCDatetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def url(self) -> str:
        return media_url(self.path)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str | None
    type: str
    queue: str
    status: str
    progress: float
    message: str
    params: dict[str, Any] = {}
    result: dict[str, Any]
    error: str | None
    cancel_requested: bool | None = False
    created_at: UTCDatetime
    updated_at: UTCDatetime


class ImageGenerateIn(BaseModel):
    subject: str = Field(min_length=3, description="What the image shows, e.g. the scene prompt")
    style_id: str | None = None
    count: int = Field(default=2, ge=1, le=4)
    aspect_ratio: Literal["16:9", "9:16", "1:1"] | None = None
    provider: Literal["flow", "local"] = "flow"


class MixTrackIn(BaseModel):
    id: str
    title: str
    durationSec: int = Field(ge=10, le=900)
    bpm: int = Field(ge=40, le=160)
    libraryTrackId: str | None = None  # real audio from the track library


class LofiRenderIn(BaseModel):
    title: str
    mood_id: str
    tracks: list[MixTrackIn] = Field(min_length=1, max_length=120)
    ambience_id: str = "none"
    ambience_volume: int = Field(default=35, ge=0, le=100)
    animation: Literal["rain", "snow", "stars", "fireflies", "dust", "none"] = "none"
    image_asset_id: str | None = None
    scene_prompt: str = ""
    description: str = ""  # YouTube description; the tracklist block is rewritten with exact timestamps
    tags: list[str] = Field(default_factory=list)
    channel_id: str | None = None
    thumb_text: str = Field(default="", max_length=40)  # set: big short title in thumb_color
    thumb_color: str | None = None


class LofiMakeIn(BaseModel):
    """Simple lo-fi: everything else is chosen from these."""
    mood_id: str
    mood_name: str = ""
    theme: str = Field(default="", max_length=120)
    palette_id: str = "amber"
    format: Literal["person", "minimal", "scenery"] = "person"
    minutes: int = Field(default=60, ge=10, le=180)
    bpm: int = Field(default=75, ge=40, le=160)
    title: str = Field(min_length=1, max_length=100)
    thumb_text: str = Field(default="", max_length=40)
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    ambience_id: str = "vinyl"
    ambience_volume: int = Field(default=30, ge=0, le=100)
    animation: Literal["rain", "snow", "stars", "fireflies", "dust", "none"] = "dust"
    channel_id: str | None = None


class TrackPreviewIn(BaseModel):
    mood_id: str
    bpm: int = Field(default=75, ge=40, le=160)
    seconds: int = Field(default=30, ge=8, le=240)
    title: str = "Preview"


class LibraryTrackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    mood_id: str
    title: str
    source: str
    path: str
    duration_sec: float
    prompt: str | None
    favorite: bool
    uses: int
    created_at: UTCDatetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def url(self) -> str:
        return media_url(self.path)


class LibraryGenerateIn(BaseModel):
    mood_id: str
    prompt: str | None = Field(default=None, description="Override the mood's default music prompt")
    count: int = Field(default=2, ge=1, le=6)


class LibraryFillGenerateIn(BaseModel):
    mood_id: str
    minutes: int = Field(default=60, ge=5, le=180)
    batch_size: int = Field(default=4, ge=1, le=4)
    prompt: str | None = None


class LibraryFillIn(BaseModel):
    mood_id: str
    minutes: int = Field(ge=5, le=240)


class ContentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    kind: str
    title: str
    description: str
    tags: list[str]
    mood_id: str | None
    status: str
    platforms: list[str]
    duration_sec: float
    size_bytes: int
    tracklist: list[dict[str, Any]]
    scheduled_at: UTCDatetime | None
    published_at: UTCDatetime | None
    published_url: str | None
    notes: str
    created_at: UTCDatetime
    updated_at: UTCDatetime
    video_url: str | None = None
    thumbnail_url: str | None = None
    audio_url: str | None = None
    channel_id: str | None = None
    thumbnail_spec: dict[str, Any] | None = None
    youtube_video_id: str | None = None
    youtube_privacy: str | None = None
    upload_status: str | None = None
    upload_job_id: str | None = None
    upload_error: str | None = None
    upload_warning: str | None = None
    uploaded_at: UTCDatetime | None = None
    deleted_at: UTCDatetime | None = None
    # Where it stands on its way out: {state, label, problem, fix} (see app/publishing.py)
    publish: dict[str, Any] | None = None
    posts: dict[str, Any] | None = None


class ContentPatch(BaseModel):
    title: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=5000)
    tags: list[str] | None = None
    status: Literal["draft", "ready", "scheduled", "published", "archived"] | None = None
    scheduled_at: UTCDatetime | None = None
    published_url: str | None = None
    notes: str | None = None
    channel_id: str | None = None
    clear_schedule: bool = False


class ContentStats(BaseModel):
    total: int
    in_bin: int = 0
    by_status: dict[str, int]
    total_duration_sec: float
    total_size_bytes: int


class SocialPostIn(BaseModel):
    channel_id: str
    mode: Literal["direct", "draft"] = "draft"  # TikTok: post now, or send to the TikTok inbox
    privacy: str = "SELF_ONLY"  # TikTok privacy_level
    allow_comment: bool = True
    share_to_feed: bool = True  # Instagram Reels


class SocialAppIn(BaseModel):
    key: str = Field(min_length=1, max_length=200)
    secret: str = Field(min_length=1, max_length=300)


class YouTubeUploadIn(BaseModel):
    channel_id: str | None = None  # defaults to the content's channel
    privacy: Literal["private", "unlisted", "public"] = "private"
    publish_at: UTCDatetime | None = Field(default=None, description="Schedule: uploaded as private, YouTube makes it public at this time")
    made_for_kids: bool = False
    notify_subscribers: bool = True
    set_thumbnail: bool = True
    # More YouTube settings (all optional; leaving them out keeps the old behaviour)
    category_id: str | None = Field(default=None, pattern=r"^\d{1,3}$")
    default_language: str | None = Field(default=None, max_length=12)
    license: Literal["youtube", "creativeCommon"] = "youtube"
    embeddable: bool = True
    public_stats_viewable: bool = True
    contains_synthetic_media: bool | None = None


PlatformId = Literal["youtube", "youtube_shorts", "tiktok", "instagram", "facebook"]


class ChannelIn(BaseModel):
    platform: PlatformId
    brand_id: str | None = None  # new channels without one get a brand of their own
    name: str = Field(min_length=1, max_length=120)
    niche_id: str = "lofi"
    color: str = "#6c4df7"
    image_style_id: str | None = None
    mood_ids: list[str] = Field(default_factory=list)
    visual: dict[str, Any] = Field(default_factory=dict)
    title_template: str = "{title}"
    description_footer: str = ""
    default_tags: list[str] = Field(default_factory=list)
    default_privacy: Literal["private", "unlisted", "public"] = "public"
    notify_subscribers: bool = True


class ChannelOut(ChannelIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    platform: str  # type: ignore[assignment]
    connected: bool
    external_id: str | None
    external_title: str | None
    avatar_url: str | None
    stats: dict[str, Any]
    created_at: UTCDatetime
    can_upload: bool = False
    content_count: int = 0


class BrandIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    niche_id: str = "lofi"
    color: str = "#6c4df7"
    formats: list[str] = Field(default_factory=list)
    goal: dict[str, int] = Field(default_factory=dict)

    @field_validator("formats", "goal", mode="before")
    @classmethod
    def _empty(cls, v: Any, info: Any) -> Any:  # older rows have NULL here
        return v if v is not None else ([] if info.field_name == "formats" else {})


class BrandOut(BrandIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: UTCDatetime
    channels: list[ChannelOut] = Field(default_factory=list)


class ThumbSource(BaseModel):
    kind: Literal["asset", "frame"]
    asset_id: str | None = None
    t: float | None = None


class ThumbSpec(BaseModel):
    source: ThumbSource | None = None
    zoom: float = Field(1.0, ge=1, le=3)
    focus_x: float = Field(0.5, ge=0, le=1)
    focus_y: float = Field(0.5, ge=0, le=1)
    brightness: float = Field(1.0, ge=0.3, le=1.8)
    contrast: float = Field(1.05, ge=0.5, le=1.8)
    saturation: float = Field(1.1, ge=0, le=2)
    blur: float = Field(0, ge=0, le=20)
    vignette: float = Field(0.35, ge=0, le=1)
    layout: Literal["classic", "center", "band", "big-number", "split", "minimal", "item"] = "classic"
    font: str = "avenir-heavy"
    headline: str = Field("{title}", max_length=200)
    headline_size: int = Field(92, ge=40, le=180)
    headline_color: str = "#ffffff"
    uppercase: bool = False
    subtitle: str = Field("{length}", max_length=120)
    subtitle_size: int = Field(46, ge=20, le=120)
    subtitle_color: str = "#ffd36b"
    badge: str = Field("{mood}", max_length=60)
    badge_color: str = "#ffffff"
    accent: str = "#6c4df7"
    stroke: int = Field(0, ge=0, le=10)
    shadow: bool = True
    overlay_strength: float = Field(0.65, ge=0, le=1)


class ManualStatsIn(BaseModel):
    channel_id: str
    date: UTCDatetime | None = None  # defaults to now
    followers: int | None = Field(default=None, ge=0)
    views: int | None = Field(default=None, ge=0)
    likes: int | None = Field(default=None, ge=0)
    comments: int | None = Field(default=None, ge=0)
    shares: int | None = Field(default=None, ge=0)
    post: dict[str, Any] | None = None  # {id?} or {title, url, content_id, published_at} — stats for one post


class ChannelYouTubeIn(BaseModel):
    description: str | None = Field(default=None, max_length=1000)
    keywords: str | None = Field(default=None, max_length=500)
    country: str | None = Field(default=None, max_length=2)
    default_language: str | None = Field(default=None, max_length=10)
    unsubscribed_trailer: str | None = Field(default=None, max_length=20)
    made_for_kids: bool | None = None
    localizations: dict[str, dict[str, str]] | None = None


class BannerSpec(BaseModel):
    source: ThumbSource | None = None
    zoom: float = Field(1.0, ge=1, le=3)
    focus_x: float = Field(0.5, ge=0, le=1)
    focus_y: float = Field(0.5, ge=0, le=1)
    brightness: float = Field(0.95, ge=0.3, le=1.8)
    contrast: float = Field(1.05, ge=0.5, le=1.8)
    saturation: float = Field(1.1, ge=0, le=2)
    blur: float = Field(0, ge=0, le=20)
    layout: Literal["center", "left", "minimal"] = "center"
    font: str = "avenir-heavy"
    headline: str = Field("{channel}", max_length=80)
    headline_size: int = Field(150, ge=60, le=260)
    headline_color: str = "#ffffff"
    uppercase: bool = False
    subtitle: str = Field("", max_length=120)
    subtitle_size: int = Field(60, ge=28, le=140)
    subtitle_color: str = "#ffd36b"
    accent: str = "#6c4df7"
    overlay_strength: float = Field(0.45, ge=0, le=1)
    shadow: bool = True
    stroke: int = Field(0, ge=0, le=10)
