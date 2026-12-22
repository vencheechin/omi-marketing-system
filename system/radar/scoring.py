"""Turns raw posts into a ranked shortlist.

The question is not "what is popular" but "what is worth copying". Four signals, each ranked as a
percentile *within its platform* so a 20k-like Xiaohongshu note can compete with a 2M-view TikTok:

  velocity         engagement per hour live            -> is it taking off right now?
  outlier          views / creator followers           -> did the idea travel past the creator's own fans?
                                                          High outlier on a small account = the FORMAT did the work,
                                                          which is exactly what we can copy. A celebrity's big
                                                          numbers are fame, not a format.
  engagement_rate  engagement / followers
  intent           (saves + shares) / engagement       -> people want to try it or send it to a friend:
                                                          the strongest signal for a product idea.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from .models import Post


def engagement(p: Post) -> float:
    return p.likes + 3 * p.comments + 4 * p.shares + 4 * p.saves


def _pct(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    for r, i in enumerate(order):
        ranks[i] = r / max(len(values) - 1, 1)
    return ranks


def score(posts: list[Post], cfg: dict) -> list[Post]:
    s = cfg["scoring"]
    w = s["weights"]
    cutoff = datetime.now(timezone.utc) - timedelta(days=s["lookback_days"])

    # de-duplicate (the same post is often found by several hashtags)
    seen, fresh = set(), []
    for p in posts:
        k = (p.platform, p.post_id)
        if k in seen or p.published_at < cutoff:
            continue
        seen.add(k)
        p.engagement = engagement(p)
        floor = cfg.get("regions", {}).get(p.region, {}).get("min_engagement", s["min_engagement"])
        if p.engagement >= floor:
            fresh.append(p)

    # rank within each region + platform; groups with too few posts this week are pooled per region
    counts = defaultdict(int)
    for p in fresh:
        counts[(p.region, p.platform)] += 1
    by_platform = defaultdict(list)
    for p in fresh:
        by_platform[(p.region, p.platform) if counts[(p.region, p.platform)] >= 8 else (p.region, "_pooled")].append(p)

    for plist in by_platform.values():
        raw = {
            "velocity": [p.engagement / p.hours_live for p in plist],
            # unknown followers -> neutral middle value, not a penalty
            "outlier": [(p.views or p.engagement * 10) / p.followers if p.followers else None for p in plist],
            "engagement_rate": [p.engagement / p.followers if p.followers else None for p in plist],
            "intent": [(4 * p.shares + 4 * p.saves) / p.engagement for p in plist],
        }
        for name, vals in raw.items():
            known = [v for v in vals if v is not None]
            med = sorted(known)[len(known) // 2] if known else 0
            ranks = _pct([v if v is not None else med for v in vals])
            for p, r, v in zip(plist, ranks, vals):
                p.signals[name] = round(r, 3)
                p.signals[name + "_raw"] = None if v is None else round(v, 2)
        for p in plist:
            p.score = round(100 * sum(w[k] * p.signals[k] for k in w), 1)

    return sorted(fresh, key=lambda p: p.score, reverse=True)


def shortlist(ranked: list[Post], cfg: dict) -> dict[str, list[Post]]:
    """Top N per region (all cuisines; location posts are sorted into buckets by the analyst)."""
    n = cfg["scoring"]["per_region_to_analyse"]
    out = defaultdict(list)
    for p in ranked:
        if len(out[p.region]) < n:
            out[p.region].append(p)
    return dict(out)


def rising_keywords(posts: list[Post], last_week: dict[str, float]) -> list[dict]:
    """Keyword momentum: total engagement this week vs last week (from history)."""
    now = defaultdict(float)
    count = defaultdict(int)
    bucket = {}
    for p in posts:
        now[p.keyword] += p.engagement
        count[p.keyword] += 1
        bucket[p.keyword] = p.bucket
    rows = []
    for k, v in now.items():
        prev = last_week.get(k)
        growth = None if not prev else round(100 * (v - prev) / prev)
        rows.append({"keyword": k, "bucket": bucket[k], "engagement": int(v), "posts": count[k], "growth_pct": growth})
    return sorted(rows, key=lambda r: (r["growth_pct"] is None, -(r["growth_pct"] or 0), -r["engagement"]))
