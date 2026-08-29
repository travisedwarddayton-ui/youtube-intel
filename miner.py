"""YouTube-intel MINER — LangGraph that turns harvested comments into a grounded data/AI proposal.

Pipeline (real generate -> verify -> synthesize decomposition, not one LLM call):
  load -> discover_themes -> extract_findings(fan-out per theme) -> faithfulness_gate
       -> synthesize_proposal -> render

GENERAL by design: themes are LLM-discovered per target (no hardcoded buckets), so the same graph
runs on ANY brand's corpus. GROUNDED by design: every evidence quote is verified to exist verbatim
in the harvested comments; unverifiable findings are dropped, never shipped. Facts in the proposal
come from verified data; only connective prose (summary, framing, tiers, close) comes from the LLM.

Run:  .venv-python miner.py [target]        (target = mongo collection, default 'prime')
Env:  YTI_LLM (default http://127.0.0.1:8000/v1), YTI_MODEL (default qwen3-30b)
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from typing import TypedDict

import requests
from langgraph.graph import StateGraph, START, END
from pymongo import MongoClient

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = HERE + "/out"
LLM_URL = os.environ.get("YTI_LLM", "http://127.0.0.1:8000/v1")
MODEL = os.environ.get("YTI_MODEL", "qwen3-30b")
TARGET = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("YTI_TARGET", "prime"))

N_THEME_SAMPLE = 120     # top comments (by likes) shown to theme discovery
N_EXTRACT_POOL = 200     # numbered comment pool shared across per-theme extraction


# ----------------------------------------------------------------------------- LLM + parsing
def _chat(system, user, temperature=0.4, max_tokens=2000):
    r = requests.post(f"{LLM_URL}/chat/completions", timeout=240, json={
        "model": MODEL, "temperature": temperature, "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _json(text, want="array"):
    """Extract the first balanced JSON array/object from a model reply; robust to prose/fences."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    open_c, close_c = ("[", "]") if want == "array" else ("{", "}")
    i = text.find(open_c)
    if i < 0:
        return [] if want == "array" else {}
    depth, instr, esc = 0, False, False
    for j in range(i, len(text)):
        ch = text[j]
        if instr:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                instr = False
            continue
        if ch == '"':
            instr = True
        elif ch == open_c:
            depth += 1
        elif ch == close_c:
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[i:j + 1])
                except json.JSONDecodeError:
                    return [] if want == "array" else {}
    return [] if want == "array" else {}


def _norm(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


# ----------------------------------------------------------------------------- state
class S(TypedDict, total=False):
    target: str
    comments: list      # [{text, likes, video, url}] sorted by likes desc
    corpus_norm: str    # normalized concat of ALL comments (faithfulness haystack)
    videos: list
    themes: list        # [{name, description, business_relevance}]
    findings: list      # [{theme, claim, offer, evidence:[{quote,likes,video,url}]}]
    dropped: list
    prose: dict         # {executive_summary, opportunity, tiers, close}
    proposal_md: str


# ----------------------------------------------------------------------------- nodes
def load(state: S) -> S:
    coll = MongoClient("mongodb://127.0.0.1:27017").youtube_intel[state["target"]]
    seen, comments, videos = set(), [], []
    corpus_parts = []
    for d in coll.find({}):
        videos.append({"title": d.get("title"), "url": d.get("url"),
                       "views": d.get("view_count"), "channel": d.get("channel")})
        for cm in (d.get("comments") or []):
            t = (cm.get("text") or "").strip()
            if len(t) < 20:
                continue
            corpus_parts.append(_norm(t))
            key = _norm(t)[:80]
            if key in seen:
                continue
            seen.add(key)
            comments.append({"text": t, "likes": cm.get("likes") or 0,
                             "video": (d.get("title") or "")[:60], "url": d.get("url")})
    comments.sort(key=lambda x: x["likes"], reverse=True)
    print(f"[miner] loaded {len(comments)} unique comments, {len(videos)} videos", flush=True)
    return {"comments": comments, "videos": videos, "corpus_norm": " || ".join(corpus_parts)}


def discover_themes(state: S) -> S:
    tgt = state["target"]
    sample = "\n".join(f"- ({c['likes']}❤) {c['text'][:200]}"
                       for c in state["comments"][:N_THEME_SAMPLE])
    titles = "\n".join(f"- {v['title']}" for v in state["videos"])
    sys_p = ("You are a data/AI consultant analyzing public YouTube discussion about a brand to "
             "prepare a client proposal. You find the themes a decision-maker would pay to "
             "understand. You never invent; you reason only from the supplied comments.")
    usr = (f"Brand/target: {tgt}\n\nVideos in the corpus:\n{titles}\n\n"
           f"Top public comments (by likes):\n{sample}\n\n"
           "Identify 8-10 recurring THEMES that a decision-maker at this brand would care about — "
           "customer pains, product/positioning gaps, competitive dynamics, operational/channel "
           "problems, unmet demand, trust/brand-risk. Ground each ONLY in the comments above.\n"
           "CRITICAL: each theme must be MUTUALLY DISTINCT — a different angle, not a rewording. "
           "Do not produce two themes that would cite the same comment. Span different business "
           "functions (marketing, product, pricing, supply chain, customer trust, competition).\n"
           'Return ONLY a JSON array: [{"name": "...", "description": "one sentence", '
           '"business_relevance": "why a decision-maker cares"}]')
    themes = _json(_chat(sys_p, usr, temperature=0.5, max_tokens=1600), "array")
    themes = [t for t in themes if isinstance(t, dict) and t.get("name")][:10]
    print(f"[miner] discovered {len(themes)} themes: "
          f"{', '.join(t['name'] for t in themes)}", flush=True)
    return {"themes": themes}


def extract_findings(state: S) -> S:
    pool = state["comments"][:N_EXTRACT_POOL]
    numbered = "\n".join(f"[{i}] ({c['likes']}❤) {c['text'][:240]}" for i, c in enumerate(pool))
    sys_p = ("You extract proposal-grade findings from public comments. You cite ONLY the numbered "
             "comments given, copying quotes verbatim and referencing real indices. Never fabricate.")
    # Menu of distinct offer archetypes — the model must pick the BEST FIT, not default to sentiment.
    menu = ("voice-of-customer / sentiment pipeline | RAG support & FAQ automation bot | "
            "competitive-intelligence dashboard | demand-forecasting & inventory analytics | "
            "pricing & value-perception analytics | content/marketing performance analytics | "
            "product-insight & feature-request mining | retail-execution & availability monitoring | "
            "brand-risk early-warning system | churn/retention & loyalty modeling")
    findings = []
    for th in state["themes"]:
        usr = (f"THEME: {th['name']} — {th.get('description','')}\n\n"
               f"Numbered public comments about {state['target']}:\n{numbered}\n\n"
               f"For THIS theme produce:\n"
               f"- claim: one sharp sentence — the insight a consultant puts in a proposal\n"
               f"- data_ai_offer: pick the BEST-FIT system to BUILD from this menu and tailor it to "
               f"the theme (do NOT default to a sentiment dashboard if another fits better):\n"
               f"    {menu}\n"
               f"- evidence: 2-4 items, each an index + the EXACT quote from that comment. Choose "
               f"comments that evidence THIS theme specifically (not generic ones reused elsewhere).\n"
               'Return ONLY JSON: {"claim":"...","data_ai_offer":"...",'
               '"evidence":[{"index":N,"quote":"..."}]}')
        obj = _json(_chat(sys_p, usr, temperature=0.3, max_tokens=1200), "object")
        if not obj.get("claim"):
            continue
        ev = []
        for e in (obj.get("evidence") or []):
            idx = e.get("index")
            if isinstance(idx, int) and 0 <= idx < len(pool):
                c = pool[idx]
                ev.append({"quote": c["text"], "likes": c["likes"],
                           "video": c["video"], "url": c["url"], "model_quote": e.get("quote", "")})
        if ev:
            findings.append({"theme": th["name"], "claim": obj["claim"],
                             "offer": obj["data_ai_offer"], "evidence": ev})
    print(f"[miner] extracted {len(findings)} raw findings", flush=True)
    return {"findings": findings}


def faithfulness_gate(state: S) -> S:
    """Keep a finding only if its cited quote genuinely exists in the corpus; drop the rest."""
    corpus = state["corpus_norm"]
    used = set()          # quote keys already claimed by an earlier finding (global dedup)
    kept, dropped = [], []
    # process strongest-evidence findings first so they win contested quotes
    ordered = sorted(state["findings"],
                     key=lambda f: max((e["likes"] for e in f["evidence"]), default=0),
                     reverse=True)
    for f in ordered:
        good = []
        for e in f["evidence"]:
            # evidence text is the REAL comment (by index); confirm it's in the corpus haystack,
            # and that the model's own quote overlaps it (guards against index-spoofing).
            real_n = _norm(e["quote"])
            mq = _norm(e.get("model_quote", ""))
            in_corpus = real_n[:60] in corpus
            overlaps = (not mq) or mq[:30] in real_n or real_n[:30] in mq
            key = real_n[:80]
            if in_corpus and overlaps and key not in used:
                good.append({k: e[k] for k in ("quote", "likes", "video", "url")})
        if good:
            for e in good:
                used.add(_norm(e["quote"])[:80])
            f = {**f, "evidence": sorted(good, key=lambda x: x["likes"], reverse=True)}
            kept.append(f)
        else:
            dropped.append(f["claim"])   # redundant theme — all its evidence claimed elsewhere
    print(f"[miner] faithfulness: {len(kept)} verified, {len(dropped)} dropped "
          f"(redundant/unverifiable)", flush=True)
    return {"findings": kept, "dropped": dropped}


def synthesize_proposal(state: S) -> S:
    """LLM writes ONLY connective prose (summary/framing/tiers/close). Facts come from findings."""
    tgt = state["target"]
    fjson = json.dumps([{"theme": f["theme"], "claim": f["claim"], "offer": f["offer"],
                         "top_quote": f["evidence"][0]["quote"][:180]} for f in state["findings"]],
                       ensure_ascii=False, indent=1)
    offers = "; ".join(sorted({f["offer"][:80] for f in state["findings"]}))
    sys_p = ("You are a senior data/AI consultant writing a client proposal. Confident, specific, "
             "claim-making — no hedging, no 'we could possibly'. You write ONLY the connective "
             "sections; the findings and quotes are already proven and will be inserted verbatim. "
             "Do not invent statistics or facts beyond the findings provided.")
    usr = (f"Target client: {tgt}\n\nVERIFIED FINDINGS (grounded in public YouTube comments):\n"
           f"{fjson}\n\nCandidate offers surfaced: {offers}\n\n"
           "Write the proposal's connective prose as JSON with keys:\n"
           '- "executive_summary": 3-4 sentences. Lead with the wedge: we mined their PUBLIC '
           'YouTube footprint with AI and surfaced decision-grade signal, a fraction of what we\'d '
           'do with their first-party data.\n'
           '- "opportunity": 2 short paragraphs framing the gap between what customers are saying '
           "and what the brand is acting on.\n"
           '- "tiers": array of exactly 3 objects {"name","scope","outcome"} — an ascending '
           "engagement ladder (e.g. a fixed-fee diagnostic, a build, an ongoing partnership) that "
           "maps to the offers above.\n"
           '- "close": 2-3 sentences, direct call to action.\n'
           "Return ONLY the JSON object.")
    prose = _json(_chat(sys_p, usr, temperature=0.5, max_tokens=2200), "object")
    return {"prose": prose}


def render(state: S) -> S:
    tgt = state["target"].title()
    p = state.get("prose") or {}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    L = [f"# Engagement Proposal — {tgt}",
         f"*Prepared from an AI teardown of {len(state['videos'])} public YouTube videos and "
         f"their comment sections · {now}*", "",
         "## Executive Summary", p.get("executive_summary", ""), "",
         "## The Opportunity", p.get("opportunity", ""), "",
         "## What Your Audience Is Already Telling You",
         "*Every point below is grounded in a real public comment (verbatim, with its like count "
         "and source). These surfaced from public data alone.*", ""]
    for i, f in enumerate(state["findings"], 1):
        ev = f["evidence"][0]
        L += [f"### {i}. {f['claim']}",
              f"> “{ev['quote'][:400]}”  \n> — {ev['likes']:,}❤ · *{ev['video']}*",
              f"**What we'd build:** {f['offer']}", ""]
    L += ["## Engagement Ladder"]
    for t in (p.get("tiers") or []):
        L += [f"### {t.get('name','')}",
              f"**Scope:** {t.get('scope','')}  ",
              f"**Outcome:** {t.get('outcome','')}", ""]
    L += ["## Next Step", p.get("close", ""), "",
          "---", "### Evidence Appendix",
          "*All quotes below are verbatim from public YouTube comments and passed an automated "
          "faithfulness check against the source corpus.*", ""]
    for f in state["findings"]:
        L.append(f"**{f['theme']}**")
        for e in f["evidence"][:3]:
            L.append(f"- “{e['quote'][:220]}” — {e['likes']:,}❤ · [{e['video']}]({e['url']})")
        L.append("")
    md = "\n".join(L)

    os.makedirs(OUT, exist_ok=True)
    base = f"{OUT}/{state['target']}_proposal"
    open(base + ".md", "w").write(md)
    doc = {"_id": state["target"], "target": state["target"], "generated_at": now,
           "n_videos": len(state["videos"]), "findings": state["findings"],
           "dropped": state.get("dropped", []), "prose": p, "proposal_md": md}
    MongoClient("mongodb://127.0.0.1:27017").youtube_intel.proposals.replace_one(
        {"_id": state["target"]}, doc, upsert=True)
    print(f"[miner] wrote {base}.md ({len(md)} chars) + youtube_intel.proposals", flush=True)
    return {"proposal_md": md}


def build():
    g = StateGraph(S)
    for name, fn in [("load", load), ("discover_themes", discover_themes),
                     ("extract_findings", extract_findings),
                     ("faithfulness_gate", faithfulness_gate),
                     ("synthesize_proposal", synthesize_proposal), ("render", render)]:
        g.add_node(name, fn)
    g.add_edge(START, "load")
    g.add_edge("load", "discover_themes")
    g.add_edge("discover_themes", "extract_findings")
    g.add_edge("extract_findings", "faithfulness_gate")
    g.add_edge("faithfulness_gate", "synthesize_proposal")
    g.add_edge("synthesize_proposal", "render")
    g.add_edge("render", END)
    return g.compile()


if __name__ == "__main__":
    print(f"[miner] target={TARGET} model={MODEL}", flush=True)
    build().invoke({"target": TARGET})
    print("[miner] DONE", flush=True)
