"""PK watch: follow the benchmark brands ("PK targets") OMI chose for each sub-brand.

Every week, for each SELECTED target:
  1. pull its latest Instagram / TikTok posts (Apify, if APIFY_TOKEN is set), and
  2. ask Claude, with live web search, what the brand launched or changed in the last 14 days
     (new dishes, limited editions, collabs, openings, prices, campaigns),
then write a "what to learn" note for each update. Updates already shown are not repeated.

On the first run of each month, a SCOUT step also searches for new candidate PK targets per
sub-brand, so the shortlist keeps growing. Candidates arrive as "proposed"; set
status: selected in config.yaml, or add HQ's picks under pk_selections
(use "Copy selections" on the app's Select PK targets screen), to start tracking one.
"""
from __future__ import annotations
import hashlib
import json
import logging
import os
from datetime import date
from typing import Literal

import anthropic
import requests
from pydantic import BaseModel, Field

log = logging.getLogger(__name__)
WEB_SEARCH = {"type": "web_search_20260318", "name": "web_search", "max_uses": 8}


class Update(BaseModel):
    kind: Literal["new dish", "limited edition", "collab", "store opening", "store format", "price change",
                  "campaign", "packaging", "other"]
    title: str = Field(description="Short name of the update, e.g. 'Yuzu tsukemen (winter LTO)'")
    date: str = Field(description="Date or month seen, as given by the source")
    what: str = Field(description="What it is, in one or two plain sentences")
    lesson_for_omi: str = Field(description="What OMI's sub-brand team could learn or test, concretely")
    source_url: str


class Updates(BaseModel):
    updates: list[Update]


class Candidate(BaseModel):
    name: str
    country: str
    why_learn: str
    signature_items: list[str]
    website: str
    instagram: str = Field(description="Handle if found on the official site or in results, else 'unverified'")
    source_url: str


class Candidates(BaseModel):
    candidates: list[Candidate]


class PKWatch:
    def __init__(self, cfg: dict, history):
        self.cfg = cfg
        self.hist = history
        self.client = anthropic.Anthropic()
        self.model = cfg["analyst"]["model"]
        self.brief = cfg["brand"]["brief"]

    # --- Claude helpers -------------------------------------------------------------
    def _research(self, prompt: str) -> str:
        """One web-search turn; resumes pause_turn up to 4 times. Returns the final text."""
        messages = [{"role": "user", "content": prompt}]
        for _ in range(5):
            r = self.client.messages.create(model=self.model, max_tokens=16000, tools=[WEB_SEARCH],
                                            output_config={"effort": "medium"}, messages=messages)
            if r.stop_reason != "pause_turn":
                break
            messages.append({"role": "assistant", "content": r.content})
        if r.stop_reason == "refusal":
            return ""
        return "\n".join(b.text for b in r.content if b.type == "text")

    def _structure(self, text: str, schema):
        r = self.client.messages.parse(model=self.model, max_tokens=8000, output_config={"effort": "low"},
                                       messages=[{"role": "user", "content":
                                                  "Turn these research notes into the schema. Keep only items "
                                                  "with a source URL. Notes:\n\n" + text}],
                                       output_format=schema)
        return r.parsed_output

    # --- social posts (optional) -------------------------------------------------
    def _recent_posts(self, t: dict) -> list[dict]:
        token, handle = os.environ.get("APIFY_TOKEN"), (t.get("instagram") or "").lstrip("@")
        if not token or not handle or handle == "unverified":
            return []
        try:
            r = requests.post("https://api.apify.com/v2/acts/apify~instagram-post-scraper/run-sync-get-dataset-items",
                              params={"token": token}, json={"username": [handle], "resultsLimit": 12}, timeout=300)
            r.raise_for_status()
            return [{"caption": (i.get("caption") or "")[:400], "likes": i.get("likesCount"),
                     "comments": i.get("commentsCount"), "date": i.get("timestamp"), "url": i.get("url")}
                    for i in r.json()]
        except Exception as e:
            log.warning("instagram for %s failed: %s", t["name"], e)
            return []

    # --- weekly watch ------------------------------------------------------------
    def watch_target(self, sub: str, t: dict) -> list[dict]:
        posts = self._recent_posts(t)
        prompt = (f"You track benchmark brands for OMI's {sub} sub-brand. OMI brief: {self.brief}\n"
                  f"Brand: {t['name']} ({t.get('country', '')}), website {t.get('website', '')}, "
                  f"Instagram {t.get('instagram', '')}.\n"
                  "Search the web (official site, news, Instagram/TikTok/Xiaohongshu coverage, food media) for what "
                  "this brand launched, announced or changed in the LAST 14 DAYS: new dishes or drinks, limited "
                  "editions, collaborations, store openings or new formats, price changes, campaigns, packaging. "
                  "For each, note the date, the source URL, and one concrete lesson OMI could test. "
                  "If nothing new in 14 days, say so; do not repeat older news as new.\n"
                  + (f"Their latest Instagram posts:\n{json.dumps(posts, ensure_ascii=False)}" if posts else ""))
        text = self._research(prompt)
        if not text:
            return []
        out = []
        for u in self._structure(text, Updates).updates:
            key = hashlib.sha1(f"{t['name']}|{u.title}".lower().encode()).hexdigest()
            if self.hist.seen_update(key):
                continue
            out.append({"brand": t["name"], "subbrand": sub, "key": key, **u.model_dump()})
        return out

    def scout(self, sub: str, s: dict) -> list[dict]:
        known = ", ".join(t["name"] for t in s.get("pk_targets", []))
        text = self._research(
            f"Find up to 4 {sub} brands OMI's {sub} sub-brand should study (Japan, Australia and worldwide), that "
            f"are rising or innovating now. OMI brief: {self.brief}\nAlready on the list, skip these: {known}.\n"
            "For each: country, why it is worth learning from, signature items, official website, Instagram handle "
            "only if you saw it, and a source URL.")
        return [{"subbrand": sub, **c.model_dump()} for c in self._structure(text, Candidates).candidates] if text else []

    def targets(self) -> dict:
        """HQ picks: `pk_selections` (copied from the app's Select PK targets screen), plus any
        older `status: selected` entries under subbrands. One brand picked in several scopes is
        watched once and its updates are tagged with every scope."""
        out = {}
        for x in self.cfg.get("pk_selections") or []:
            k = (x["subbrand"], x["brand"])
            t = out.setdefault(k, {"name": x["brand"], "website": x.get("website", ""),
                                   "instagram": x.get("instagram", ""), "scopes": []})
            if x.get("scope") and x["scope"] not in t["scopes"]:
                t["scopes"].append(x["scope"])
        for sub, s in self.cfg.get("subbrands", {}).items():
            for t in s.get("pk_targets", []):
                if t.get("status") == "selected":
                    out.setdefault((sub, t["name"]), {**t, "scopes": [t.get("region", "Global")]})
        return out

    def run(self) -> dict:
        updates, candidates = [], []
        for (sub, _), t in self.targets().items():
            try:
                updates += [{**u, "scopes": t["scopes"]} for u in self.watch_target(sub, t)]
            except Exception as e:
                log.warning("PK watch %s failed: %s", t["name"], e)
        if date.today().day <= 7:  # first Monday of the month
            for sub, s in self.cfg.get("subbrands", {}).items():
                try:
                    candidates += self.scout(sub, s)
                except Exception as e:
                    log.warning("PK scout %s failed: %s", sub, e)
        return {"updates": updates, "candidates": candidates}
