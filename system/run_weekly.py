#!/usr/bin/env python3
"""OMI Marketing System — weekly run.

    python run_weekly.py              # live: collect every region from every enabled source, analyse, send
    python run_weekly.py --demo       # offline demo on sample_data/ (no keys needed, nothing sent)
    python run_weekly.py --no-send    # live run, but only write output/ files

Modules: Trends (per region) and PK targets (radar/pk_watch.py). Both land in one digest.
"""
import argparse
import json
import logging
import os
from pathlib import Path

import yaml

from radar.history import History
from radar.scoring import score, shortlist, rising_keywords
from radar.digest import render
from radar.deliver import deliver
from radar.sources import PROVIDERS, collect_sample

ROOT = Path(__file__).parent
log = logging.getLogger("radar")
NEEDS = {"apify": "APIFY_TOKEN", "youtube_data_api": "YOUTUBE_API_KEY", "tikhub": "TIKHUB_TOKEN"}
CHINESE_PLATFORMS = ("xiaohongshu", "douyin", "weibo")


def searches(cfg, rkey, r, platform):
    """(bucket, keywords) groups for one region on one platform."""
    langs_ok = ["zh"] if platform in CHINESE_PLATFORMS else ["en", "ms", "ja"]
    groups = []
    for bkey, b in cfg["buckets"].items():  # cuisine keywords: bucket is known
        kws = [k for l in r.get("use_bucket_languages", []) if l in langs_ok for k in b["keywords"].get(l, [])]
        if kws:
            groups.append((bkey, kws))
    tags = [k for l, ks in r.get("location_tags", {}).items() if l in langs_ok for k in ks]
    if tags:  # location searches: the analyst sorts each post into a bucket
        groups.append(("unsorted", tags))
    return groups


def collect(cfg):
    posts = []
    for rkey, r in cfg["regions"].items():
        for platform in r["platforms"]:
            scfg = cfg["sources"].get(platform, {})
            if not scfg.get("enabled"):
                continue
            if not os.environ.get(NEEDS[scfg["provider"]]):
                log.warning("%s skipped: set %s to turn it on", platform, NEEDS[scfg["provider"]])
                continue
            for bucket, kws in searches(cfg, rkey, r, platform):
                found = PROVIDERS[scfg["provider"]](platform, scfg, bucket, kws, ROOT / "output" / "raw")
                for p in found:
                    p.region = rkey
                log.info("%s/%s/%s: %d posts", rkey, platform, bucket, len(found))
                posts += found
    return posts


PRIVATE_METRICS = ("reach", "saved", "shares", "views", "total_interactions")


def social(cfg, demo):
    """OMI's own live Instagram / Facebook posts, checked against Branding Direction 2.0,
    plus PK targets' latest Instagram posts (Business Discovery)."""
    from radar.meta import Meta, thumbnail
    m = Meta(cfg)
    if demo or not m.ready:
        if not demo:
            log.warning("Meta not connected: set META_ACCESS_TOKEN and meta.enabled in config.yaml")
        return {"connected": False}, {}
    posts = m.own_posts()
    for p in posts:
        p["thumb"] = thumbnail(p.pop("image_url", None), m.http)
    if os.environ.get("ANTHROPIC_API_KEY"):
        from radar.brand_check import BrandChecker
        BrandChecker(cfg).check_all(posts)
    if not cfg["meta"].get("public_metrics", False):  # the page is public: keep only what Instagram shows anyone
        for p in posts:
            for k in PRIVATE_METRICS:
                if k != "shares" or p["platform"] == "instagram":
                    p.pop(k, None)
    pk_ig = {}
    for sel in cfg.get("pk_selections") or []:
        h = (sel.get("instagram") or "").strip()
        if not h or sel["brand"] in pk_ig:
            continue
        try:
            d = m.discover(h)
            if d:
                for q in d["posts"]:
                    q["thumb"] = thumbnail(q.pop("image_url", None), m.http)
                pk_ig[sel["brand"]] = {**d, "scope": sel.get("scope", ""), "subbrand": sel["subbrand"]}
        except Exception as e:
            log.warning("Business Discovery @%s failed: %s", h, e)
    accounts = [a["brand"] for a in cfg["meta"].get("accounts", [])]
    return {"connected": True, "updated": str(__import__("datetime").date.today()), "accounts": accounts,
            "posts": posts}, pk_ig


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--no-send", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    out = ROOT / "output"
    out.mkdir(exist_ok=True)

    posts = collect_sample(ROOT / "sample_data" / "sample_posts.json") if args.demo else collect(cfg)
    hist = History(out / ("demo.sqlite" if args.demo else "history.sqlite"))
    ranked = [p for p in score(posts, cfg) if not hist.already_featured(p)]
    last_week = hist.last_week_keywords()
    picks = shortlist(ranked, cfg)

    if args.demo:  # sample posts ship with pre-written analyses + briefs
        briefs = json.loads((ROOT / "sample_data" / "sample_brief.json").read_text())
        pk = json.loads((ROOT / "sample_data" / "sample_pk.json").read_text())
    else:
        from radar.analyst import Analyst
        from radar.pk_watch import PKWatch
        analyst = Analyst(cfg)
        analyst.analyse_all([p for ps in picks.values() for p in ps])
    for p in (p for ps in picks.values() for p in ps):
        if p.analysis and p.bucket == "unsorted":
            p.bucket = p.analysis.get("bucket", "other")

    regions = {}
    for rkey, r in cfg["regions"].items():
        members = [rkey] + r.get("includes", [])
        rposts = sorted([p for m in members for p in picks.get(m, [])], key=lambda p: p.score, reverse=True)
        rising = rising_keywords([p for p in ranked if p.region in members], last_week)
        brief = briefs.get(rkey) if args.demo else analyst.brief(rposts, rising, r["label"])
        regions[rkey] = {"posts": rposts, "rising": rising, "brief": brief}
    if not args.demo:
        pk = PKWatch(cfg, hist).run()

    soc, pk_ig = social(cfg, args.demo)
    if pk_ig:
        pk["instagram"] = pk_ig
    stats = {"scanned": len(posts), "analysed": sum(1 for ps in picks.values() for p in ps if p.analysis),
             "platforms": sorted({p.platform for p in posts})}
    week, html, text, data = render(regions, stats, cfg, pk, soc)
    (out / f"digest-{week}.html").write_text(html)
    (out / f"digest-{week}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    log.info("wrote output/digest-%s.html", week)

    if not args.demo:
        shown = {(p["platform"], p["post_id"]): p for reg in data["regions"] for s in reg["sections"] for p in s["cards"]}
        hist.save([p for ps in picks.values() for p in ps if (p.platform, p.post_id) in shown],
                  [k for reg in regions.values() for k in reg["rising"]])
        hist.save_updates(pk["updates"])
        if not args.no_send:
            head = regions[next(iter(regions))]["brief"]["headline"]
            deliver(cfg, f"{cfg['delivery']['email']['subject_prefix']} · {week} · {head}", html, text)


if __name__ == "__main__":
    main()
