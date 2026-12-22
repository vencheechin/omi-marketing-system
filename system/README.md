# OMI Marketing System

A web app (`site/`) and a Monday email, organised as modules:

| Module | Views | What it does |
|---|---|---|
| **Trends** | Australia (includes Melbourne), Melbourne, Japan, Whole world | High-engagement food posts per region, split Japanese / other cuisines × product / content inspiration |
| **PK targets** | PK watch, then one view per sub-brand (Matcha, Udon, Ramen) | Benchmark brands per sub-brand; weekly feed of their new dishes, limited editions and openings (`radar/pk_watch.py`) |
| **About** | How it works | Method and setup |

Regions are set in `config.yaml` → `regions` (location hashtags such as #melbournefood and 墨尔本美食 for Australia and Melbourne, Japanese-language terms for Japan, cuisine hashtags for the world). Sub-brands and their PK targets are under `subbrands`. To add a module to the app, add an entry to `MODULES` in `site/app_template.html`, then run `python site/build.py`.

## Trends module

A weekly system that scans food content on TikTok, Instagram, Facebook, YouTube Shorts, Xiaohongshu (RED), Douyin and Weibo. It finds the posts worth copying and emails the marketing team every Monday at 08:00 (Malaysia time).

Every edition is split into **2 buckets × 2 lenses**:

| | Product inspiration | Content inspiration |
|---|---|---|
| **Japanese food** | Dishes, presentation, recipes and ordering rituals worth developing or adapting | Post formats worth re-filming with OMI's food |
| **Other cuisines** | Cross-cuisine ideas to borrow (e.g. Dubai-chocolate crunch → matcha kakigori) | Formats proven in other categories |

Each card gives the post, its numbers, **why it works**, **the OMI version** (a menu idea, or a shot list for re-filming) and **what not to copy**.

## How a post gets picked

"Popular" is not the same as "copyable". A celebrity's 2M views come from fame. A 6K-follower account getting 1.2M views means the *idea or format* travelled, and that is what we can copy. So posts are ranked on four signals. Each signal is a percentile *within its platform*, so a Xiaohongshu note competes fairly with a TikTok video:

| Signal | Measures | Weight |
|---|---|---|
| Outlier | views ÷ creator's followers: did it travel beyond the creator's own fans? | 35% |
| Velocity | engagement per hour since posting: is it taking off right now? | 30% |
| Intent | (saves + shares) share of engagement: do people want to try it or send it to someone? | 20% |
| Engagement rate | engagement ÷ followers | 15% |

Engagement = likes + 3×comments + 4×shares + 4×saves. The top 25 posts per bucket go to the AI analyst (Claude). The analyst reads the caption, the numbers and the cover image, then writes the product idea, the content remake and the copy risks. A final pass writes the week's headline, themes, 5 actions and a watchlist.

The radar remembers what it showed before, so a post never appears twice. It also tracks each hashtag's engagement week over week, which feeds the **rising keywords** list.

## Set up (about 1 hour)

1. **Data providers.** The platforms block direct scraping, so the system uses paid APIs:
   - [Apify](https://apify.com) → TikTok, Instagram, Facebook: `APIFY_TOKEN`
   - [YouTube Data API](https://console.cloud.google.com) (free quota) → Shorts: `YOUTUBE_API_KEY`
   - [TikHub](https://tikhub.io) → Xiaohongshu, Douyin, Weibo: `TIKHUB_TOKEN`
   - Already paying for Meltwater, Brandwatch, Sprout, 新榜/千瓜 or 蝉妈妈? Write one collector for it in `radar/sources/` and leave the rest switched off.
2. **AI analyst:** `ANTHROPIC_API_KEY` (from console.anthropic.com).
3. **Delivery:** SMTP for email (`SMTP_HOST/PORT/USER/PASSWORD/FROM`), plus optional `SLACK_WEBHOOK_URL` or `LARK_WEBHOOK_URL`.
4. **Edit `config.yaml`:** the brand brief (the analyst judges "fit" against it), keywords, Facebook pages to watch, and recipients.
5. **Schedule:** push this folder to a private GitHub repo and add the keys as Actions secrets. `.github/workflows/weekly.yml` runs it every Monday. Any server with cron works too: `0 0 * * 1 python run_weekly.py`.

```bash
pip install -r requirements.txt
python run_weekly.py --demo      # sample week, no keys needed → output/digest-<week>.html
python run_weekly.py --no-send   # real data, write files only (do this first)
python run_weekly.py             # real data + send
```

On the first real run, open `output/raw/`. If a metric shows 0 for one platform, the vendor renamed a field: adjust the mapper in `radar/sources/`. TikHub endpoint paths are set in `config.yaml`; check them against TikHub's docs.

## Files

```
config.yaml              what to scan, weights, recipients
run_weekly.py            collect → score → analyse → digest → send
radar/sources/           one collector per data provider (+ offline sample)
radar/scoring.py         ranking signals and rising keywords
radar/analyst.py         Claude prompts and output schema
radar/digest.py          HTML email + Slack/Lark text
radar/deliver.py         email / Slack / Lark
radar/history.py         SQLite memory between weeks
radar/pk_watch.py        PK targets: weekly watch + monthly scout (Claude with web search)
research/                PK target research per sub-brand (Dec 2026)
site/                    the web app: app_template.html + build.py → index.html
sample_data/             illustrative posts for --demo (not real posts)
```

## Notes

- **Copy the format, never the footage.** Every card has a "don't copy" line covering music rights, a creator's face or footage, and trademarks.
- Collecting public posts through third-party scrapers can conflict with platform terms. Check this with legal, or use an official listening tool.
- Cost scales with keywords × platforms. Trim `per_keyword` in `config.yaml` to control the data bill.

## Choosing PK targets (HQ only)
In the app, PK targets > Select PK targets. Pick a sub-brand, then a scope: an outlet city (Sydney, Melbourne, or any city HQ adds), Australia, Japan, China / Taiwan, a country of your choice, or the rest of the world (everywhere except those). Only people with Editor access can select brands, add cities or run "Find more with web search"; everyone else sees the picks read-only. Press "Copy selections" and paste the result into `pk_selections` in config.yaml (or ask Claude to sync it). The weekly job watches each picked brand once and labels its updates with every scope it was picked for.

## Modules (Dec 2026)
| Module | Views | Who |
|---|---|---|
| Marketing Radar 市场雷达 | Australia, Melbourne, Japan, Whole world, How it works | Everyone |
| PK Target 对标品牌 | PK watch; Select PK targets | Everyone reads; HQ (Editors) selects |
| Social Media 社交媒体 | Check a post (Branding Direction 2.0 review, with photos); Monthly plan (6 Product / 4 Culture / 2 Experience); Branding 2.0 rules | Team members with interact access save checks; HQ approves |

Design follows OMI Branding Style Guide 2.0: cream background always (no dark mode), Garamond + Noto Serif SC, 18px minimum.
