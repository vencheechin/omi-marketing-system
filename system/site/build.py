"""Builds site/index.html (the OMI Marketing Radar web app) from the latest output/digest-*.json
(Trends + PK watch) and research/*.json (PK target candidates)."""
import glob
import json
from pathlib import Path

here = Path(__file__).parent
src = sorted(glob.glob(str(here.parent / "output" / "digest-*.json")))[-1]
pk = [json.load(open(here.parent / "research" / f"{s}.json")) for s in ("matcha", "udon", "ramen")]
j = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
tf = here.parent / "output" / "thumbs.json"
thumbs = json.loads(tf.read_text()) if tf.exists() else {}
html = (here / "app_template.html").read_text().replace("__DIGEST__", j(json.load(open(src)))).replace("__PK__", j(pk)) \
    .replace("__THUMBS__", j(thumbs))
(here / "index.html").write_text(html)
print("built index.html from", src)
