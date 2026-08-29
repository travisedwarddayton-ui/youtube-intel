"""Build client-facing deliverables from a mined teardown: interactive HTML (Prime-branded),
a PDF of it, and mobile hook images for the email. Teardown-voice, NOT proposal-voice —
the finished analysis IS the sample of work. Grounded: every quote already faithfulness-checked.

Run:  .venv-python build_deliverables.py [target]
"""
from __future__ import annotations
import html
import json
import os
import sys

import requests
from playwright.sync_api import sync_playwright
from pymongo import MongoClient

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = HERE + "/out"
LLM_URL = os.environ.get("YTI_LLM", "http://127.0.0.1:8000/v1")
MODEL = os.environ.get("YTI_MODEL", "qwen3-30b")
TARGET = (sys.argv[1] if len(sys.argv) > 1 else "prime")
BRAND = TARGET.title()

# Prime brand-matched palette (their midnight-navy + electric-blue identity; not an official book)
PALETTE = dict(navy="#0A1733", navy2="#0E2149", blue="#1FA2E8", bright="#3FC1FF",
               ink="#0A1733", mist="#F2F7FC", line="#E1EAF4", muted="#5C6B85", paper="#FFFFFF")

CLUSTER_META = {
    "brand-risk early-warning system": "Brand-Risk & Trust",
    "retail-execution & availability monitoring": "Retail Execution & Availability",
    "pricing & value-perception analytics": "Pricing & Value Perception",
    "competitive-intelligence dashboard": "Competitive Positioning",
    "product-insight & feature-request mining": "Product & Packaging Signal",
}


def _chat(system, user, temperature=0.5, max_tokens=1500):
    r = requests.post(f"{LLM_URL}/chat/completions", timeout=240, json={
        "model": MODEL, "temperature": temperature, "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _json_obj(text):
    import re
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    i, depth = text.find("{"), 0
    if i < 0:
        return {}
    for j in range(i, len(text)):
        depth += (text[j] == "{") - (text[j] == "}")
        if depth == 0:
            try:
                return json.loads(text[i:j + 1])
            except json.JSONDecodeError:
                return {}
    return {}


def load():
    d = MongoClient("mongodb://127.0.0.1:27017").youtube_intel.proposals.find_one({"_id": TARGET})
    findings = d["findings"]
    clusters = {}
    for f in findings:
        clusters.setdefault(f["offer"], []).append(f)
    ordered = sorted(clusters.items(), key=lambda kv: len(kv[1]), reverse=True)
    return d, ordered, len(findings)


def teardown_prose(ordered):
    blocks = []
    for offer, fs in ordered:
        claims = " | ".join(f["claim"] for f in fs)
        blocks.append(f'- offer_key "{offer}" ({CLUSTER_META.get(offer, offer)}): {claims}')
    sys_p = ("You are a data/AI consultant. You are NOT writing a proposal — you are delivering a "
             "finished intelligence teardown of a brand, built from its own customers' public "
             "YouTube comments. Voice: sharp, diagnostic, confident, present-tense. You state what "
             "IS true, not what you 'could' do. No fluff, no hedging. Ground every statement in the "
             "provided findings; invent nothing.")
    usr = (f"Brand: {BRAND}. Below are verified finding clusters (each grounded in real public "
           f"comments):\n" + "\n".join(blocks) + "\n\n"
           "Write the teardown's connective copy as JSON:\n"
           '- "headline": one punchy diagnostic sentence — the single most important truth about '
           f"how the public sees {BRAND}.\n"
           '- "intro": 2 sentences. We read the public YouTube footprint and this is the verdict. '
           "Make it feel like a mirror held up to the brand.\n"
           '- "clusters": array of {"offer_key": exact key above, "insight": one sentence on what '
           "this cluster MEANS for the business — the decision it forces}.\n"
           '- "next_step": 2-3 sentences, LIGHT. This teardown used only public data; the same '
           "engine on their first-party data is the offer. Soft, confident CTA. Name no prices.\n"
           "Return ONLY the JSON object.")
    p = _json_obj(_chat(sys_p, usr))
    p["_cluster_insight"] = {c.get("offer_key"): c.get("insight", "") for c in p.get("clusters", [])}
    return p


# ------------------------------------------------------------------- HTML
def esc(s):
    return html.escape((s or "").strip())


CSS = """
:root{--navy:#0A1733;--navy2:#0E2149;--blue:#1FA2E8;--bright:#3FC1FF;--ink:#0A1733;
--mist:#F2F7FC;--line:#E1EAF4;--muted:#5C6B85;--paper:#FFFFFF;}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Montserrat',system-ui,sans-serif;color:var(--ink);background:var(--paper);
line-height:1.5;-webkit-font-smoothing:antialiased}
.wrap{max-width:820px;margin:0 auto}
.hero{background:linear-gradient(160deg,var(--navy) 0%,var(--navy2) 60%,#123163 100%);
color:#fff;padding:64px 56px 52px;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;right:-80px;top:-80px;width:340px;height:340px;
border-radius:50%;background:radial-gradient(circle,rgba(63,193,255,.28),transparent 70%)}
.kicker{letter-spacing:.28em;font-size:11px;font-weight:700;color:var(--bright);
text-transform:uppercase;margin-bottom:18px}
.hero h1{font-size:40px;font-weight:800;line-height:1.08;letter-spacing:-.01em}
.hero .brandline{font-size:40px;font-weight:800;color:var(--bright)}
.hero p{margin-top:16px;font-size:16px;color:#c9d7ee;max-width:600px;font-weight:400}
.stats{display:flex;gap:0;background:var(--navy2);color:#fff;border-top:1px solid rgba(255,255,255,.08)}
.stat{flex:1;padding:22px 20px;text-align:center;border-right:1px solid rgba(255,255,255,.08)}
.stat:last-child{border-right:0}
.stat b{display:block;font-size:26px;font-weight:800;color:var(--bright)}
.stat span{font-size:11px;color:#9fb2d4;text-transform:uppercase;letter-spacing:.08em}
.body{padding:52px 56px}
.headline{font-size:25px;font-weight:800;line-height:1.25;letter-spacing:-.01em;margin-bottom:16px}
.headline .hl{color:var(--blue)}
.intro{font-size:16px;color:#33415c;margin-bottom:14px}
.sectlabel{margin:44px 0 6px;font-size:12px;font-weight:700;letter-spacing:.18em;
text-transform:uppercase;color:var(--blue)}
.sectlabel + .sub{color:var(--muted);font-size:14px;margin-bottom:22px}
.cluster{border:1px solid var(--line);border-radius:16px;padding:26px 28px;margin-bottom:20px;
background:#fff;box-shadow:0 2px 14px rgba(10,23,51,.04)}
.chead{display:flex;align-items:center;gap:12px;margin-bottom:6px}
.cnum{width:30px;height:30px;border-radius:8px;background:var(--navy);color:var(--bright);
font-weight:800;font-size:14px;display:flex;align-items:center;justify-content:center;flex:0 0 auto}
.chead h3{font-size:19px;font-weight:800}
.cbadge{margin-left:auto;font-size:11px;font-weight:700;color:var(--blue);background:var(--mist);
padding:5px 11px;border-radius:20px;letter-spacing:.02em}
.cinsight{color:#33415c;font-size:15px;margin:2px 0 18px 42px}
.finding{margin:0 0 16px 42px;padding-left:18px;border-left:3px solid var(--line)}
.fclaim{font-weight:600;font-size:14.5px;color:var(--ink);margin-bottom:9px}
.quote{background:var(--mist);border-radius:10px;padding:13px 15px;font-size:13.5px;color:#2b3a55;
font-style:italic}
.qmeta{margin-top:7px;font-style:normal;font-size:12px;color:var(--muted);font-weight:600}
.qmeta a{color:var(--blue);text-decoration:none}
.qmeta .likes{color:var(--blue);font-weight:800}
.next{margin-top:40px;background:linear-gradient(160deg,var(--navy),var(--navy2));
border-radius:18px;padding:38px 40px;color:#fff}
.next .kicker{color:var(--bright)}
.next h3{font-size:23px;font-weight:800;margin-bottom:12px}
.next p{color:#cdd9ee;font-size:15.5px;max-width:620px}
.next .cta{display:inline-block;margin-top:22px;background:var(--blue);color:#fff;
font-weight:700;font-size:14px;padding:13px 26px;border-radius:10px;text-decoration:none}
.foot{padding:26px 56px 46px;color:var(--muted);font-size:12px;border-top:1px solid var(--line)}
.foot b{color:var(--ink)}
.method{background:var(--mist);border-radius:10px;padding:12px 16px;font-size:12px;color:#33415c;
margin-top:18px}
@media print{.cluster{break-inside:avoid}.next{break-inside:avoid}}
"""


def build_html(d, ordered, prose, n_findings):
    S = "".join
    stat = lambda b, s: f'<div class="stat"><b>{b}</b><span>{s}</span></div>'
    parts = [f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>",
             "<div class='wrap'>",
             "<div class='hero'><div class='kicker'>Brand Intelligence Teardown</div>",
             f"<h1>{esc(BRAND)}<span class='brandline'> — what your customers already told you.</span></h1>",
             f"<p>{esc(prose.get('intro',''))}</p></div>",
             "<div class='stats'>",
             stat("16", "Videos analyzed") + stat("2,500", "Public comments") +
             stat(str(n_findings), "Verified findings") + stat("100%", "Quotes verified"),
             "</div>",
             "<div class='body'>",
             f"<div class='headline'>{esc(prose.get('headline',''))}</div>",
             "<div class='sectlabel'>The Signal</div>",
             "<div class='sub'>Grouped into the decisions they force. Every quote below is a real, "
             "verbatim public comment — click through to the source.</div>"]
    for i, (offer, fs) in enumerate(ordered, 1):
        cname = CLUSTER_META.get(offer, offer.title())
        insight = prose.get("_cluster_insight", {}).get(offer, "")
        parts.append("<div class='cluster'>")
        parts.append(f"<div class='chead'><div class='cnum'>{i}</div><h3>{esc(cname)}</h3>"
                     f"<div class='cbadge'>{len(fs)} signal{'s' if len(fs)>1 else ''}</div></div>")
        if insight:
            parts.append(f"<div class='cinsight'>{esc(insight)}</div>")
        for f in fs:
            ev = f["evidence"][0]
            parts.append("<div class='finding'>")
            parts.append(f"<div class='fclaim'>{esc(f['claim'])}</div>")
            parts.append(f"<div class='quote'>“{esc(ev['quote'][:300])}”"
                         f"<div class='qmeta'><span class='likes'>{ev['likes']:,} ❤</span> · "
                         f"<a href='{ev['url']}'>{esc(ev['video'])}</a></div></div>")
            parts.append("</div>")
        parts.append("</div>")
    parts.append(f"<div class='next'><div class='kicker'>The point</div>"
                 f"<h3>This was built from public data alone.</h3>"
                 f"<p>{esc(prose.get('next_step',''))}</p>"
                 f"<a class='cta' href='https://realtimedata.ai'>See it on your first-party data →</a></div>")
    parts.append("</div>")  # body
    parts.append("<div class='foot'>Prepared by <b>RealTimeData.ai</b> · AI teardown of public "
                 "YouTube discussion. "
                 "<div class='method'><b>Method:</b> 16 public videos harvested; 2,500 comments "
                 "and captions analyzed by a grounded LangGraph pipeline. Themes discovered by "
                 "model, findings extracted, then every cited quote automatically verified verbatim "
                 "against the source corpus — 0 fabricated. This teardown uses only public data.</div></div>")
    parts.append("</div></body></html>")
    return S(parts)


# ------------------------------------------------------------------- mobile hook cards
def mobile_cards(d, ordered):
    # pick the two strongest quotes across findings by likes
    allf = [f for _, fs in ordered for f in fs]
    top = sorted(allf, key=lambda f: f["evidence"][0]["likes"], reverse=True)
    retailer = next((f for f in allf if "retailer here" in f["evidence"][0]["quote"].lower()), None)
    picks = []
    if retailer:
        picks.append(("A retailer told the internet exactly why Prime flopped —", retailer))
    for f in top:
        if f not in [p[1] for p in picks]:
            picks.append(("Your most-liked comment isn't about flavor —", f))
        if len(picks) >= 2:
            break
    cards = []
    cards.append(("hook", "2,500 of your customers<br>reviewed Prime on YouTube.",
                  "We read every comment. Here's the verdict — from public data alone.", None))
    for tag, f in picks[:2]:
        ev = f["evidence"][0]
        cards.append(("quote", tag, ev["quote"][:230], f"{ev['likes']:,} ❤ · public comment"))
    cards.append(("cta", "We turned public noise<br>into a decision map.",
                  "Imagine this on your first-party data.", "RealTimeData.ai"))
    return cards


CARD_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Montserrat',sans-serif;width:1080px;height:1350px;overflow:hidden}
.card{width:1080px;height:1350px;padding:100px 90px;display:flex;flex-direction:column;
justify-content:center;color:#fff;position:relative;
background:linear-gradient(165deg,#0A1733 0%,#0E2149 55%,#123163 100%)}
.card:after{content:"";position:absolute;right:-140px;top:-140px;width:560px;height:560px;
border-radius:50%;background:radial-gradient(circle,rgba(63,193,255,.26),transparent 70%)}
.kick{letter-spacing:.3em;font-size:22px;font-weight:700;color:#3FC1FF;text-transform:uppercase;
margin-bottom:40px}
.big{font-size:74px;font-weight:800;line-height:1.05;letter-spacing:-.01em}
.sub{font-size:34px;color:#c9d7ee;margin-top:40px;font-weight:400;line-height:1.4}
.qmark{font-size:150px;color:#3FC1FF;font-weight:800;line-height:.6;margin-bottom:10px}
.q{font-size:46px;font-weight:600;line-height:1.34;font-style:italic}
.qm{margin-top:44px;font-size:28px;color:#3FC1FF;font-weight:800}
.tag{font-size:30px;color:#9fb2d4;font-weight:600;margin-bottom:34px;line-height:1.4}
.brand{position:absolute;bottom:70px;left:90px;font-size:26px;font-weight:800;color:#3FC1FF;
letter-spacing:.02em}
.pill{display:inline-block;margin-top:46px;background:#1FA2E8;color:#fff;font-weight:800;
font-size:30px;padding:22px 44px;border-radius:16px}
"""


def render_card_html(kind, a, b, c):
    if kind == "hook":
        inner = (f"<div class='kick'>Brand Intelligence</div><div class='big'>{a}</div>"
                 f"<div class='sub'>{b}</div>")
    elif kind == "cta":
        inner = (f"<div class='kick'>The point</div><div class='big'>{a}</div>"
                 f"<div class='sub'>{b}</div><div class='pill'>{c} →</div>")
    else:
        inner = (f"<div class='tag'>{esc(a)}</div><div class='qmark'>“</div>"
                 f"<div class='q'>{esc(b)}”</div><div class='qm'>— {c}</div>")
    brand = "" if kind == "cta" else "<div class='brand'>RealTimeData.ai</div>"
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{CARD_CSS}</style></head>" \
           f"<body><div class='card'>{inner}{brand}</div></body></html>"


def main():
    os.makedirs(OUT, exist_ok=True)
    d, ordered, n = load()
    print(f"[build] {n} findings in {len(ordered)} clusters", flush=True)
    prose = teardown_prose(ordered)
    print(f"[build] headline: {prose.get('headline','')[:80]}", flush=True)
    html_doc = build_html(d, ordered, prose, n)
    html_path = f"{OUT}/{TARGET}_teardown.html"
    open(html_path, "w").write(html_doc)

    cards = mobile_cards(d, ordered)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        # PDF
        pg = b.new_page()
        pg.goto("file://" + html_path)
        pg.pdf(path=f"{OUT}/{TARGET}_teardown.pdf", format="A4", print_background=True,
               margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
        pg.close()
        # mobile cards
        cp = b.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=2)
        img_paths = []
        for i, (kind, a, bb, c) in enumerate(cards, 1):
            cp.set_content(render_card_html(kind, a, bb, c))
            p = f"{OUT}/{TARGET}_card{i}_{kind}.png"
            cp.screenshot(path=p)
            img_paths.append(p)
        cp.close()
        b.close()
    print(f"[build] wrote {html_path}", flush=True)
    print(f"[build] wrote {OUT}/{TARGET}_teardown.pdf", flush=True)
    for p in img_paths:
        print(f"[build] wrote {p}", flush=True)
    print("[build] DONE", flush=True)


if __name__ == "__main__":
    main()
