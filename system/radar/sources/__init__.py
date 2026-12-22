"""Collectors. Each returns a list of Post for one platform.

Provider choice (why not scrape directly?): TikTok, Instagram, Facebook, Xiaohongshu and Douyin
block direct scraping and change their pages often. Paid data providers keep that working for us:
  - Apify actors      -> TikTok, Instagram, Facebook          (env APIFY_TOKEN)
  - YouTube Data API  -> YouTube Shorts                        (env YOUTUBE_API_KEY)
  - TikHub            -> Xiaohongshu, Douyin, Weibo            (env TIKHUB_TOKEN)
Swap any of them for your social-listening vendor by writing one function with the same signature.
"""
from .apify import collect_apify
from .youtube import collect_youtube
from .tikhub import collect_tikhub
from .sample import collect_sample

PROVIDERS = {
    "apify": collect_apify,
    "youtube_data_api": collect_youtube,
    "tikhub": collect_tikhub,
}
