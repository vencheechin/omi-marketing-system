"""Official Meta Graph API connection (Instagram + Facebook business accounts).

Reads, with one access token (env META_ACCESS_TOKEN):
  * OMI's own Instagram business accounts and Facebook Pages: recent live posts with likes and comments,
    plus insights (reach, saves, shares, views) where Meta allows them.
  * PK targets' public Instagram business accounts, through Business Discovery: their latest posts,
    likes and comments. No login of theirs is needed.

The token belongs to a Meta app that OMI's IT creates (a System User token from Meta Business Settings is
best: it does not expire). Permissions: instagram_basic, instagram_manage_insights, pages_show_list,
pages_read_engagement, business_management.

    python -m radar.meta discover     # lists the Pages and Instagram accounts the token can read,
                                      # with the ids to paste into config.yaml under meta.accounts
"""
from __future__ import annotations

import base64
import io
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

import requests

log = logging.getLogger(__name__)

IG_FIELDS = "id,caption,media_type,media_url,thumbnail_url,permalink,timestamp,like_count,comments_count"
BD_MEDIA = "id,caption,media_type,media_url,permalink,timestamp,like_count,comments_count"
FB_FIELDS = ("id,message,created_time,permalink_url,full_picture,"
             "reactions.summary(total_count).limit(0),comments.summary(total_count).limit(0),shares")
# Instagram media insights. Meta changes these names from time to time; unknown ones are skipped.
IG_INSIGHTS = ["reach", "saved", "shares", "views", "total_interactions"]


class Meta:
    def __init__(self, cfg: dict, token: str | None = None, session: requests.Session | None = None):
        self.cfg = cfg.get("meta", {})
        self.base = f"https://graph.facebook.com/{self.cfg.get('api_version', 'v24.0')}"
        self.token = token or os.environ.get("META_ACCESS_TOKEN", "")
        self.http = session or requests.Session()
        self.days = self.cfg.get("lookback_days", 35)

    @property
    def ready(self) -> bool:
        return bool(self.token) and self.cfg.get("enabled", False)

    def get(self, path: str, **params) -> dict:
        r = self.http.get(f"{self.base}/{path}", params={**params, "access_token": self.token}, timeout=30)
        body = r.json() if r.content else {}
        if r.status_code != 200 or "error" in body:
            err = body.get("error", {})
            raise RuntimeError(f"Meta API {path}: {err.get('message', r.status_code)} (code {err.get('code')})")
        return body

    def _pages(self, path: str, limit: int, **params) -> list[dict]:
        out, body = [], self.get(path, limit=min(limit, 50), **params)
        while True:
            out += body.get("data", [])
            nxt = body.get("paging", {}).get("next")
            if len(out) >= limit or not nxt:
                return out[:limit]
            r = self.http.get(nxt, timeout=30)
            body = r.json()

    # --- OMI's own accounts ------------------------------------------------------------------
    def ig_posts(self, acc: dict) -> list[dict]:
        since = datetime.now(timezone.utc) - timedelta(days=self.days)
        out = []
        for m in self._pages(f"{acc['ig_user_id']}/media", 60, fields=IG_FIELDS):
            ts = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            if ts < since:
                break
            p = {"brand": acc["brand"], "platform": "instagram", "id": m["id"], "url": m.get("permalink", ""),
                 "caption": m.get("caption", ""), "time": m["timestamp"], "media_type": m.get("media_type", ""),
                 "image_url": m.get("thumbnail_url") or m.get("media_url") if m.get("media_type") == "VIDEO"
                 else m.get("media_url"),
                 "likes": m.get("like_count", 0), "comments": m.get("comments_count", 0)}
            p.update(self._insights(m["id"]))
            out.append(p)
        return out

    def _insights(self, media_id: str) -> dict:
        got = {}
        for metric in IG_INSIGHTS:  # one at a time: an unsupported metric fails the whole request
            try:
                d = self.get(f"{media_id}/insights", metric=metric)["data"]
                got[metric] = d[0]["values"][0]["value"] if d else None
            except Exception:
                continue
        return got

    def fb_posts(self, acc: dict) -> list[dict]:
        since = int((datetime.now(timezone.utc) - timedelta(days=self.days)).timestamp())
        out = []
        for m in self._pages(f"{acc['fb_page_id']}/posts", 60, fields=FB_FIELDS, since=since):
            out.append({"brand": acc["brand"], "platform": "facebook", "id": m["id"], "url": m.get("permalink_url", ""),
                        "caption": m.get("message", ""), "time": m["created_time"], "media_type": "",
                        "image_url": m.get("full_picture"),
                        "likes": m.get("reactions", {}).get("summary", {}).get("total_count", 0),
                        "comments": m.get("comments", {}).get("summary", {}).get("total_count", 0),
                        "shares": m.get("shares", {}).get("count", 0)})
        return out

    def own_posts(self) -> list[dict]:
        posts = []
        for acc in self.cfg.get("accounts", []):
            for kind, fn in (("ig_user_id", self.ig_posts), ("fb_page_id", self.fb_posts)):
                if acc.get(kind):
                    try:
                        got = fn(acc)
                        log.info("Meta %s %s: %d posts", acc["brand"], kind, len(got))
                        posts += got
                    except Exception as e:
                        log.warning("Meta %s %s failed: %s", acc["brand"], kind, e)
        return sorted(posts, key=lambda p: p["time"], reverse=True)

    # --- PK targets, via Business Discovery ----------------------------------------------------
    def discover(self, username: str, n: int = 6) -> dict | None:
        """Public profile + latest posts of another Instagram business/creator account."""
        via = self.cfg.get("discovery_ig_user_id") or next(
            (a["ig_user_id"] for a in self.cfg.get("accounts", []) if a.get("ig_user_id")), None)
        if not via:
            return None
        u = username.lstrip("@").strip()
        f = (f"business_discovery.username({u}){{username,name,followers_count,media_count,"
             f"media.limit({n}){{{BD_MEDIA}}}}}")
        bd = self.get(via, fields=f)["business_discovery"]
        return {"username": bd.get("username", u), "name": bd.get("name", ""), "followers": bd.get("followers_count"),
                "posts": [{"id": m["id"], "url": m.get("permalink", ""), "caption": m.get("caption", ""),
                           "time": m["timestamp"], "media_type": m.get("media_type", ""),
                           "image_url": m.get("media_url") if m.get("media_type") != "VIDEO" else None,
                           "likes": m.get("like_count"), "comments": m.get("comments_count")}
                          for m in bd.get("media", {}).get("data", [])]}


def thumbnail(url: str | None, http: requests.Session | None = None, width: int = 480) -> str | None:
    """Download a post image and return a small JPEG data URI the page can show
    (the web app cannot load images from other sites)."""
    if not url:
        return None
    try:
        from PIL import Image
        r = (http or requests).get(url, timeout=30)
        r.raise_for_status()
        im = Image.open(io.BytesIO(r.content)).convert("RGB")
        im.thumbnail((width, width * 2))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=72, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception as e:
        log.warning("thumbnail failed for %s: %s", url[:60], e)
        return None


def _discover_cli():
    m = Meta({"meta": {"enabled": True}})
    if not m.token:
        sys.exit("Set META_ACCESS_TOKEN first.")
    pages = m._pages("me/accounts", 100, fields="id,name,instagram_business_account{id,username}")
    print("Paste the ones OMI wants into config.yaml under meta.accounts:\n")
    for p in pages:
        ig = p.get("instagram_business_account") or {}
        print(f"  - {{brand: \"{p['name']}\", fb_page_id: \"{p['id']}\", ig_user_id: \"{ig.get('id', '')}\"}}"
              f"   # Instagram @{ig.get('username', 'not linked')}")


if __name__ == "__main__" and sys.argv[1:] == ["discover"]:
    _discover_cli()
