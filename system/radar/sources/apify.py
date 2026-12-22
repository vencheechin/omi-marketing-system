"""TikTok, Instagram and Facebook through Apify actors (https://apify.com/store).

Each actor is run synchronously and returns its dataset. Field names differ per actor, so the
mappers try several known names. On the first real run, open one raw item (saved to
output/raw/) and adjust a mapper if a metric comes back as 0.
"""
import json
import logging
import os
from pathlib import Path

import requests

from ..models import Post
from ._util import pick, num, when

log = logging.getLogger(__name__)
API = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"


def _run(actor: str, payload: dict) -> list[dict]:
    token = os.environ["APIFY_TOKEN"]
    r = requests.post(API.format(actor=actor), params={"token": token}, json=payload, timeout=600)
    r.raise_for_status()
    return r.json()


def _inputs(platform: str, cfg: dict, keywords: list[str]) -> list[tuple[str, dict]]:
    if platform == "tiktok":
        return [(k, {"hashtags": [k], "resultsPerPage": cfg.get("per_keyword", 30),
                     "shouldDownloadVideos": False, "shouldDownloadCovers": False}) for k in keywords]
    if platform == "instagram":
        return [(k, {"hashtags": [k], "resultsLimit": cfg.get("per_keyword", 30)}) for k in keywords]
    if platform == "facebook":
        pages = cfg.get("pages") or []
        return [("page", {"startUrls": [{"url": u} for u in pages],
                          "resultsLimit": cfg.get("per_page", 20)})] if pages else []
    return []


def _map(platform: str, it: dict, bucket: str, keyword: str) -> Post | None:
    if platform == "tiktok":
        return Post(platform, str(pick(it, "id", default="")), pick(it, "webVideoUrl", default=""), bucket, keyword,
                    pick(it, "text", default=""), pick(it, "authorMeta.name", default="?"),
                    num(pick(it, "authorMeta.fans")), when(pick(it, "createTimeISO", "createTime")),
                    likes=num(pick(it, "diggCount")), comments=num(pick(it, "commentCount")),
                    shares=num(pick(it, "shareCount")), saves=num(pick(it, "collectCount")),
                    views=num(pick(it, "playCount")), thumbnail=pick(it, "videoMeta.coverUrl", default=""))
    if platform == "instagram":
        return Post(platform, str(pick(it, "id", "shortCode", default="")), pick(it, "url", default=""), bucket, keyword,
                    pick(it, "caption", default=""), pick(it, "ownerUsername", default="?"),
                    num(pick(it, "ownerFollowersCount", "owner.followersCount")),  # often missing on hashtag scrapes
                    when(pick(it, "timestamp")),
                    likes=num(pick(it, "likesCount")), comments=num(pick(it, "commentsCount")),
                    views=num(pick(it, "videoPlayCount", "videoViewCount")),
                    thumbnail=pick(it, "displayUrl", default=""),
                    media_type={"Video": "video", "Sidecar": "carousel"}.get(pick(it, "type", default=""), "image"))
    if platform == "facebook":
        return Post(platform, str(pick(it, "postId", "id", default="")), pick(it, "url", "topLevelUrl", default=""),
                    bucket, keyword, pick(it, "text", default=""), pick(it, "pageName", "user.name", default="?"),
                    num(pick(it, "pageFollowers")), when(pick(it, "time", "timestamp")),
                    likes=num(pick(it, "likes", "reactionsCount")), comments=num(pick(it, "comments", "commentsCount")),
                    shares=num(pick(it, "shares", "sharesCount")), views=num(pick(it, "viewsCount")),
                    thumbnail=pick(it, "media.0.thumbnail", "media.0.photo_image.uri", default=""))
    return None


def collect_apify(platform: str, cfg: dict, bucket: str, keywords: list[str], raw_dir: Path) -> list[Post]:
    posts = []
    for keyword, payload in _inputs(platform, cfg, keywords):
        try:
            items = _run(cfg["actor"], payload)
        except Exception as e:  # one failing hashtag must not kill the weekly run
            log.warning("%s %s failed: %s", platform, keyword, e)
            continue
        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / f"{platform}_{bucket}_{keyword}.json").write_text(json.dumps(items[:3], ensure_ascii=False, indent=1))
        posts += [p for it in items if (p := _map(platform, it, bucket, keyword))]
    return posts
