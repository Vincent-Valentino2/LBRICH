"""YouTube Data API v3: OAuth connection and resumable uploads.

Setup (once, by the channel owner): create a Google Cloud project, enable the
YouTube Data API v3, configure the OAuth consent screen, create an OAuth client
of type "Web application" with redirect URI REDIRECT_URI, and give LBRich the
downloaded client-secret JSON (Settings → YouTube). Tokens stay in backend/secrets/.
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from app.config import BACKEND_DIR, settings

# Google may hand back extra previously-granted scopes; that's fine.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

log = logging.getLogger("lbrich.youtube")

SECRETS = BACKEND_DIR / "secrets"
CLIENT_SECRET = SECRETS / "youtube_client_secret.json"
TOKENS = SECRETS / "channels"  # one OAuth token per LBRich channel
ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    ANALYTICS_SCOPE,  # watch time, daily views, subscribers gained (YouTube Analytics API)
    "https://www.googleapis.com/auth/youtube.force-ssl",  # manage channel details, banner, watermark, captions
]
MANAGE_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
REDIRECT_URI = f"{settings.api_base_url}/api/youtube/auth/callback"
MUSIC_CATEGORY = "10"

_pending: dict[str, tuple[Any, str, str]] = {}  # oauth state -> (flow, channel_id, return_to)


def token_path(channel_id: str) -> Path:
    return TOKENS / f"{channel_id}.json"


def is_connected(channel_id: str) -> bool:
    return token_path(channel_id).exists()


class YouTubeError(RuntimeError):
    pass


class NotConnected(YouTubeError):
    pass


def _write_private(path: Path, text: str) -> None:
    SECRETS.mkdir(mode=0o700, exist_ok=True)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.write_text(text)
    path.chmod(0o600)


# ---------------- client secret ----------------
def save_client_secret(raw: bytes) -> dict[str, Any]:
    try:
        data = json.loads(raw)
    except ValueError as e:
        raise YouTubeError("That file isn't JSON — download the OAuth client JSON from Google Cloud") from e
    kind = "web" if "web" in data else "installed" if "installed" in data else None
    if not kind or not data[kind].get("client_id") or not data[kind].get("client_secret"):
        raise YouTubeError("Not an OAuth client file (expected a “web” or “installed” client with client_id and client_secret)")
    if kind == "web" and REDIRECT_URI not in data["web"].get("redirect_uris", []):
        raise YouTubeError(f"Add this Authorized redirect URI to the OAuth client, then download the JSON again: {REDIRECT_URI}")
    _write_private(CLIENT_SECRET, json.dumps(data))
    return {"type": kind, "client_id": data[kind]["client_id"]}


def _client_config() -> dict[str, Any]:
    if not CLIENT_SECRET.exists():
        raise NotConnected("The YouTube API app isn’t set up yet — add your OAuth client JSON at the top of the Channels page")
    return json.loads(CLIENT_SECRET.read_text())


# ---------------- OAuth ----------------
def start_auth(channel_id: str, return_to: str) -> str:
    """Google shows an account + brand-channel picker, so each LBRich channel can be a different YouTube channel."""
    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_config(_client_config(), scopes=SCOPES, redirect_uri=REDIRECT_URI)
    url, state = flow.authorization_url(access_type="offline", prompt="consent select_account", include_granted_scopes="true")
    _pending[state] = (flow, channel_id, return_to)
    return url


def return_to_for(state: str, forget: bool = True) -> str:
    """Where a sign-in started, so a failed sign-in can send the user back there."""
    entry = _pending.pop(state, None) if forget else _pending.get(state)
    return entry[2] if entry else "/channels"


def finish_auth(state: str, code: str) -> tuple[str, str]:
    entry = _pending.pop(state, None)
    if not entry:
        raise YouTubeError("This sign-in link expired — click Connect again")
    flow, channel_id, return_to = entry
    flow.fetch_token(code=code)
    _write_private(token_path(channel_id), flow.credentials.to_json())
    return channel_id, return_to


def credentials(channel_id: str):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    tok = token_path(channel_id)
    if not tok.exists():
        raise NotConnected("This channel isn't connected to YouTube — connect it on the Channels page")
    creds = Credentials.from_authorized_user_file(str(tok))
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as e:  # noqa: BLE001
                raise NotConnected(f"YouTube sign-in expired — reconnect in Settings ({e})") from e
            _write_private(tok, creds.to_json())
        else:
            raise NotConnected("YouTube sign-in is invalid — reconnect this channel")
    return creds


def _service(channel_id: str):
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=credentials(channel_id), cache_discovery=False)


def disconnect(channel_id: str) -> None:
    import requests

    tok_file = token_path(channel_id)
    if tok_file.exists():
        try:
            tok = json.loads(tok_file.read_text())
            requests.post("https://oauth2.googleapis.com/revoke", params={"token": tok.get("refresh_token") or tok.get("token")}, timeout=10)
        except Exception:  # noqa: BLE001 - best effort
            pass
        tok_file.unlink(missing_ok=True)


def app_status() -> dict[str, Any]:
    """The shared Google Cloud OAuth app (one app can connect many channels)."""
    return {"configured": CLIENT_SECRET.exists(), "redirect_uri": REDIRECT_URI}


def channel_info(channel_id: str) -> dict[str, Any]:
    out: dict[str, Any] = {"connected": False, "channel": None}
    if not is_connected(channel_id):
        return out
    try:
        res = _service(channel_id).channels().list(part="snippet,statistics", mine=True).execute()
        items = res.get("items", [])
        out["connected"] = True
        if items:
            ch = items[0]
            out["channel"] = {
                "id": ch["id"],
                "title": ch["snippet"]["title"],
                "thumbnail": ch["snippet"].get("thumbnails", {}).get("default", {}).get("url"),
                "subscribers": ch.get("statistics", {}).get("subscriberCount"),
                "videos": ch.get("statistics", {}).get("videoCount"),
            }
    except NotConnected as e:
        out["error"] = str(e)
    except Exception as e:  # noqa: BLE001
        out["connected"] = True
        out["error"] = _friendly(e)
    return out


def _friendly(e: Exception) -> str:
    from googleapiclient.errors import HttpError

    if isinstance(e, HttpError):
        try:
            reason = json.loads(e.content)["error"]["errors"][0].get("reason", "")
            msg = json.loads(e.content)["error"].get("message", "")
        except Exception:  # noqa: BLE001
            reason, msg = "", str(e)
        hints = {
            "quotaExceeded": "Daily YouTube API quota used up (each upload costs ~1,600 of 10,000 units). Try again tomorrow.",
            "uploadLimitExceeded": "Your channel hit YouTube's upload limit for now. Try again later.",
            "youtubeSignupRequired": "This Google account has no YouTube channel yet — create one on youtube.com first.",
            "forbidden": "YouTube refused the request — check the channel is verified and the API is enabled.",
            "accessNotConfigured": "The YouTube Data API v3 isn't enabled in your Google Cloud project. Enable it in the Cloud console, wait a few minutes, then use ⋯ → Refresh stats.",
        }
        return hints.get(reason, f"YouTube API error: {msg or reason}")
    return str(e)


# ---------------- upload ----------------
def upload(
    file: Path,
    *,
    channel_id: str,
    title: str,
    description: str,
    tags: list[str],
    privacy: str,
    publish_at: datetime | None,
    made_for_kids: bool = False,
    notify_subscribers: bool = True,
    category_id: str = MUSIC_CATEGORY,
    default_language: str | None = None,
    license: str = "youtube",
    embeddable: bool = True,
    public_stats_viewable: bool = True,
    contains_synthetic_media: bool | None = None,
    on_progress: Callable[[float], None] | None = None,
    resume_uri: str | None = None,
    on_session: Callable[[str], None] | None = None,
) -> str:
    """Resumable upload. `on_session` gets the session URI once YouTube opens it; pass it back as
    `resume_uri` to continue from the bytes YouTube already has (e.g. after a server restart)."""
    from googleapiclient.http import MediaFileUpload

    status_body: dict[str, Any] = {
        "privacyStatus": privacy, "selfDeclaredMadeForKids": made_for_kids,
        "license": license, "embeddable": embeddable, "publicStatsViewable": public_stats_viewable,
    }
    if contains_synthetic_media is not None:
        # YouTube's "altered or synthetic content" disclosure
        status_body["containsSyntheticMedia"] = contains_synthetic_media
    if publish_at:
        # YouTube publishes a *private* video automatically at publishAt.
        status_body["privacyStatus"] = "private"
        status_body["publishAt"] = publish_at.astimezone().isoformat()
    snippet: dict[str, Any] = {"title": title[:100], "description": description[:5000], "tags": _fit_tags(tags), "categoryId": category_id}
    if default_language:
        snippet["defaultLanguage"] = snippet["defaultAudioLanguage"] = default_language
    body = {"snippet": snippet, "status": status_body}
    media = MediaFileUpload(str(file), mimetype="video/mp4", chunksize=16 * 1024 * 1024, resumable=True)
    try:
        req = _service(channel_id).videos().insert(part="snippet,status", body=body, media_body=media, notifySubscribers=notify_subscribers)
        if resume_uri:
            # Ask YouTube how much it already has, then carry on from there.
            req.resumable_uri = resume_uri
            req._in_error_state = True
        response = None
        retries = 0
        reported = resume_uri
        while response is None:
            try:
                status, response = req.next_chunk()
                retries = 0
                if on_session and req.resumable_uri and req.resumable_uri != reported:
                    reported = req.resumable_uri
                    on_session(reported)
                if status and on_progress:
                    on_progress(status.progress())
            except Exception as e:  # noqa: BLE001 - retry transient network/5xx errors
                from googleapiclient.errors import HttpError

                transient = not isinstance(e, HttpError) or e.resp.status in (500, 502, 503, 504)
                if not transient or retries >= 5:
                    raise
                retries += 1
                time.sleep(2**retries)
    except NotConnected:
        raise
    except Exception as e:  # noqa: BLE001
        raise YouTubeError(_friendly(e)) from e
    return response["id"]


def set_thumbnail(channel_id: str, video_id: str, image: Path) -> str | None:
    """Returns a warning instead of failing — custom thumbnails need a verified channel."""
    from googleapiclient.http import MediaFileUpload

    try:
        _service(channel_id).thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(image), mimetype="image/jpeg")).execute()
        return None
    except Exception as e:  # noqa: BLE001
        return f"Thumbnail not set: {_friendly(e)} (custom thumbnails need a phone-verified channel)"


def _fit_tags(tags: list[str]) -> list[str]:
    """YouTube allows ~500 characters of tags in total."""
    out, total = [], 0
    for t in tags:
        t = t.strip()
        cost = len(t) + (2 if " " in t else 0) + 1
        if t and total + cost <= 480:
            out.append(t)
            total += cost
    return out


# ---------------- analytics ----------------
def granted_scopes(channel_id: str) -> list[str]:
    tok = token_path(channel_id)
    if not tok.exists():
        return []
    return json.loads(tok.read_text()).get("scopes") or []


def has_analytics(channel_id: str) -> bool:
    return ANALYTICS_SCOPE in granted_scopes(channel_id)


def _duration_sec(iso: str) -> float:
    import re

    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0.0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return float(d * 86400 + h * 3600 + mi * 60 + s)


def channel_overview(channel_id: str) -> dict[str, Any]:
    svc = _service(channel_id)
    res = svc.channels().list(part="snippet,statistics,contentDetails", mine=True).execute()
    items = res.get("items") or []
    if not items:
        raise YouTubeError("This Google account has no YouTube channel")
    ch = items[0]
    st = ch.get("statistics", {})
    return {
        "external_id": ch["id"],
        "title": ch["snippet"]["title"],
        "thumbnail": ch["snippet"].get("thumbnails", {}).get("default", {}).get("url"),
        "uploads_playlist": ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads"),
        "subscribers": int(st.get("subscriberCount", 0) or 0),
        "views": int(st.get("viewCount", 0) or 0),
        "videos": int(st.get("videoCount", 0) or 0),
    }


def list_uploads(channel_id: str, playlist_id: str, limit: int = 200) -> list[dict[str, Any]]:
    """All videos on the channel with lifetime stats (≈1 quota unit per 50 videos)."""
    if not playlist_id:
        return []
    svc = _service(channel_id)
    ids: list[str] = []
    page = None
    while len(ids) < limit:
        res = svc.playlistItems().list(part="contentDetails", playlistId=playlist_id, maxResults=50, pageToken=page).execute()
        ids += [i["contentDetails"]["videoId"] for i in res.get("items", [])]
        page = res.get("nextPageToken")
        if not page:
            break
    out: list[dict[str, Any]] = []
    for i in range(0, len(ids), 50):
        res = svc.videos().list(part="snippet,statistics,contentDetails,status", id=",".join(ids[i : i + 50])).execute()
        for v in res.get("items", []):
            st, sn = v.get("statistics", {}), v["snippet"]
            out.append({
                "external_id": v["id"],
                "title": sn.get("title", ""),
                "thumbnail": (sn.get("thumbnails", {}).get("medium") or sn.get("thumbnails", {}).get("default") or {}).get("url"),
                "published_at": sn.get("publishedAt"),
                "duration_sec": _duration_sec(v.get("contentDetails", {}).get("duration", "")),
                "privacy": v.get("status", {}).get("privacyStatus"),
                "views": int(st.get("viewCount", 0) or 0),
                "likes": int(st.get("likeCount", 0) or 0),
                "comments": int(st.get("commentCount", 0) or 0),
            })
    return out


DAILY_METRICS = "views,estimatedMinutesWatched,averageViewDuration,likes,comments,shares,subscribersGained,subscribersLost"


def daily_report(channel_id: str, start: str, end: str, video_id: str | None = None) -> list[dict[str, Any]]:
    """Per-day numbers from the YouTube Analytics API (needs the analytics permission + API enabled)."""
    from googleapiclient.discovery import build

    svc = build("youtubeAnalytics", "v2", credentials=credentials(channel_id), cache_discovery=False)
    kw: dict[str, Any] = {"ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": DAILY_METRICS,
                          "dimensions": "day", "sort": "day"}
    if video_id:
        kw["filters"] = f"video=={video_id}"
    try:
        res = svc.reports().query(**kw).execute()
    except Exception as e:  # noqa: BLE001
        msg = _friendly(e)
        if "has not been used" in msg or "disabled" in msg or "accessNotConfigured" in msg:
            msg = "Enable the “YouTube Analytics API” in your Google Cloud project to get watch time and daily views."
        raise YouTubeError(msg) from e
    cols = [h["name"] for h in res.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in res.get("rows", [])]


# ---------------- upload eligibility & processing status ----------------
SHORT_LIMIT_SEC = 15 * 60
VERIFY_URL = "https://www.youtube.com/verify"

REJECTION_HINTS = {
    "length": f"Over 15 minutes and the channel isn't verified. Verify it at {VERIFY_URL}, then upload again.",
    "duplicate": "YouTube says this is a duplicate of a video already on the channel.",
    "copyright": "Rejected for copyright.",
    "inappropriate": "Rejected as inappropriate content.",
    "termsOfUse": "Rejected for breaking YouTube's terms of use.",
    "uploaderAccountSuspended": "The uploader account is suspended.",
    "uploaderAccountClosed": "The uploader account is closed.",
    "trademark": "Rejected for trademark reasons.",
    "legal": "Rejected for legal reasons.",
}


def long_uploads_status(channel_id: str) -> str:
    """'allowed' | 'eligible' | 'disallowed' | 'longUploadsUnspecified'."""
    res = _service(channel_id).channels().list(part="status", mine=True).execute()
    items = res.get("items") or []
    return (items[0].get("status", {}) if items else {}).get("longUploadsStatus", "longUploadsUnspecified")


def video_status(channel_id: str, video_id: str) -> dict[str, Any]:
    res = _service(channel_id).videos().list(part="status,processingDetails", id=video_id).execute()
    items = res.get("items") or []
    if not items:
        return {"exists": False}
    st, pd = items[0].get("status", {}), items[0].get("processingDetails", {})
    return {
        "exists": True,
        "upload_status": st.get("uploadStatus"),  # uploaded | processed | rejected | failed | deleted
        "rejection_reason": st.get("rejectionReason"),
        "failure_reason": st.get("failureReason"),
        "privacy": st.get("privacyStatus"),
        "processing": pd.get("processingStatus"),  # processing | succeeded | failed | terminated
    }


def set_publish_at(channel_id: str, video_id: str, publish_at: datetime | None) -> None:
    """Move (or clear) the time YouTube makes a private video public. Cleared: it stays private."""
    try:
        svc = _service(channel_id)
        items = svc.videos().list(part="status", id=video_id).execute().get("items") or []
        if not items:
            raise YouTubeError("The video is no longer on YouTube")
        st = items[0]["status"]
        body = {"privacyStatus": "private", "selfDeclaredMadeForKids": st.get("selfDeclaredMadeForKids", False)}
        if publish_at:
            body["publishAt"] = publish_at.astimezone().isoformat()
        svc.videos().update(part="status", body={"id": video_id, "status": body}).execute()
    except YouTubeError:
        raise
    except Exception as e:  # noqa: BLE001
        raise YouTubeError(_friendly(e)) from e


def describe_problem(vs: dict[str, Any]) -> str | None:
    if not vs.get("exists"):
        return "The video is no longer on YouTube — it was rejected during processing or deleted in Studio."
    if vs.get("upload_status") == "rejected":
        r = vs.get("rejection_reason") or ""
        return REJECTION_HINTS.get(r, f"YouTube rejected the video ({r or 'no reason given'}).")
    if vs.get("upload_status") == "failed" or vs.get("processing") in ("failed", "terminated"):
        return f"YouTube couldn't process the video ({vs.get('failure_reason') or vs.get('processing')}). Try uploading again."
    return None


# ---------------- channel management ----------------
def has_manage(channel_id: str) -> bool:
    return MANAGE_SCOPE in granted_scopes(channel_id)


def channel_details(channel_id: str) -> dict[str, Any]:
    res = _service(channel_id).channels().list(part="snippet,brandingSettings,localizations,status", mine=True).execute()
    items = res.get("items") or []
    if not items:
        raise YouTubeError("This Google account has no YouTube channel")
    ch = items[0]
    sn, bs, st = ch.get("snippet", {}), ch.get("brandingSettings", {}), ch.get("status", {})
    bc = bs.get("channel", {})
    return {
        "id": ch["id"],
        "title": sn.get("title"),
        "handle": sn.get("customUrl"),
        "avatar": (sn.get("thumbnails", {}).get("high") or sn.get("thumbnails", {}).get("default") or {}).get("url"),
        "description": bc.get("description", sn.get("description", "")),
        "keywords": bc.get("keywords", ""),
        "country": bc.get("country"),
        "default_language": bc.get("defaultLanguage"),
        "unsubscribed_trailer": bc.get("unsubscribedTrailer"),
        "banner_url": bs.get("image", {}).get("bannerExternalUrl"),
        "localizations": ch.get("localizations", {}),
        "made_for_kids": st.get("selfDeclaredMadeForKids", st.get("madeForKids")),
        "long_uploads": st.get("longUploadsStatus"),
        "studio": {
            "profile": f"https://studio.youtube.com/channel/{ch['id']}/editing/profile",
            "branding": f"https://studio.youtube.com/channel/{ch['id']}/editing/images",
            "details": f"https://studio.youtube.com/channel/{ch['id']}/editing/details",
            "verify": VERIFY_URL,
        },
    }


def _need_manage(channel_id: str) -> None:
    if not has_manage(channel_id):
        raise NotConnected("Reconnect this channel to allow managing its details (one more permission).")


def update_details(channel_id: str, *, description: str | None = None, keywords: str | None = None, country: str | None = None,
                   default_language: str | None = None, unsubscribed_trailer: str | None = None) -> None:
    """brandingSettings overwrites every writable field, so read the current set and send it all back."""
    _need_manage(channel_id)
    svc = _service(channel_id)
    cur = svc.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
    bc = dict(cur.get("brandingSettings", {}).get("channel", {}))
    for k, v in (("description", description), ("keywords", keywords), ("country", country),
                 ("defaultLanguage", default_language), ("unsubscribedTrailer", unsubscribed_trailer)):
        if v is not None:
            if v == "":
                bc.pop(k, None)
            else:
                bc[k] = v
    keep = {k: bc[k] for k in ("description", "keywords", "country", "defaultLanguage", "unsubscribedTrailer", "trackingAnalyticsAccountId") if k in bc}
    try:
        svc.channels().update(part="brandingSettings", body={"id": cur["id"], "brandingSettings": {"channel": keep}}).execute()
    except Exception as e:  # noqa: BLE001
        raise YouTubeError(_friendly(e)) from e


def update_localizations(channel_id: str, localizations: dict[str, dict[str, str]]) -> None:
    _need_manage(channel_id)
    svc = _service(channel_id)
    cid = svc.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    body = {"id": cid, "localizations": {k: {"title": v.get("title", ""), "description": v.get("description", "")} for k, v in localizations.items()}}
    try:
        svc.channels().update(part="localizations", body=body).execute()
    except Exception as e:  # noqa: BLE001
        raise YouTubeError(_friendly(e) + " (set the channel's default language first)") from e


def set_made_for_kids(channel_id: str, value: bool) -> None:
    _need_manage(channel_id)
    svc = _service(channel_id)
    cid = svc.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    try:
        svc.channels().update(part="status", body={"id": cid, "status": {"selfDeclaredMadeForKids": value}}).execute()
    except Exception as e:  # noqa: BLE001
        raise YouTubeError(_friendly(e)) from e


def upload_banner(channel_id: str, image: Path) -> str:
    from googleapiclient.http import MediaFileUpload

    svc = _service(channel_id)
    try:
        res = svc.channelBanners().insert(media_body=MediaFileUpload(str(image), mimetype="image/jpeg")).execute()
    except Exception as e:  # noqa: BLE001
        raise YouTubeError(_friendly(e)) from e
    url = res.get("url")
    if url and has_manage(channel_id):
        # Older API behaviour needed this second step; harmless if the insert already applied it.
        try:
            cur = svc.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
            bs = cur.get("brandingSettings", {})
            keep = {k: v for k, v in bs.get("channel", {}).items() if k in ("description", "keywords", "country", "defaultLanguage", "unsubscribedTrailer", "trackingAnalyticsAccountId")}
            svc.channels().update(part="brandingSettings", body={"id": cur["id"], "brandingSettings": {"channel": keep, "image": {"bannerExternalUrl": url}}}).execute()
        except Exception:  # noqa: BLE001
            log.info("banner second step not needed or not accepted; banner insert alone applies it")
    return url or ""


def set_watermark(channel_id: str, image: Path, *, timing: str = "offsetFromStart", offset_ms: int = 0, duration_ms: int | None = None) -> None:
    from googleapiclient.http import MediaFileUpload

    svc = _service(channel_id)
    cid = svc.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    t: dict[str, Any] = {"type": timing, "offsetMs": str(offset_ms)}
    if duration_ms:
        t["durationMs"] = str(duration_ms)
    body = {"timing": t, "position": {"type": "corner", "cornerPosition": "topRight"}, "targetChannelId": cid}
    mime = "image/png" if image.suffix.lower() == ".png" else "image/jpeg"
    try:
        svc.watermarks().set(channelId=cid, body=body, media_body=MediaFileUpload(str(image), mimetype=mime)).execute()
    except Exception as e:  # noqa: BLE001
        raise YouTubeError(_friendly(e)) from e


def upload_captions(channel_id: str, video_id: str, srt: Path, language: str, name: str = "") -> None:
    from googleapiclient.http import MediaFileUpload

    body = {"snippet": {"videoId": video_id, "language": language, "name": name, "isDraft": False}}
    try:
        _service(channel_id).captions().insert(part="snippet", body=body, media_body=MediaFileUpload(str(srt), mimetype="application/octet-stream")).execute()
    except Exception as e:  # noqa: BLE001
        raise YouTubeError(_friendly(e)) from e


def remove_watermark(channel_id: str) -> None:
    svc = _service(channel_id)
    cid = svc.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    try:
        svc.watermarks().unset(channelId=cid).execute()
    except Exception as e:  # noqa: BLE001
        raise YouTubeError(_friendly(e)) from e
