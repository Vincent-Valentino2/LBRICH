"""TikTok (Content Posting API) and Meta (Facebook Pages + Instagram) — sign-in and uploads.

Setup, once per platform, by the owner:
- TikTok: create an app at developers.tiktok.com, add Login Kit + Content Posting API, register it as a
  **Desktop** app (only Desktop allows an http://localhost redirect) with redirect URI TIKTOK_REDIRECT_URI,
  then paste the Client key + Client secret into LBRich. Unaudited apps can only post privately
  (SELF_ONLY) or send drafts to the TikTok inbox; public posting needs TikTok's audit.
- Meta: create a "Business" app at developers.facebook.com with Facebook Login for Business, add
  META_REDIRECT_URI as a valid OAuth redirect, then paste the App ID + App secret. One Meta app serves
  both Facebook Pages and Instagram professional accounts linked to those Pages.

App keys and per-account tokens stay in backend/secrets/ (0600).
"""

from __future__ import annotations

import hashlib
import json
import secrets as pysecrets
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

from app.config import BACKEND_DIR, settings

SECRETS = BACKEND_DIR / "secrets"
TOKENS = SECRETS / "social"  # one token file per LBRich channel
TIKTOK_APP = SECRETS / "tiktok_app.json"
META_APP = SECRETS / "meta_app.json"
TIKTOK_REDIRECT_URI = f"{settings.api_base_url}/api/tiktok/auth/callback"
META_REDIRECT_URI = f"{settings.api_base_url}/api/meta/auth/callback"

TIKTOK_API = "https://open.tiktokapis.com"
# Only what uploading needs, so a TikTok app with just Login Kit + Content Posting works. Follower counts need
# user.info.stats too: add it in the TikTok app and set LBRICH_TIKTOK_SCOPES to ask for it.
# Drafts (the inbox) need only video.upload; "Post now" also needs video.publish (Direct Post on in the TikTok app):
# set LBRICH_TIKTOK_SCOPES=user.info.basic,video.upload,video.publish once the app has it.
TIKTOK_SCOPES = __import__("os").environ.get("LBRICH_TIKTOK_SCOPES", "user.info.basic,video.upload")
GRAPH_VERSION = "v24.0"
GRAPH = f"https://graph.facebook.com/{GRAPH_VERSION}"
GRAPH_VIDEO = f"https://graph-video.facebook.com/{GRAPH_VERSION}"
META_SCOPES = ",".join([
    "pages_show_list", "pages_read_engagement", "pages_manage_posts", "business_management",
    "instagram_basic", "instagram_content_publish",
])
IG_REELS_MAX_SEC = 15 * 60
TIMEOUT = 60

_pending: dict[str, dict[str, Any]] = {}  # oauth state -> {provider, channel_id, return_to, verifier}


class SocialError(RuntimeError):
    pass


class NotConnected(SocialError):
    pass


# ---------------- storage ----------------
def _write_private(path: Path, data: dict[str, Any]) -> None:
    SECRETS.mkdir(mode=0o700, exist_ok=True)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.write_text(json.dumps(data))
    path.chmod(0o600)


def _read(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text()) if path.exists() else None


def token_path(channel_id: str) -> Path:
    return TOKENS / f"{channel_id}.json"


def is_connected(channel_id: str) -> bool:
    tok = _read(token_path(channel_id))
    return bool(tok and (tok.get("provider") == "tiktok" or tok.get("page_id")))


def disconnect(channel_id: str) -> None:
    tok = _read(token_path(channel_id))
    if tok and tok.get("provider") == "tiktok":
        app = _read(TIKTOK_APP) or {}
        try:  # best effort
            requests.post(f"{TIKTOK_API}/v2/oauth/revoke/", data={"client_key": app.get("client_key"), "client_secret": app.get("client_secret"),
                                                                    "token": tok.get("access_token")}, timeout=10)
        except requests.RequestException:
            pass
    token_path(channel_id).unlink(missing_ok=True)


# ---------------- app keys ----------------
def provider_for(platform: str) -> str:
    return "tiktok" if platform == "tiktok" else "meta"


def save_app(provider: str, key: str, secret: str) -> None:
    key, secret = key.strip(), secret.strip()
    if not key or not secret:
        raise SocialError("Both fields are needed")
    if provider == "tiktok":
        _write_private(TIKTOK_APP, {"client_key": key, "client_secret": secret})
    else:
        if not key.isdigit():
            raise SocialError("The Meta App ID is a number — copy it from App settings → Basic")
        _write_private(META_APP, {"app_id": key, "app_secret": secret})


def app_status() -> dict[str, Any]:
    tt, meta = _read(TIKTOK_APP), _read(META_APP)
    return {
        "tiktok": {"configured": bool(tt), "key": (tt or {}).get("client_key", "")[:6], "redirect_uri": TIKTOK_REDIRECT_URI},
        "meta": {"configured": bool(meta), "key": (meta or {}).get("app_id", ""), "redirect_uri": META_REDIRECT_URI},
    }


def _app(provider: str) -> dict[str, Any]:
    app = _read(TIKTOK_APP if provider == "tiktok" else META_APP)
    if not app:
        name = "TikTok" if provider == "tiktok" else "Meta (Facebook/Instagram)"
        raise NotConnected(f"The {name} app isn't set up yet — add its keys in the brand's {name.split(' ')[0]} tab")
    return app


# ---------------- sign-in ----------------
def start_auth(platform: str, channel_id: str, return_to: str) -> str:
    provider = provider_for(platform)
    app = _app(provider)
    state = pysecrets.token_urlsafe(24)
    entry: dict[str, Any] = {"provider": provider, "platform": platform, "channel_id": channel_id, "return_to": return_to}
    if provider == "tiktok":
        verifier = pysecrets.token_urlsafe(48)
        entry["verifier"] = verifier
        # TikTok's desktop PKCE expects the SHA-256 of the verifier as hex (not base64url like RFC 7636).
        challenge = hashlib.sha256(verifier.encode()).hexdigest()
        url = "https://www.tiktok.com/v2/auth/authorize/?" + urlencode({
            "client_key": app["client_key"], "scope": TIKTOK_SCOPES, "response_type": "code",
            "redirect_uri": TIKTOK_REDIRECT_URI, "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        })
    else:
        url = f"https://www.facebook.com/{GRAPH_VERSION}/dialog/oauth?" + urlencode({
            "client_id": app["app_id"], "redirect_uri": META_REDIRECT_URI, "state": state, "scope": META_SCOPES, "response_type": "code",
        })
    _pending[state] = entry
    return url


def return_to_for(state: str, forget: bool = True) -> str:
    """Where a sign-in started, so a failed sign-in can send the user back there."""
    entry = _pending.pop(state, None) if forget else _pending.get(state)
    return entry["return_to"] if entry else "/channels"


def finish_auth(state: str, code: str) -> dict[str, Any]:
    entry = _pending.pop(state, None)
    if not entry:
        raise SocialError("This sign-in link expired — click Sign in again")
    if entry["provider"] == "tiktok":
        app = _app("tiktok")
        r = requests.post(f"{TIKTOK_API}/v2/oauth/token/", data={
            "client_key": app["client_key"], "client_secret": app["client_secret"], "code": code, "grant_type": "authorization_code",
            "redirect_uri": TIKTOK_REDIRECT_URI, "code_verifier": entry["verifier"],
        }, timeout=TIMEOUT)
        tok = _tiktok_json(r)
        _save_tiktok_token(entry["channel_id"], tok)
    else:
        app = _app("meta")
        short = _graph_json(requests.get(f"{GRAPH}/oauth/access_token", params={
            "client_id": app["app_id"], "client_secret": app["app_secret"], "redirect_uri": META_REDIRECT_URI, "code": code}, timeout=TIMEOUT))
        long = _graph_json(requests.get(f"{GRAPH}/oauth/access_token", params={
            "grant_type": "fb_exchange_token", "client_id": app["app_id"], "client_secret": app["app_secret"],
            "fb_exchange_token": short["access_token"]}, timeout=TIMEOUT))
        pages = meta_pages(long["access_token"])
        data: dict[str, Any] = {"provider": "meta", "platform": entry["platform"], "user_token": long["access_token"], "pages": pages}
        usable = [p for p in pages if entry["platform"] == "facebook" or p.get("instagram")]
        if len(usable) == 1:  # only one choice: pick it
            data.update(_page_fields(usable[0]))
        _write_private(token_path(entry["channel_id"]), data)
    return entry


# ---------------- TikTok ----------------
def _tiktok_json(r: requests.Response) -> dict[str, Any]:
    try:
        body = r.json()
    except ValueError as e:
        raise SocialError(f"TikTok answered {r.status_code}") from e
    err = body.get("error")
    if isinstance(err, dict) and err.get("code") not in (None, "ok"):
        raise SocialError(TIKTOK_HINTS.get(err["code"], f"TikTok: {err.get('message') or err['code']}"))
    if isinstance(err, str) and err:  # oauth endpoints
        raise SocialError(f"TikTok sign-in failed: {body.get('error_description') or err}")
    return body.get("data", body)


TIKTOK_HINTS = {
    "unaudited_client_can_only_post_to_private_accounts":
        "TikTok only lets unaudited apps post privately — choose “Only me” or “Send to TikTok drafts”, or apply for TikTok's audit.",
    "spam_risk_too_many_posts": "TikTok's daily posting limit for this account was reached. Try again tomorrow.",
    "spam_risk_user_banned_from_posting": "TikTok has blocked this account from posting via apps.",
    "reached_active_user_cap": "Your TikTok app hit its daily user cap. Try again tomorrow.",
    "scope_not_authorized": "TikTok sign-in is missing a permission — Sign out and sign in again, allowing everything.",
    "access_token_invalid": "TikTok sign-in expired — sign in again.",
}


def _save_tiktok_token(channel_id: str, tok: dict[str, Any]) -> None:
    now = time.time()
    _write_private(token_path(channel_id), {
        "provider": "tiktok", "open_id": tok.get("open_id"), "access_token": tok["access_token"],
        "refresh_token": tok.get("refresh_token"), "expires_at": now + int(tok.get("expires_in", 86400)) - 120,
        "refresh_expires_at": now + int(tok.get("refresh_expires_in", 0)), "scope": tok.get("scope", ""),
    })


def _tiktok_token(channel_id: str) -> str:
    tok = _read(token_path(channel_id))
    if not tok or tok.get("provider") != "tiktok":
        raise NotConnected("This TikTok account isn't signed in — sign in from the brand's TikTok tab")
    if time.time() < tok["expires_at"]:
        return tok["access_token"]
    app = _app("tiktok")
    r = requests.post(f"{TIKTOK_API}/v2/oauth/token/", data={
        "client_key": app["client_key"], "client_secret": app["client_secret"], "grant_type": "refresh_token",
        "refresh_token": tok.get("refresh_token")}, timeout=TIMEOUT)
    try:
        new = _tiktok_json(r)
    except SocialError as e:
        raise NotConnected(f"TikTok sign-in expired — sign in again ({e})") from e
    _save_tiktok_token(channel_id, new)
    return new["access_token"]


def _tt(channel_id: str, path: str, body: dict[str, Any] | None = None, method: str = "POST") -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {_tiktok_token(channel_id)}", "Content-Type": "application/json; charset=UTF-8"}
    r = requests.request(method, f"{TIKTOK_API}{path}", headers=headers, json=body, timeout=TIMEOUT)
    return _tiktok_json(r)


def tiktok_info(channel_id: str) -> dict[str, Any]:
    granted = (_read(token_path(channel_id)) or {}).get("scope", "")
    fields = "open_id,display_name,avatar_url"
    if "user.info.profile" in granted:
        fields += ",username"
    if "user.info.stats" in granted:  # follower and video counts only when the account allowed them
        fields += ",follower_count,video_count"
    u = _tt(channel_id, f"/v2/user/info/?fields={fields}", method="GET").get("user", {})
    return {"id": u.get("open_id"), "title": u.get("display_name") or u.get("username"), "thumbnail": u.get("avatar_url"),
            "subscribers": u.get("follower_count"), "videos": u.get("video_count")}


def tiktok_creator(channel_id: str) -> dict[str, Any]:
    """Privacy choices and the longest video this account may post (TikTok requires asking first)."""
    return _tt(channel_id, "/v2/post/publish/creator_info/query/", {})


def tiktok_upload(channel_id: str, file: Path, *, title: str, mode: str, privacy: str, allow_comment: bool = True,
                  on_progress: Callable[[float, str], None] | None = None) -> dict[str, Any]:
    """mode 'draft' sends the video to the TikTok inbox to finish in the app; 'direct' posts it with `privacy`."""
    size = file.stat().st_size
    chunk = size if size <= 64 * 1024 * 1024 else 10 * 1024 * 1024  # TikTok: 5–64 MB chunks, last one absorbs the rest
    count = max(1, size // chunk)
    source = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}
    if mode == "draft":
        init = _tt(channel_id, "/v2/post/publish/inbox/video/init/", {"source_info": source})
    else:
        post = {"title": title[:2200], "privacy_level": privacy, "disable_comment": not allow_comment, "disable_duet": False, "disable_stitch": False}
        init = _tt(channel_id, "/v2/post/publish/video/init/", {"post_info": post, "source_info": source})
    publish_id, upload_url = init["publish_id"], init["upload_url"]
    with file.open("rb") as f:
        for i in range(count):
            start = i * chunk
            end = size - 1 if i == count - 1 else start + chunk - 1
            f.seek(start)
            data = f.read(end - start + 1)
            for attempt in range(4):
                r = requests.put(upload_url, data=data, timeout=300, headers={
                    "Content-Type": "video/mp4", "Content-Length": str(len(data)), "Content-Range": f"bytes {start}-{end}/{size}"})
                if r.status_code in (200, 201, 206):
                    break
                if attempt == 3:
                    raise SocialError(f"TikTok refused part {i + 1}/{count} of the upload ({r.status_code})")
                time.sleep(2 ** attempt)
            if on_progress:
                on_progress((end + 1) / size, f"Uploading {(end + 1) / 1e6:,.0f}/{size / 1e6:,.0f} MB to TikTok")
    # Wait for TikTok to take it.
    for _ in range(90):  # up to ~15 minutes
        st = _tt(channel_id, "/v2/post/publish/status/fetch/", {"publish_id": publish_id})
        status = st.get("status")
        if status == "FAILED":
            raise SocialError(f"TikTok couldn't post the video ({st.get('fail_reason') or 'no reason given'})")
        if status in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
            ids = st.get("publicaly_available_post_id") or []
            return {"publish_id": publish_id, "status": status, "post_id": str(ids[0]) if ids else None}
        if on_progress:
            on_progress(1.0, "TikTok is processing the video")
        time.sleep(10)
    return {"publish_id": publish_id, "status": "PROCESSING", "post_id": None}


# ---------------- Meta (Facebook Pages + Instagram) ----------------
def _graph_json(r: requests.Response) -> dict[str, Any]:
    try:
        body = r.json()
    except ValueError as e:
        raise SocialError(f"Meta answered {r.status_code}") from e
    if "error" in body:
        e = body["error"]
        code = e.get("code")
        if code == 190:
            raise NotConnected("Facebook sign-in expired — sign in again from the brand window")
        if code in (10, 200) or "permission" in str(e.get("message", "")).lower():
            raise SocialError(f"Meta refused: {e.get('message')} — sign in again and allow every permission, or add the permission to your Meta app.")
        raise SocialError(f"Meta: {e.get('error_user_msg') or e.get('message') or e}")
    return body


def meta_pages(user_token: str) -> list[dict[str, Any]]:
    fields = "id,name,access_token,picture{url},fan_count,instagram_business_account{id,username,profile_picture_url,followers_count,media_count}"
    data = _graph_json(requests.get(f"{GRAPH}/me/accounts", params={"fields": fields, "limit": 100, "access_token": user_token}, timeout=TIMEOUT))
    out = []
    for p in data.get("data", []):
        ig = p.get("instagram_business_account")
        out.append({
            "id": p["id"], "name": p["name"], "access_token": p["access_token"], "picture": (p.get("picture") or {}).get("data", {}).get("url"),
            "fans": p.get("fan_count"),
            "instagram": {"id": ig["id"], "username": ig.get("username"), "picture": ig.get("profile_picture_url"),
                          "followers": ig.get("followers_count"), "media": ig.get("media_count")} if ig else None,
        })
    return out


def _page_fields(page: dict[str, Any]) -> dict[str, Any]:
    return {"page_id": page["id"], "page_token": page["access_token"], "page_name": page["name"],
            "ig_id": (page.get("instagram") or {}).get("id")}


def meta_choices(channel_id: str) -> dict[str, Any]:
    """Pages this sign-in can use (without tokens), and which one is picked."""
    tok = _read(token_path(channel_id)) or {}
    pages = [{k: v for k, v in p.items() if k != "access_token"} for p in tok.get("pages", [])]
    return {"pages": pages, "page_id": tok.get("page_id"), "needs_instagram": tok.get("platform") == "instagram"}


def meta_pick(channel_id: str, page_id: str) -> None:
    tok = _read(token_path(channel_id))
    if not tok or tok.get("provider") != "meta":
        raise NotConnected("Sign in with Facebook first")
    page = next((p for p in tok.get("pages", []) if p["id"] == page_id), None)
    if not page:
        raise SocialError("That Page isn't available to this sign-in")
    if tok.get("platform") == "instagram" and not page.get("instagram"):
        raise SocialError("That Page has no Instagram professional account linked — link one in Meta Business Suite first")
    tok.update(_page_fields(page))
    _write_private(token_path(channel_id), tok)


def _meta(channel_id: str) -> dict[str, Any]:
    tok = _read(token_path(channel_id))
    if not tok or tok.get("provider") != "meta":
        raise NotConnected("Not signed in with Facebook — sign in from the brand window")
    if not tok.get("page_id"):
        raise NotConnected("Pick which Facebook Page to use in the brand window")
    return tok


def meta_info(channel_id: str, platform: str) -> dict[str, Any]:
    tok = _meta(channel_id)
    if platform == "instagram":
        if not tok.get("ig_id"):
            raise SocialError("The chosen Page has no Instagram professional account linked")
        ig = _graph_json(requests.get(f"{GRAPH}/{tok['ig_id']}", params={
            "fields": "id,username,profile_picture_url,followers_count,media_count", "access_token": tok["page_token"]}, timeout=TIMEOUT))
        return {"id": ig["id"], "title": f"@{ig.get('username')}", "thumbnail": ig.get("profile_picture_url"),
                "subscribers": ig.get("followers_count"), "videos": ig.get("media_count")}
    p = _graph_json(requests.get(f"{GRAPH}/{tok['page_id']}", params={
        "fields": "id,name,picture{url},followers_count,fan_count", "access_token": tok["page_token"]}, timeout=TIMEOUT))
    return {"id": p["id"], "title": p["name"], "thumbnail": (p.get("picture") or {}).get("data", {}).get("url"),
            "subscribers": p.get("followers_count") or p.get("fan_count"), "videos": None}


def facebook_upload(channel_id: str, file: Path, *, title: str, description: str,
                    on_progress: Callable[[float, str], None] | None = None) -> dict[str, Any]:
    """Resumable Page video upload (start → transfer chunks → finish)."""
    tok = _meta(channel_id)
    page, token = tok["page_id"], tok["page_token"]
    size = file.stat().st_size
    s = _graph_json(requests.post(f"{GRAPH_VIDEO}/{page}/videos", data={"upload_phase": "start", "file_size": size, "access_token": token}, timeout=TIMEOUT))
    session, video_id = s["upload_session_id"], s["video_id"]
    start, end = int(s["start_offset"]), int(s["end_offset"])
    with file.open("rb") as f:
        while start < end:
            f.seek(start)
            chunk = f.read(end - start)
            for attempt in range(4):
                try:
                    r = _graph_json(requests.post(f"{GRAPH_VIDEO}/{page}/videos", data={
                        "upload_phase": "transfer", "upload_session_id": session, "start_offset": start, "access_token": token},
                        files={"video_file_chunk": ("chunk", chunk, "application/octet-stream")}, timeout=600))
                    break
                except (SocialError, requests.RequestException):
                    if attempt == 3:
                        raise
                    time.sleep(2 ** attempt)
            start, end = int(r["start_offset"]), int(r["end_offset"])
            if on_progress:
                on_progress(start / size, f"Uploading {start / 1e6:,.0f}/{size / 1e6:,.0f} MB to Facebook")
    _graph_json(requests.post(f"{GRAPH_VIDEO}/{page}/videos", data={
        "upload_phase": "finish", "upload_session_id": session, "title": title[:255], "description": description[:5000],
        "published": "true", "access_token": token}, timeout=TIMEOUT))
    return {"video_id": video_id, "url": f"https://www.facebook.com/{page}/videos/{video_id}"}


def instagram_upload(channel_id: str, file: Path, *, caption: str, duration_sec: float, share_to_feed: bool = True,
                     on_progress: Callable[[float, str], None] | None = None) -> dict[str, Any]:
    """Reels via a resumable container: create → send bytes to rupload.facebook.com → wait → publish."""
    if duration_sec > IG_REELS_MAX_SEC:
        raise SocialError(f"Instagram Reels can be at most 15 minutes — this video is {int(duration_sec // 60)} minutes. Post a short cut instead.")
    tok = _meta(channel_id)
    ig, token = tok.get("ig_id"), tok["page_token"]
    if not ig:
        raise SocialError("The chosen Page has no Instagram professional account linked")
    c = _graph_json(requests.post(f"{GRAPH}/{ig}/media", data={
        "media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200],
        "share_to_feed": "true" if share_to_feed else "false", "access_token": token}, timeout=TIMEOUT))
    container, uri = c["id"], c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{GRAPH_VERSION}/{c['id']}"
    size = file.stat().st_size
    if on_progress:
        on_progress(0.05, f"Uploading {size / 1e6:,.0f} MB to Instagram")
    with file.open("rb") as f:
        r = requests.post(uri, data=f, timeout=3600, headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)})
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code >= 300 or body.get("success") is False:
        raise SocialError(f"Instagram refused the upload ({body.get('debug_info', {}).get('message') or r.status_code})")
    for _ in range(90):  # up to ~15 minutes
        st = _graph_json(requests.get(f"{GRAPH}/{container}", params={"fields": "status_code,status", "access_token": token}, timeout=TIMEOUT))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise SocialError(f"Instagram couldn't process the video ({st.get('status') or st.get('status_code')})")
        if on_progress:
            on_progress(0.9, "Instagram is processing the video")
        time.sleep(10)
    else:
        raise SocialError("Instagram is still processing after 15 minutes — try publishing again later")
    m = _graph_json(requests.post(f"{GRAPH}/{ig}/media_publish", data={"creation_id": container, "access_token": token}, timeout=TIMEOUT))
    link = _graph_json(requests.get(f"{GRAPH}/{m['id']}", params={"fields": "permalink", "access_token": token}, timeout=TIMEOUT))
    return {"media_id": m["id"], "url": link.get("permalink")}


def channel_info(channel_id: str, platform: str) -> dict[str, Any]:
    """Same shape as youtube.channel_info, for the channel sync."""
    out: dict[str, Any] = {"connected": False, "channel": None}
    tok = _read(token_path(channel_id))
    if not tok:
        return out
    if tok.get("provider") == "meta" and not tok.get("page_id"):
        out["error"] = "Signed in — now pick which Facebook Page to use."
        return out
    try:
        out["channel"] = tiktok_info(channel_id) if platform == "tiktok" else meta_info(channel_id, platform)
        out["connected"] = True
    except NotConnected as e:
        out["error"] = str(e)
    except (SocialError, requests.RequestException) as e:
        out["connected"] = True
        out["error"] = str(e)
    return out
