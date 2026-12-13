import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now() -> datetime:
    return datetime.now(UTC)


class ImageStyle(Base):
    """A reusable look for generated images. `{subject}` is replaced with the scene."""

    __tablename__ = "image_styles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(60), default="General")
    prompt_template: Mapped[str] = mapped_column(Text)
    negative: Mapped[str] = mapped_column(Text, default="")
    aspect_ratio: Mapped[str] = mapped_column(String(8), default="16:9")
    builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Asset(Base):
    """Any media linked to a project: images, audio, loops, final videos, thumbnails."""

    __tablename__ = "assets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # image | audio | loop | video | thumbnail
    source: Mapped[str] = mapped_column(String(20))  # flow | upload | local | synth | ffmpeg
    path: Mapped[str] = mapped_column(String(400))  # relative to media dir
    prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    style_id: Mapped[str | None] = mapped_column(ForeignKey("image_styles.id", ondelete="SET NULL"), nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    type: Mapped[str] = mapped_column(String(40))
    queue: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|done|failed|cancelled
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    progress: Mapped[float] = mapped_column(Float, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class LibraryTrack(Base):
    """A reusable music track (Flow Music, upload, or synth), grouped by mood."""

    __tablename__ = "library_tracks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    mood_id: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(20))  # flow_music | upload | synth
    path: Mapped[str] = mapped_column(String(400))
    duration_sec: Mapped[float] = mapped_column(Float)
    prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    uses: Mapped[int] = mapped_column(Integer, default=0)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Content(Base):
    """A finished video and everything needed to publish it."""

    __tablename__ = "contents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(30), default="lofi_mix")
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    mood_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ready")  # draft|ready|scheduled|published|archived
    platforms: Mapped[list[str]] = mapped_column(JSON, default=lambda: ["youtube"])
    video_asset_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    thumbnail_asset_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    audio_asset_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duration_sec: Mapped[float] = mapped_column(Float, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    tracklist: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # [{title, start_sec, library_track_id}]
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_url: Mapped[str | None] = mapped_column(String(400), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    render_job_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    channel_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    thumbnail_spec: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # YouTube
    youtube_video_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    youtube_privacy: Mapped[str | None] = mapped_column(String(20), nullable=True)
    upload_status: Mapped[str | None] = mapped_column(String(20), nullable=True)  # uploading|done|failed
    upload_job_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    upload_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Posts to other platforms: {channel_id: {platform, status, job_id, url, external_id, error, at}}
    posts: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # YouTube resumable-upload session, kept so an upload cut off by a restart can continue (valid ~1 week).
    upload_session_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    upload_warning: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Automatic scheduled uploads: how many times the publisher has tried (reset when the date changes).
    schedule_attempts: Mapped[int] = mapped_column(Integer, default=0)
    # Recycle bin: set when deleted; files stay until it's deleted for good.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Brand(Base):
    """One identity (e.g. "Lofi and Americano") that publishes on several platforms.

    Each platform account is a Channel with `brand_id` set."""

    __tablename__ = "brands"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120))
    niche_id: Mapped[str] = mapped_column(String(40), default="lofi")  # main format
    color: Mapped[str] = mapped_column(String(16), default="#6c4df7")
    # Every format the brand makes (the main one first); empty = just niche_id.
    formats: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Posting goal per week: {"long": 1, "short": 3}
    goal: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Channel(Base):
    """One account on one platform, with its own niche, style and publishing defaults."""

    __tablename__ = "channels"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    brand_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    platform: Mapped[str] = mapped_column(String(20))  # youtube | tiktok | instagram | facebook
    name: Mapped[str] = mapped_column(String(120))
    niche_id: Mapped[str] = mapped_column(String(40), default="lofi")
    color: Mapped[str] = mapped_column(String(16), default="#6c4df7")
    # Style
    image_style_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mood_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    visual: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # animation, ambience_id, ambience_volume…
    # Publishing defaults
    title_template: Mapped[str] = mapped_column(String(200), default="{title}")
    description_footer: Mapped[str] = mapped_column(Text, default="")
    default_tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    default_privacy: Mapped[str] = mapped_column(String(20), default="public")
    notify_subscribers: Mapped[bool] = mapped_column(Boolean, default=True)
    # Connection (filled after sign-in)
    connected: Mapped[bool] = mapped_column(Boolean, default=False)
    external_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    external_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    stats: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PlatformVideo(Base):
    """A video/post on a channel's platform — uploaded by LBRich or not."""

    __tablename__ = "platform_videos"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    channel_id: Mapped[str] = mapped_column(String(32), index=True)
    platform: Mapped[str] = mapped_column(String(20))
    external_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    content_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    views: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(20), default="api")  # api | manual
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class MetricSnapshot(Base):
    """Lifetime totals at a moment (channel-level when platform_video_id is NULL)."""

    __tablename__ = "metric_snapshots"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    channel_id: Mapped[str] = mapped_column(String(32), index=True)
    platform_video_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    views: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shares: Mapped[int | None] = mapped_column(Integer, nullable=True)
    subscribers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    videos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="api")  # api | manual


class DailyMetric(Base):
    """Exact per-day numbers (YouTube Analytics). video_key '' = channel-level."""

    __tablename__ = "daily_metrics"
    __table_args__ = (UniqueConstraint("channel_id", "video_key", "day", name="uq_daily"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    channel_id: Mapped[str] = mapped_column(String(32), index=True)
    video_key: Mapped[str] = mapped_column(String(32), default="")  # platform_video_id or ''
    day: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    views: Mapped[int] = mapped_column(Integer, default=0)
    watch_minutes: Mapped[float] = mapped_column(Float, default=0)
    avg_view_sec: Mapped[float] = mapped_column(Float, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    subs_gained: Mapped[int] = mapped_column(Integer, default=0)
    subs_lost: Mapped[int] = mapped_column(Integer, default=0)


class ExplainerProject(Base):
    """A PaintExplainer-engine video project (its files live in media/explainer/projects/<id>)."""

    __tablename__ = "explainer_projects"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)  # the engine's project id (slug)
    channel_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    content_ids: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)  # output key -> Content.id
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Idea(Base):
    """A video idea in the Planner's backlog: what to make next, in which format, by when."""

    __tablename__ = "ideas"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(200))
    format: Mapped[str] = mapped_column(String(20), default="explainer")  # explainer | cinematic | lofi
    notes: Mapped[str] = mapped_column(Text, default="")
    channel_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_date: Mapped[str | None] = mapped_column(String(10), nullable=True)  # YYYY-MM-DD
    started: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ProjectBin(Base):
    """A project (explainer, cinematic or lo-fi) moved to the Bin: hidden everywhere, files untouched until
    "Delete forever". Restoring just removes this row."""

    __tablename__ = "project_bin"

    id: Mapped[str] = mapped_column(String(200), primary_key=True)  # "<format>:<project id>"
    format: Mapped[str] = mapped_column(String(20))
    project_id: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(300), default="")
    cover: Mapped[str | None] = mapped_column(String(600), nullable=True)
    binned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
