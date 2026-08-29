"""YouTube-intel harvester — SIGNAL PULL (comments + captions, NO GPU).

Given a brand's search angles, resolve the top creator videos discussing it and pull, per video:
  - metadata (title, channel, views, likes, upload date, url)
  - top comments (the primary voice-of-customer signal)
  - YouTube's own captions (manual preferred, else auto) as transcript context

Deliberately GPU-free: uses yt-dlp captions, not Whisper, so it never fights a running vLLM.
Stores one doc per video in Mongo  youtube_intel.<TARGET>  (SEPARATE from cigar_master).

Idempotent + resumable (skips video ids already stored with comments). Paced + polite.

Run:  .venv-python -m harvest            (TARGET/QUERIES/N below or via env)
Env:  YTI_TARGET (collection, default 'prime'), YTI_N (videos, default 15),
      YTI_MAX_COMMENTS (default 400), YTI_DELAY (sec between videos, default 6)
"""
from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone

from pymongo import MongoClient

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = HERE + "/work"
COOKIES = HERE + "/cookies.txt"

import sys

TARGET = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("YTI_TARGET", "prime"))
BRAND = (sys.argv[2] if len(sys.argv) > 2 else os.environ.get("YTI_BRAND", TARGET))
N = int(os.environ.get("YTI_N", "15"))
MAX_COMMENTS = int(os.environ.get("YTI_MAX_COMMENTS", "150"))  # top comments = highest signal
DELAY = int(os.environ.get("YTI_DELAY", "5"))
FETCH_TIMEOUT = int(os.environ.get("YTI_FETCH_TIMEOUT", "480"))  # per-video hard cap (sec)
MIN_DUR, MAX_DUR = 60, 3600            # skip <1min shorts and >1h streams/compilations

# Category-neutral angle templates → surface the WHOLE conversation for ANY brand, not just the
# fan bubble: reviews, skeptic/critique, value scrutiny, complaints, competitor comparison.
QUERY_TEMPLATES = [
    "{b} review",
    "{b} honest review",
    "is {b} worth it",
    "{b} problems",
    "{b} complaints",
    "{b} vs",
    "should you buy {b}",
    "{b} not worth it",
]
QUERIES = [t.format(b=BRAND) for t in QUERY_TEMPLATES]


def _coll():
    c = MongoClient("mongodb://127.0.0.1:27017").youtube_intel[TARGET]
    c.create_index("view_count")
    return c


def _resolve_videos():
    """Union of ytsearch angles → dedup by id → filter by duration → top N by views."""
    seen, cands = set(), []
    for q in QUERIES:
        cmd = ["yt-dlp", "--flat-playlist",
               "--print", "%(id)s\t%(view_count)s\t%(duration)s\t%(channel)s\t%(title)s",
               f"ytsearch10:{q}"]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        for line in r.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) < 5:
                continue
            vid, views, dur, chan, title = parts[0], parts[1], parts[2], parts[3], parts[4]
            if vid in seen:
                continue
            try:
                views_i = int(views) if views not in ("NA", "None", "") else 0
                dur_i = int(float(dur)) if dur not in ("NA", "None", "") else 0
            except ValueError:
                views_i, dur_i = 0, 0
            if dur_i and not (MIN_DUR <= dur_i <= MAX_DUR):
                continue
            seen.add(vid)
            cands.append({"id": vid, "view_count": views_i, "duration": dur_i,
                          "channel": chan, "title": title, "found_via": q})
        time.sleep(2)
    cands.sort(key=lambda x: x["view_count"], reverse=True)
    return cands[:N]


def _fetch_one(vid):
    """Download comments + info.json + captions for ONE video into WORK. Metadata only, no A/V."""
    for f in glob.glob(f"{WORK}/{vid}.*"):
        try:
            os.remove(f)
        except OSError:
            pass
    cmd = ["yt-dlp", "--skip-download",
           "--write-info-json", "--write-comments",
           "--write-subs", "--write-auto-subs",
           "--sub-langs", "en.*,en", "--sub-format", "vtt",
           "--extractor-args",
           f"youtube:max_comments={MAX_COMMENTS},all,20,10;comment_sort=top",
           "--sleep-requests", "1", "--retries", "3",
           "-o", f"{WORK}/%(id)s.%(ext)s"]
    if os.path.exists(COOKIES):
        cmd += ["--cookies", COOKIES]
    cmd.append(f"https://www.youtube.com/watch?v={vid}")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=FETCH_TIMEOUT)
    except subprocess.TimeoutExpired:
        return "TIMEOUT"        # too many comments to page in budget — skip, don't crash run
    out = (r.stderr + r.stdout).lower()
    if "rate-limited" in out or "429" in out:
        return "RATELIMIT"
    return None


_TAG = re.compile(r"<[^>]+>")


def _parse_vtt(path):
    """VTT → clean plain text: strip cues/timings/inline tags, dedup rolling-caption repeats."""
    lines, last = [], None
    try:
        raw = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return ""
    for line in raw.splitlines():
        line = line.strip()
        if not line or line == "WEBVTT" or "-->" in line:
            continue
        if line.isdigit() or line.startswith(("Kind:", "Language:", "NOTE")):
            continue
        line = _TAG.sub("", line).strip()
        if line and line != last:
            lines.append(line)
            last = line
    return " ".join(lines).strip()


def _caption_for(vid):
    subs = sorted(glob.glob(f"{WORK}/{vid}*.vtt"))
    manual = [s for s in subs if ".en." in s and "auto" not in s.lower()]
    chosen = (manual or subs)
    if not chosen:
        return "", "none"
    kind = "manual" if manual else "auto"
    return _parse_vtt(chosen[0]), kind


def _meta_for(vid):
    p = f"{WORK}/{vid}.info.json"
    if not os.path.exists(p):
        return {}
    try:
        d = json.load(open(p))
    except Exception:
        return {}
    comments = [{"author": c.get("author"), "text": c.get("text"),
                 "likes": c.get("like_count"), "time": c.get("_time_text"),
                 "id": c.get("id"), "parent": c.get("parent"),
                 "is_favorited": c.get("is_favorited")}
                for c in (d.get("comments") or [])]
    return {"title": d.get("title"), "description": d.get("description"),
            "channel": d.get("channel"), "channel_id": d.get("channel_id"),
            "upload_date": d.get("upload_date"), "duration": d.get("duration"),
            "view_count": d.get("view_count"), "like_count": d.get("like_count"),
            "comment_count": d.get("comment_count"),
            "url": d.get("webpage_url") or f"https://youtu.be/{vid}",
            "tags": d.get("tags") or [], "comments": comments}


def main():
    coll = _coll()
    print(f"[yti] target=youtube_intel.{TARGET}  resolving top {N} videos ...", flush=True)
    vids = _resolve_videos()
    print(f"[yti] chosen corpus ({len(vids)} videos):", flush=True)
    for v in vids:
        print(f"    {v['view_count']:>10,}  {v['id']}  {v['channel'][:22]:22} "
              f"{v['title'][:55]}", flush=True)

    done = skip = rl = 0
    for i, v in enumerate(vids, 1):
        vid = v["id"]
        if coll.find_one({"_id": vid, "n_comments": {"$gt": 0}}):
            skip += 1
            print(f"[yti] {i}/{len(vids)} {vid} already stored — skip", flush=True)
            continue
        try:
            res = _fetch_one(vid)
            if res == "RATELIMIT":
                rl += 1
                print(f"[yti] {i}/{len(vids)} {vid} rate-limited → backoff 90s", flush=True)
                time.sleep(90)
                continue
            if res == "TIMEOUT":
                print(f"[yti] {i}/{len(vids)} {vid} comment-fetch timed out "
                      f"(>{FETCH_TIMEOUT}s) — skip", flush=True)
                time.sleep(DELAY)
                continue
            meta = _meta_for(vid)
            if not meta:
                print(f"[yti] {i}/{len(vids)} {vid} no info.json (unavailable?) — skip", flush=True)
                time.sleep(DELAY)
                continue
            caption, cap_kind = _caption_for(vid)
            doc = {"_id": vid, "target": TARGET, "found_via": v["found_via"],
                   "transcript": caption, "transcript_source": cap_kind,
                   "n_comments": len(meta.get("comments") or []),
                   "harvested_at": datetime.now(timezone.utc).isoformat(), **meta}
            coll.replace_one({"_id": vid}, doc, upsert=True)
            done += 1
            print(f"[yti] {i}/{len(vids)} {vid} OK '{(meta.get('title') or '')[:45]}' "
                  f"{doc['n_comments']} comments, caption={cap_kind} "
                  f"({len(caption)} chars)", flush=True)
        except Exception as e:
            print(f"[yti] {i}/{len(vids)} {vid} ERROR {e!r} — skip", flush=True)
        finally:
            for f in glob.glob(f"{WORK}/{vid}*"):   # disk hygiene either way
                try:
                    os.remove(f)
                except OSError:
                    pass
        time.sleep(DELAY)

    total = coll.estimated_document_count()
    tot_comments = sum(d.get("n_comments", 0) for d in coll.find({}, {"n_comments": 1}))
    print(f"[yti] DONE: +{done} harvested, {skip} skipped, {rl} rate-limit hits. "
          f"youtube_intel.{TARGET} now {total} videos / {tot_comments} comments total.",
          flush=True)


if __name__ == "__main__":
    main()
