from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LBRICH_", env_file=BACKEND_DIR / ".env", extra="ignore")

    api_base_url: str = "http://localhost:8010"  # used for the YouTube OAuth redirect
    frontend_url: str = "http://localhost:5174"
    database_url: str = f"sqlite:///{BACKEND_DIR / 'lbrich.db'}"
    media_dir: Path = BACKEND_DIR / "media"

    # Flow (primary image source) — driven through a real Chrome window.
    flow_url: str = "https://flow.google.com"
    flow_music_url: str = "https://www.flowmusic.app"
    flow_profile_dir: Path = BACKEND_DIR / ".flow-profile"
    flow_browser_channel: str = "chrome"  # installed Google Chrome; "" = bundled Chromium
    flow_timeout_sec: int = 240

    # Rendering
    video_width: int = 1920
    video_height: int = 1080
    loop_fps: int = 24
    loop_seconds: int = 8
    audio_sample_rate: int = 44100
    video_encoder: str = "libx264"  # or h264_videotoolbox


settings = Settings()
settings.media_dir.mkdir(parents=True, exist_ok=True)


def media_path(rel: str) -> Path:
    return settings.media_dir / rel


def media_url(rel: str) -> str:
    return f"/media/{rel}"
