"""YouTube Shorts via the official YouTube Data API v3 (free quota, key from Google Cloud console)."""
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from ..models import Post
from ._util import num, when

log = logging.getLogger(__name__)
BASE = "https://www.googleapis.com/youtube/v3"


def collect_youtube(platform: str, cfg: dict, bucket: str, keywords: list[str], raw_dir: Path,
                    lookback_days: int = 10) -> list[Post]:
    key = os.environ["YOUTUBE_API_KEY"]
    since = (datetime.now(timezone.utc) - timedelta(days=lookback_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    posts = []
    for kw in keywords:
        try:
            s = requests.get(f"{BASE}/search", params={
                "key": key, "q": f"{kw} #shorts", "part": "id", "type": "video", "videoDuration": "short",
                "order": "viewCount", "publishedAfter": since, "maxResults": cfg.get("per_keyword", 25)}, timeout=60).json()
            ids = [i["id"]["videoId"] for i in s.get("items", [])]
            if not ids:
                continue
            v = requests.get(f"{BASE}/videos", params={"key": key, "id": ",".join(ids),
                                                       "part": "snippet,statistics"}, timeout=60).json()
            chan_ids = list({i["snippet"]["channelId"] for i in v.get("items", [])})
            c = requests.get(f"{BASE}/channels", params={"key": key, "id": ",".join(chan_ids),
                                                         "part": "statistics"}, timeout=60).json()
            subs = {i["id"]: num(i["statistics"].get("subscriberCount")) for i in c.get("items", [])}
        except Exception as e:
            log.warning("youtube %s failed: %s", kw, e)
            continue
        for i in v.get("items", []):
            sn, st = i["snippet"], i["statistics"]
            posts.append(Post("youtube", i["id"], f"https://www.youtube.com/shorts/{i['id']}", bucket, kw,
                              sn.get("title", "") + "\n" + sn.get("description", "")[:300], sn.get("channelTitle", "?"),
                              subs.get(sn["channelId"], 0), when(sn.get("publishedAt")),
                              likes=num(st.get("likeCount")), comments=num(st.get("commentCount")),
                              views=num(st.get("viewCount")),
                              thumbnail=sn.get("thumbnails", {}).get("high", {}).get("url", "")))
    return posts
