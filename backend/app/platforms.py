"""Supported platforms. Upload support is per platform; every platform can hold channels
for planning, and content can always be downloaded for manual posting."""

PLATFORMS: dict[str, dict] = {
    "youtube": {"name": "YouTube", "aspect": "16:9", "upload": True, "max_title": 100,
                "note": "Uploads via the official YouTube Data API."},
    "youtube_shorts": {"name": "YouTube Shorts", "aspect": "9:16", "upload": True, "max_title": 100,
                       "note": "Same YouTube API — vertical videos under 3 minutes become Shorts.", "auth_as": "youtube"},
    "tiktok": {"name": "TikTok", "aspect": "9:16", "upload": True, "max_title": 2200,
               "note": "Posts via TikTok's Content Posting API. Until your TikTok app passes TikTok's audit, posts are private (“Only me”) or go to your TikTok drafts."},
    "instagram": {"name": "Instagram Reels", "aspect": "9:16", "upload": True, "max_title": 2200, "auth_as": "meta",
                  "note": "Posts Reels (up to 15 min) to an Instagram professional account linked to a Facebook Page, via your Meta app."},
    "facebook": {"name": "Facebook", "aspect": "16:9", "upload": True, "max_title": 255, "auth_as": "meta",
                 "note": "Posts videos to a Facebook Page you manage, via your Meta app."},
}


def auth_platform(platform: str) -> str:
    return PLATFORMS.get(platform, {}).get("auth_as", platform)
