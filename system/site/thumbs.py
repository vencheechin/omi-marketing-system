"""Collects a thumbnail for every PK watch card: the main photo its source page shares in link previews
(og:image / twitter:image), shrunk to a small JPEG and saved in output/thumbs.json as a data URI.
The web app cannot load images from other sites, so build.py embeds these into the page.

Runs in the GitHub workflow (open internet). Cards that already have a thumbnail are skipped;
pages without a preview image are retried on later runs."""
import glob
import html
import json
import logging
import re
import sys
from pathlib import Path

import requests

here = Path(__file__).parent
sys.path.insert(0, str(here.parent))
from radar.meta import thumbnail  # noqa: E402

log = logging.getLogger("thumbs")
UA = {"User-Agent": "Mozilla/5.0 (compatible; OMI-Marketing-System/1.0; link preview)"}
META = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:image(?::secure_url)?|twitter:image(?::src)?)["\'][^>]*>', re.I)
CONTENT = re.compile(r'content=["\']([^"\']+)["\']', re.I)


def preview_image(url: str, http: requests.Session) -> str | None:
    r = http.get(url, headers=UA, timeout=20)
    r.raise_for_status()
    for tag in META.findall(r.text[:300_000]):
        m = CONTENT.search(tag)
        if m:
            img = html.unescape(m.group(1))
            return requests.compat.urljoin(url, img)
    return None


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    out = here.parent / "output" / "thumbs.json"
    cache = json.loads(out.read_text()) if out.exists() else {}
    d = json.load(open(sorted(glob.glob(str(here.parent / "output" / "digest-*.json")))[-1]))
    pk = d.get("pk", {})
    urls = {u["source_url"] for u in pk.get("updates", [])}
    urls |= {u["source_url"] for u in (pk.get("first_watch") or {}).get("items", [])}
    http = requests.Session()
    for url in sorted(u for u in urls if u and u.startswith("https://") and not cache.get(u)):
        try:
            img = preview_image(url, http)
            cache[url] = thumbnail(img, http) if img else None
            log.info("%s %s", "ok  " if cache[url] else "none", url)
        except Exception as e:
            log.warning("fail %s: %s", url, e)
    out.write_text(json.dumps({k: v for k, v in cache.items() if v}, indent=0))
    log.info("%d thumbnails saved", sum(1 for v in cache.values() if v))


if __name__ == "__main__":
    main()
