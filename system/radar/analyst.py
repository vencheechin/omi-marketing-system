"""The AI analyst: reads each shortlisted post (caption, numbers, cover image) and answers the two
questions the marketing team asks every week:

  1. PRODUCT  - should OMI develop / adapt this dish, presentation or recipe idea?
  2. CONTENT  - what made this post travel, and how do we remake the format for OMI?

Then one synthesis call writes the weekly brief: top actions and emerging themes.
Uses the Anthropic API (env ANTHROPIC_API_KEY).
"""
from __future__ import annotations
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

from .models import Post

log = logging.getLogger(__name__)


TrustCode = Literal["P1", "P2", "P3", "P4", "C1", "C2", "C3", "C4", "C5", "C6", "E1", "E2", "E3", "E4", "E5"]
Series = Literal["Behind Every Bowl", "Product Innovation", "异地生根 One Root, Two Homes", "People of OMI",
                 "Pan Pan in Melbourne / World", "Entrepreneur's Journey", "Learning Journey",
                 "You Said, We Changed", "Customer Voice"]


class ProductIdea(BaseModel):
    worth_developing: bool
    idea: str = Field(description="The dish / drink / presentation / recipe idea in one line")
    why_people_react: str = Field(description="Consumer insight: what in the comments/visual makes people want it")
    omi_adaptation: str = Field(description="Concrete version for an OMI menu: LTO, add-on, set, retail, with price-point hint")
    angle: Literal["new product", "presentation", "recipe twist", "format / ordering ritual", "packaging"]
    fit: int = Field(ge=1, le=5, description="Fit with OMI brand and kitchen capability")
    effort: Literal["low", "medium", "high"]
    omi_brand: str = Field(description="The one OMI brand this suits best, from the brand list in the brief")


class ContentIdea(BaseModel):
    hook: str = Field(description="What happens in the first 1-3 seconds, or the cover/title for image posts")
    format: str = Field(description="Repeatable format name, e.g. 'POV ordering', 'ASMR cut', 'price reveal', 'staff tries'")
    why_it_works: str = Field(description="The psychological trigger: curiosity gap, satisfying, value shock, nostalgia, FOMO...")
    remake_for_omi: list[str] = Field(description="Shot list (4-6 steps) for OMI's team to film the same format with our food")
    caption_and_audio: str = Field(description="Caption pattern + what kind of audio (never re-use the original's footage)")
    best_platforms: list[str]
    fit: int = Field(ge=1, le=5)
    trust_code: TrustCode = Field(description="The ONE main trust code the OMI version builds (Branding Direction 2.0)")
    series: Series = Field(description="The OMI content series it belongs in")
    believe: str = Field(description="Pre-post check: what will the customer start to believe about OMI? One sentence")
    evidence_needed: str = Field(description="The specific, real OMI fact, person or moment the post must show to prove it. "
                                 "Name what to collect; never invent the fact itself")


class PostAnalysis(BaseModel):
    bucket: Literal["japanese", "other"] = Field(description="japanese if the food is Japanese or Japanese-fusion, else other")
    cuisine: str = Field(description="Specific cuisine/dish category, e.g. 'Japanese - onigiri', 'Korean - bingsu'")
    lens: Literal["product", "content", "both"] = Field(description="Main reason this post matters to OMI")
    summary: str = Field(description="One-line description of the post for someone who has not seen it")
    product: ProductIdea
    content: ContentIdea
    copy_risk: str = Field(description="What NOT to copy (music rights, creator's face/footage, trademarks, claims)")


class WeeklyBrief(BaseModel):
    headline: str = Field(description="This week's single most important finding, as a sentence")
    themes: list[str] = Field(description="3-5 emerging themes across platforms, each one line with evidence")
    actions: list[str] = Field(description="5 concrete actions for next week, each starting with a verb, naming the post it builds on by what it shows (never by an ID)")
    watchlist: list[str] = Field(description="2-3 early signals worth watching but not acting on yet")


SYSTEM = """You are the senior trend strategist for {name}'s marketing department.
Brand brief: {brief}
You judge social posts for two uses: (1) product inspiration (menu, presentation, recipe, packaging) and
(2) content inspiration (a format the team can re-film with OMI's own food, staff and outlets).
Be specific and practical: a small in-house team films on phones. Copy formats, hooks and structure, never
another creator's footage, audio track or identity. If a post is popular only because of a celebrity creator,
say the format is weak. Write in plain English for marketers.

OMI Branding Direction 2.0 (follow it):
- Food, price and promotion can be copied; culture, stories and trust cannot. A post people remember and
  believe beats one with huge views nobody links to OMI. So borrow the FORMAT, then fill it with OMI's own proof.
- Each OMI post builds ONE main trust code and proves it with ONE specific piece of evidence.
  Product: P1 Quality, P2 Honesty and transparency, P3 Innovation, P4 Craft.
  Culture: C1 Happiness enterprise, C2 Growth mindset, C3 Developing people, C4 Altruism, C5 Gratitude, C6 Long-term thinking.
  Experience: E1 Care, E2 Listen and improve, E3 Responsibility, E4 Being real, E5 Word of mouth.
- Move from "what we made" to "why we chose it". Show the choice; do not preach values.
- Every story needs authenticity and culture, plus warmth, resonance or connection.
- Never invent OMI facts, menu items, prices, people, customer quotes or awards: say what evidence to collect.
  Real people appear only with consent. Say "made in-house", not "homemade"; avoid "no chemicals" and unchecked health claims.
- Product ideas are suggestions for the Direction stage of OMI's product system, not launches."""


class Analyst:
    def __init__(self, cfg: dict):
        self.client = anthropic.Anthropic()
        self.model = cfg["analyst"]["model"]
        self.effort = cfg["analyst"]["effort"]
        self.system = SYSTEM.format(**cfg["brand"])

    def _call(self, content, schema):
        resp = self.client.beta.messages.parse(
            model=self.model,
            max_tokens=16000,
            system=self.system,
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # if a request is declined, the API retries on a fallback model
            messages=[{"role": "user", "content": content}],
            output_format=schema,
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("declined")
        return resp.parsed_output

    def analyse(self, p: Post) -> dict | None:
        facts = {
            "platform": p.platform, "region_searched": p.region, "found_by": p.keyword, "caption": p.caption[:1500], "creator": p.creator,
            "followers": p.followers, "hours_live": round(p.hours_live), "views": p.views, "likes": p.likes,
            "comments": p.comments, "shares": p.shares, "saves": p.saves, "media_type": p.media_type,
            "signals_percentile_within_platform": {k: v for k, v in p.signals.items() if not k.endswith("_raw")},
        }
        text = {"type": "text", "text": "Analyse this post for OMI.\n" + json.dumps(facts, ensure_ascii=False, indent=1)}
        attempts = ([[{"type": "image", "source": {"type": "url", "url": p.thumbnail}}, text]] if p.thumbnail else []) + [[text]]
        for content in attempts:  # cover image first; platform CDNs sometimes refuse, then text only
            try:
                return self._call(content, PostAnalysis).model_dump()
            except anthropic.BadRequestError as e:
                log.info("retrying %s without image: %s", p.post_id, e)
            except Exception as e:
                log.warning("analysis failed for %s %s: %s", p.platform, p.post_id, e)
                return None
        return None

    def analyse_all(self, posts: list[Post], workers: int = 6):
        with ThreadPoolExecutor(workers) as ex:
            for p, a in zip(posts, ex.map(self.analyse, posts)):
                p.analysis = a

    def brief(self, posts: list[Post], rising: list[dict], region: str = "the whole world") -> dict:
        digest = [{"bucket": p.bucket, "platform": p.platform, "score": p.score, "engagement": int(p.engagement),
                   "summary": p.analysis["summary"], "lens": p.analysis["lens"], "cuisine": p.analysis["cuisine"]}
                  for p in posts if p.analysis]
        text = (f"Write this week's brief for the {region} view, from the analysed posts and keyword momentum.\n"
                f"POSTS:\n{json.dumps(digest, ensure_ascii=False)}\nKEYWORDS:\n{json.dumps(rising[:30], ensure_ascii=False)}")
        return self._call([{"type": "text", "text": text}], WeeklyBrief).model_dump()
