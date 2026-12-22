"""Builds the weekly digest from the two modules:
  Trends      one block per region (Australia, Melbourne, Japan, Whole world), each split
              Japanese / Other cuisines x Product / Content inspiration
  PK targets  updates from the benchmark brands OMI selected, plus monthly new candidates
Outputs: an HTML email (inline styles, OMI brand guide), a short text for Slack/Lark, and the
full data as JSON (the web app in site/ is built from it)."""
from __future__ import annotations
from datetime import date

from jinja2 import Environment, select_autoescape

from .models import Post

NAMES = {"tiktok": "TikTok", "instagram": "Instagram", "facebook": "Facebook", "youtube": "YouTube Shorts",
         "xiaohongshu": "Xiaohongshu", "douyin": "Douyin", "weibo": "Weibo"}
LENS_TITLES = {"product": "Product inspiration", "content": "Content inspiration"}
LENS_ZH = {"product": "产品灵感", "content": "内容灵感"}


def k(n):
    n = int(n or 0)
    return f"{n/1e6:.1f}M" if n >= 1e6 else f"{n/1e3:.0f}K" if n >= 1e4 else f"{n/1e3:.1f}K" if n >= 1e3 else str(n)


def sections(posts: list[Post], cfg: dict) -> list[dict]:
    """bucket x lens. A 'both' post appears in both lenses."""
    n = cfg["scoring"]["per_lens_in_digest"]
    out = []
    for bkey, b in cfg["buckets"].items():
        for lens in ("product", "content"):
            cards = [p for p in posts if p.bucket == bkey and p.analysis and p.analysis["lens"] in (lens, "both")
                     and (lens == "content" or p.analysis["product"]["worth_developing"])]
            out.append({"bucket": b["label"], "lens": LENS_TITLES[lens],
                        "zh": f"{b.get('label_zh', '')} · {LENS_ZH[lens]}", "key": lens, "cards": cards[:n]})
    return out


# Styled to the OMI Branding Style Guide: Cream #F2EDE3, Navy #233246, Olive #7B8060, Ochre #B5894D,
# Charcoal #332F2A, card fills #FBF7EF / #EFE7D6; Garamond (Noto Serif SC for Chinese); no underlines.
EMAIL = """<!doctype html><html><body style="margin:0;background:#F2EDE3;font-family:'EB Garamond',Garamond,'Noto Serif SC',Georgia,serif;color:#332F2A;font-size:18px;line-height:1.5">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#F2EDE3"><tr><td align="center">
<table width="640" cellpadding="0" cellspacing="0" style="max-width:640px">
<tr><td style="padding:22px 28px 0;font-weight:bold;color:#233246;font-size:18px">OMI Marketing System &nbsp;|&nbsp; Marketing Radar</td></tr>
<tr><td style="padding:12px 28px 0;font-size:16px;color:#7B8060">Week {{week}} · {{stats.scanned}} posts scanned on {% for x in stats.platforms %}{{names.get(x, x)}}{% if not loop.last %}, {% endif %}{% endfor %} · full detail in the web app</td></tr>
<tr><td style="padding:16px 28px 4px"><table width="100%" cellpadding="0" cellspacing="0" style="background:#233246;border:1.5px solid #B5894D;border-radius:12px"><tr><td style="padding:16px 20px;color:#ffffff;font-size:20px;text-align:center">{{regions[0].label}} this week: <b style="color:#B5894D">{{regions[0].brief.actions[0]}}</b></td></tr></table></td></tr>
{% for r in regions %}
<tr><td style="padding:26px 28px 6px">
 <div style="font-size:16px;font-weight:bold;color:#7B8060">Trends · {{r.label}} · {{r.label_zh}}</div>
 <div style="font-size:26px;font-weight:bold;line-height:1.15;margin-top:4px;color:#233246">{{r.brief.headline}}</div>
 <div style="width:72px;height:3px;background:#7B8060;margin:12px 0"></div>
 <div style="font-weight:bold;color:#233246">Do this week · 本周行动</div>
 <ol style="padding-left:22px;margin:6px 0">{% for a in r.brief.actions %}<li style="margin:4px 0">{{a}}</li>{% endfor %}</ol>
</td></tr>
{% for s in r.sections %}{% if s.cards %}
<tr><td style="padding:12px 28px 4px"><div style="font-size:20px;font-weight:bold;color:#233246">{{s.bucket}} · {{s.lens}} · {{s.zh}}</div></td></tr>
{% for p in s.cards[:per_email] %}{% set a = p.analysis %}
<tr><td style="padding:6px 28px">
 <table width="100%" cellpadding="0" cellspacing="0" style="background:#FBF7EF;border:1px solid #7B8060;border-radius:12px"><tr>
 {% if p.thumbnail %}<td width="104" valign="top" style="padding:16px 0 16px 16px"><a href="{{p.url}}"><img src="{{p.thumbnail}}" width="88" style="border-radius:8px;display:block"></a></td>{% endif %}
 <td valign="top" style="padding:14px 16px">
  <div style="font-size:16px;color:#7B8060">{{names.get(p.platform, p.platform)}} · @{{p.creator}} · {{k(p.views or p.likes)}} {{"views" if p.views else "likes"}} · {{k(p.saves)}} saves · <b style="color:#B5894D">score {{p.score}}</b></div>
  <div style="font-weight:bold;font-size:19px;margin:4px 0"><a href="{{p.url}}" style="color:#233246;text-decoration:none">{{a.summary}}</a></div>
  {% if s.key == "product" %}<div><b style="color:#B5894D">OMI version:</b> {{a.product.omi_adaptation}}</div>
  {% else %}<div><b style="color:#B5894D">Remake:</b> {{a.content.remake_for_omi|join(" → ")}}</div>
  {% if a.content.trust_code %}<div><b style="color:#B5894D">Trust:</b> {{a.content.trust_code}} · {{a.content.series}}. <b style="color:#B5894D">Proof to collect:</b> {{a.content.evidence_needed}}</div>{% endif %}{% endif %}
 </td></tr></table>
</td></tr>{% endfor %}{% endif %}{% endfor %}
<tr><td style="padding:10px 28px 0;font-size:16px;color:#7B8060">Rising: {% for x in r.rising[:8] %}#{{x.keyword}}{% if x.growth_pct is not none %} ({{"%+d"|format(x.growth_pct)}}%){% endif %}{% if not loop.last %} · {% endif %}{% endfor %}</td></tr>
{% endfor %}
{% if pk.updates %}
<tr><td style="padding:30px 28px 6px">
 <div style="font-size:16px;font-weight:bold;color:#7B8060">PK targets · 对标品牌</div>
 <div style="font-size:26px;font-weight:bold;color:#233246">What our benchmark brands did</div>
 <div style="width:72px;height:3px;background:#7B8060;margin:10px 0 0"></div></td></tr>
{% for u in pk.updates|sort(attribute='subbrand')|sort(attribute='scope_key') %}
<tr><td style="padding:6px 28px">
 <table width="100%" cellpadding="0" cellspacing="0" style="background:#FBF7EF;border:1px solid #7B8060;border-radius:12px"><tr><td style="padding:14px 16px">
  <div style="font-size:16px;color:#7B8060">{% if u.scopes %}{{u.scopes|join(' / ')}} · {% endif %}{{subs.get(u.subbrand, u.subbrand)}} · {{u.brand}} · {{u.kind}} · {{u.date}}</div>
  <div style="font-weight:bold;font-size:19px;margin:4px 0"><a href="{{u.source_url}}" style="color:#233246;text-decoration:none">{{u.title}}</a></div>
  <div>{{u.what}}</div>
  <div style="margin-top:4px"><b style="color:#B5894D">Learn:</b> {{u.lesson_for_omi}}</div>
 </td></tr></table></td></tr>{% endfor %}{% endif %}
{% if pk.candidates %}
<tr><td style="padding:22px 28px 6px"><div style="font-size:22px;font-weight:bold;color:#233246">New PK candidates · 新对标候选</div>
 <ul style="padding-left:22px;margin:8px 0">{% for c in pk.candidates %}<li style="margin:6px 0"><b>{{c.name}}</b> ({{subs.get(c.subbrand, c.subbrand)}}, {{c.country}}): {{c.why_learn}} <a href="{{c.source_url}}" style="color:#B5894D;text-decoration:none">source</a></li>{% endfor %}</ul>
 <div style="font-size:16px;color:#7B8060;font-style:italic">Reply with the ones to track and they join PK watch next week.</div></td></tr>{% endif %}
<tr><td style="padding:24px 28px 28px;text-align:center;font-size:14px;color:#7B8060">Creating a Happier Life for Everyone We Touch</td></tr>
</table></td></tr></table></body></html>"""


def render(regions: dict, stats: dict, cfg: dict, pk: dict | None = None, social: dict | None = None):
    pk = pk or {"updates": [], "candidates": []}
    for u in pk["updates"]:
        u["scope_key"] = (u.get("scopes") or ["~"])[0]
    week = date.today().strftime("%G-W%V")
    regs = []
    for rkey, r in regions.items():
        rc = cfg["regions"][rkey]
        regs.append({"key": rkey, "label": rc["label"], "label_zh": rc.get("label_zh", ""), "brief": r["brief"],
                     "rising": r["rising"], "sections": sections(r["posts"], cfg)})
    subs = {k_: v.get("label", k_) for k_, v in cfg.get("subbrands", {}).items()}
    env = Environment(autoescape=select_autoescape(default=True))
    html = env.from_string(EMAIL).render(week=week, regions=regs, stats=stats, pk=pk, subs=subs, k=k, names=NAMES,
                                         per_email=cfg["scoring"].get("per_lens_in_email", 3))
    lines = [f"OMI Marketing System · week {week}"]
    for r in regs:
        lines += ["", f"{r['label']}: {r['brief']['headline']}"] + [f"  {i}. {a}" for i, a in enumerate(r["brief"]["actions"][:3], 1)]
    if pk["updates"]:
        lines += ["", "PK watch:"] + [f"• [{' / '.join(u.get('scopes') or [])}] {u['brand']}: {u['title']} ({u['date']}) {u['source_url']}" for u in pk["updates"][:8]]
    data = {"week": week, "stats": stats, "pk": pk, "social": social or {"connected": False},
            "regions": [{**r, "sections": [{**s, "cards": [p.to_dict() for p in s["cards"]]} for s in r["sections"]]}
                        for r in regs]}
    return week, html, "\n".join(lines), data
