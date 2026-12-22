"""One shape for every post, whatever platform it came from."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone


@dataclass
class Post:
    platform: str            # tiktok | instagram | facebook | youtube | xiaohongshu | douyin | weibo
    post_id: str
    url: str
    bucket: str              # japanese | other | unsorted (location searches; the analyst sorts it)
    keyword: str             # the hashtag/keyword that found it
    caption: str
    creator: str
    followers: int
    published_at: datetime
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    views: int = 0
    thumbnail: str = ""
    media_type: str = "video"   # video | image | carousel
    region: str = "world"       # key from config `regions`
    # filled by scoring
    engagement: float = 0.0
    score: float = 0.0
    signals: dict = field(default_factory=dict)
    # filled by the analyst
    analysis: dict | None = None

    @property
    def hours_live(self) -> float:
        delta = datetime.now(timezone.utc) - self.published_at
        return max(delta.total_seconds() / 3600, 1.0)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["published_at"] = self.published_at.isoformat()
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Post":
        d = dict(d)
        d["published_at"] = datetime.fromisoformat(d["published_at"])
        return cls(**d)
