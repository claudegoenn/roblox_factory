"""Collect performance stats and learn what to make next.

learn() scores every video that is at least `min_age_hours` old, then writes data/strategy.json:
  - category_weights / hook_weights : the story engine samples categories and hook styles by these
  - top_hooks                       : best opening lines, shown to the LLM as style examples
  - length_window                   : the video length range that holds viewers best
  - best_hours                      : posting hours that performed best
  - explore_rate                    : share of videos that try something new (falls as data grows)
"""
import datetime as dt
import json
import math
import os
import time
from collections import defaultdict

from .db import DB


def collect(root, cfg, log=print):
    db = DB(os.path.join(root, "data", "factory.db"))
    posts = db.posts()
    by_platform = defaultdict(list)
    for p in posts:
        if p["remote_id"] and p["status"] not in ("failed",):
            by_platform[p["platform"]].append(p)
    if not posts:
        log("no published posts yet")
    if by_platform.get("youtube"):
        from .publish import youtube
        res = youtube.stats(root, [p["remote_id"] for p in by_platform["youtube"]])
        for p in by_platform["youtube"]:
            if p["remote_id"] in res:
                db.add_stats(p["video_id"], "youtube", res[p["remote_id"]])
        log(f"youtube: stats for {len(res)} videos")
    if by_platform.get("instagram"):
        from .publish import instagram
        res = instagram.stats([p["remote_id"] for p in by_platform["instagram"]], cfg["publishing"].get("instagram", {}))
        for p in by_platform["instagram"]:
            if p["remote_id"] in res:
                db.add_stats(p["video_id"], "instagram", res[p["remote_id"]])
        log(f"instagram: stats for {len(res)} reels")
    if by_platform.get("tiktok"):
        from .publish import tiktok
        # inbox uploads only get a public video id after you post them in the app: match by title
        vids = tiktok.recent_videos(root, 20)
        hist = {v["id"]: v for v in db.history(500)}
        for p in by_platform["tiktok"]:
            title = (hist.get(p["video_id"]) or {}).get("title", "")
            match = next((v for v in vids if title and title.lower()[:30] in (v.get("title") or "").lower()), None)
            if match:
                db.add_stats(p["video_id"], "tiktok", {"views": match.get("view_count"), "likes": match.get("like_count"),
                                                       "comments": match.get("comment_count"), "shares": match.get("share_count")})
        log(f"tiktok: checked {len(vids)} recent videos")


def _score(rows):
    """Combine views, retention and engagement into one number per video."""
    per_video = defaultdict(lambda: {"views": 0, "eng": 0, "ret": [], "meta": None})
    for r in rows:
        v = per_video[r["video_id"]]
        views = r.get("views") or 0
        v["views"] += views
        v["eng"] += sum((r.get(k) or 0) for k in ("likes", "comments", "shares", "saves"))
        if r.get("avg_view_pct"):
            v["ret"].append(r["avg_view_pct"] / 100.0)
        elif r.get("avg_view_sec") and r.get("duration"):
            v["ret"].append(min(1.5, r["avg_view_sec"] / r["duration"]))
        v["meta"] = r
    out = []
    for vid, v in per_video.items():
        if v["views"] <= 0:
            continue
        ret = sum(v["ret"]) / len(v["ret"]) if v["ret"] else 0.5
        eng = v["eng"] / v["views"]
        s = math.log10(v["views"] + 1) + 2.0 * ret + 10.0 * eng
        out.append({"video_id": vid, "score": s, "views": v["views"], "retention": ret, "engagement": eng, **{
            k: v["meta"].get(k) for k in ("title", "category", "hook_style", "hook", "duration", "posted_at", "mood")}})
    return out


def _weights(scored, key, prior=3.0):
    if not scored:
        return {}
    mean = sum(s["score"] for s in scored) / len(scored)
    groups = defaultdict(list)
    for s in scored:
        groups[s.get(key)].append(s["score"])
    w = {}
    for g, vals in groups.items():
        if g is None:
            continue
        shrunk = (sum(vals) + prior * mean) / (len(vals) + prior)  # small samples pulled to the mean
        w[g] = round(math.exp(2.0 * (shrunk - mean)), 3)
    return w


def learn(root, min_age_hours=48, log=print):
    db = DB(os.path.join(root, "data", "factory.db"))
    rows = [r for r in db.latest_stats() if (time.time() - (r.get("posted_at") or r.get("v_created") or 0)) > min_age_hours * 3600]
    scored = _score(rows)
    strat_path = os.path.join(root, "data", "strategy.json")
    if len(scored) < 3:
        log(f"only {len(scored)} videos with mature stats; need 3+ before adjusting strategy")
        return None
    scored.sort(key=lambda s: -s["score"])
    top = scored[: max(3, len(scored) // 4)]
    durs = [s["duration"] for s in top if s.get("duration")]
    hours = defaultdict(list)
    for s in scored:
        if s.get("posted_at"):
            hours[dt.datetime.fromtimestamp(s["posted_at"]).hour].append(s["score"])
    best_hours = sorted(hours, key=lambda h: -sum(hours[h]) / len(hours[h]))[:3]
    strategy = {
        "updated": dt.datetime.now().isoformat(timespec="seconds"),
        "videos_scored": len(scored),
        "category_weights": _weights(scored, "category"),
        "hook_weights": _weights(scored, "hook_style"),
        "top_hooks": [s["hook"] for s in top if s.get("hook")][:6],
        "length_window": [max(25, min(durs) - 3), min(60, max(durs) + 3)] if durs else None,
        "best_hours": best_hours,
        "explore_rate": round(max(0.15, 0.5 - len(scored) / 120), 2),
        "notes": f"Top videos average {sum(t['retention'] for t in top) / len(top):.0%} retention; "
                 f"best categories: {', '.join(k for k, _ in sorted(_weights(scored, 'category').items(), key=lambda x: -x[1])[:3])}.",
    }
    with open(strat_path, "w") as f:
        json.dump(strategy, f, indent=2)
    log(json.dumps(strategy, indent=2))
    return strategy


def report(root, log=print):
    db = DB(os.path.join(root, "data", "factory.db"))
    rows = db.latest_stats()
    if not rows:
        log("no stats yet: publish some videos, then run `python run.py stats`")
        return
    log(f"{'platform':10} {'views':>8} {'likes':>6} {'cmts':>5} {'shares':>6} {'ret%':>5}  title")
    for r in sorted(rows, key=lambda r: -(r.get("views") or 0)):
        ret = r.get("avg_view_pct") or ((r.get("avg_view_sec") or 0) / (r.get("duration") or 1) * 100)
        log(f"{r['platform']:10} {r.get('views') or 0:8d} {r.get('likes') or 0:6d} {r.get('comments') or 0:5d} "
            f"{r.get('shares') or 0:6d} {ret:5.0f}  {r['title'][:50]}")
