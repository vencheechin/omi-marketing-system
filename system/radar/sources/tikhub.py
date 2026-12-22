"""Xiaohongshu (RED), Douyin and Weibo through TikHub (https://tikhub.io), a paid API for Chinese platforms.

Endpoint paths are set in config.yaml because the vendor versions them; check their docs and
update the path if a call returns 404. Alternatives with similar data: 新榜 / 千瓜 (Xiaohongshu),
蝉妈妈 / 飞瓜 (Douyin) — those are dashboards first, with API access on enterprise plans.
"""
import json
import logging
import os
from pathlib import Path

import requests

from ..models import Post
from ._util import pick, num, when

log = logging.getLogger(__name__)
BASE = "https://api.tikhub.io"


def _items(data):
    # Responses nest the list differently per endpoint; find the first list of dicts.
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data
    if isinstance(data, dict):
        for v in data.values():
            found = _items(v)
            if found:
                return found
    return []


def _map(platform, it, bucket, kw) -> Post:
    if platform == "xiaohongshu":
        n = it.get("note") or it.get("note_card") or it
        nid = pick(n, "id", "note_id", default="")
        return Post(platform, str(nid), f"https://www.xiaohongshu.com/explore/{nid}", bucket, kw,
                    (pick(n, "title", "display_title", default="") + "\n" + pick(n, "desc", default="")).strip(),
                    pick(n, "user.nickname", "user.nick_name", default="?"), num(pick(n, "user.fans")),
                    when(pick(n, "timestamp", "time")),
                    likes=num(pick(n, "liked_count", "interact_info.liked_count")),
                    comments=num(pick(n, "comments_count", "interact_info.comment_count")),
                    shares=num(pick(n, "shared_count", "interact_info.share_count")),
                    saves=num(pick(n, "collected_count", "interact_info.collected_count")),
                    thumbnail=pick(n, "images_list.0.url", "cover.url", default=""),
                    media_type="video" if pick(n, "type") == "video" else "carousel")
    if platform == "douyin":
        a = it.get("aweme_info") or it
        aid = pick(a, "aweme_id", default="")
        st = a.get("statistics", {})
        return Post(platform, str(aid), f"https://www.douyin.com/video/{aid}", bucket, kw, pick(a, "desc", default=""),
                    pick(a, "author.nickname", default="?"), num(pick(a, "author.follower_count")),
                    when(pick(a, "create_time")), likes=num(st.get("digg_count")), comments=num(st.get("comment_count")),
                    shares=num(st.get("share_count")), saves=num(st.get("collect_count")), views=num(st.get("play_count")),
                    thumbnail=pick(a, "video.cover.url_list.0", default=""))
    # weibo
    m = it.get("mblog") or it
    return Post(platform, str(pick(m, "id", "mid", default="")), f"https://m.weibo.cn/detail/{pick(m, 'id', default='')}",
                bucket, kw, pick(m, "text_raw", "text", default=""), pick(m, "user.screen_name", default="?"),
                num(pick(m, "user.followers_count")), when(pick(m, "created_at")),
                likes=num(pick(m, "attitudes_count")), comments=num(pick(m, "comments_count")),
                shares=num(pick(m, "reposts_count")))


def collect_tikhub(platform: str, cfg: dict, bucket: str, keywords: list[str], raw_dir: Path) -> list[Post]:
    headers = {"Authorization": f"Bearer {os.environ['TIKHUB_TOKEN']}"}
    posts = []
    for kw in keywords:
        try:
            r = requests.get(BASE + cfg["endpoint"], headers=headers, timeout=120,
                             params={"keyword": kw, "sort": "popularity_descending" if platform == "xiaohongshu" else None})
            r.raise_for_status()
            items = _items(r.json().get("data"))[: cfg.get("per_keyword", 20)]
        except Exception as e:
            log.warning("%s %s failed: %s", platform, kw, e)
            continue
        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / f"{platform}_{bucket}_{kw}.json").write_text(json.dumps(items[:3], ensure_ascii=False, indent=1))
        posts += [_map(platform, it, bucket, kw) for it in items]
    return posts
