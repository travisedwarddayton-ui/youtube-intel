"""Raw signal inspection — what voice-of-customer themes actually exist in the harvested
comments, grounded in real quotes + like counts. No LLM: keyword buckets + top-by-likes.
Purpose: decide whether the corpus is rich enough to anchor a data/AI proposal."""
import re
from collections import defaultdict
from pymongo import MongoClient

c = MongoClient("mongodb://127.0.0.1:27017").youtube_intel.prime
comments = []
for d in c.find({}, {"comments": 1, "title": 1}):
    for cm in (d.get("comments") or []):
        if cm.get("text"):
            comments.append({"text": cm["text"], "likes": cm.get("likes") or 0,
                             "vid": d.get("title", "")[:30]})
print(f"{len(comments)} comments across corpus\n")

BUCKETS = {
    "health/ingredients": r"\b(sugar|caffeine|healthy|unhealthy|ingredient|chemical|artificial|"
                          r"sweetener|sucralose|aspartame|calorie|electrolyte|hydrat|BPA|cancer|"
                          r"kidney|energy drink|mg)\b",
    "taste/flavor":       r"\b(taste|tastes|flavou?r|disgusting|delicious|gross|nasty|yummy|"
                          r"sweet|bitter|medicine|chemical taste|refreshing)\b",
    "price/value":        r"\b(price|expensive|overpriced|cheap|worth it|worth the|rip.?off|"
                          r"\$\d|scalp|resell|money grab|cash grab|robbery)\b",
    "availability":       r"\b(sold out|can'?t find|out of stock|restock|where.{0,10}buy|"
                          r"in stock|shelves|no.{0,6}stock|find.{0,6}anywhere)\b",
    "kids/marketing":     r"\b(kids|children|school|my son|my daughter|marketing|target|"
                          r"influencer|hype|clout)\b",
    "competitors":        r"\b(gatorade|powerade|lucozade|body ?armor|liquid death|"
                          r"celsius|red bull|monster|pedialyte|electrolit)\b",
    "sponsor/trust":      r"\b(scam|sponsor|paid|shill|selling out|money|billionaire|"
                          r"exploit|greedy|cash cow)\b",
}
counts, hits = defaultdict(int), defaultdict(list)
for cm in comments:
    t = cm["text"].lower()
    for name, pat in BUCKETS.items():
        if re.search(pat, t):
            counts[name] += 1
            hits[name].append(cm)

print("=== SIGNAL BUCKETS (share of 2.5k comments) ===")
for name in BUCKETS:
    print(f"  {name:22} {counts[name]:4}  ({100*counts[name]/len(comments):4.1f}%)")

for name in BUCKETS:
    print(f"\n===== {name.upper()} — top comments by likes =====")
    for cm in sorted(hits[name], key=lambda x: x["likes"], reverse=True)[:5]:
        txt = re.sub(r"\s+", " ", cm["text"])[:150]
        print(f"  [{cm['likes']:>6}❤]  {txt}")
