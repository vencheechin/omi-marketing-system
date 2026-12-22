"""Offline demo: loads sample_data/sample_posts.json (illustrative, not real posts)."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..models import Post


def collect_sample(path: Path) -> list[Post]:
    rows = json.loads(path.read_text())
    now = datetime.now(timezone.utc)
    posts = []
    for r in rows:
        r = dict(r)
        r["published_at"] = (now - timedelta(hours=r.pop("hours_ago"))).isoformat()
        posts.append(Post.from_dict(r))
    return posts
