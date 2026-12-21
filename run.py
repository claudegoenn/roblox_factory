#!/usr/bin/env python3
"""Roblox-style story video factory: command-line entry point.

  python run.py make [-n 3] [--long]        make Shorts (or a 10-25 min long-form episode); nothing is uploaded
  python run.py cycle                       one autonomous cycle (what the server scheduler runs every few minutes)
  python run.py research                    run today's trend research now
  python run.py dashboard                   rebuild data/dashboard.html
  python run.py publish latest -p youtube --confirm
                                            upload one finished video now
  python run.py schedule latest -p youtube,instagram,tiktok --confirm
                                            put a video in the posting queue at the next free time slots
  python run.py worker                      post everything in the queue that is due (run every 15 min)
  python run.py daily [--publish]           make the day's videos; with --publish (and auto_publish: true) queue them
  python run.py auth youtube|tiktok         one-time sign-in
  python run.py stats                       pull views/retention/likes from every platform
  python run.py learn                       update data/strategy.json from the stats
  python run.py report                      print a performance table
"""
import argparse
import datetime as dt
import glob
import json
import os
import sys

import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)


def load_env():
    p = os.path.join(ROOT, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_cfg():
    with open(os.path.join(ROOT, "config.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve_dir(arg):
    if arg == "latest":
        dirs = sorted(glob.glob(os.path.join(ROOT, "output", "*", "*")))  # folders are date/time-stamped
        dirs = [d for d in dirs if os.path.exists(os.path.join(d, "video.mp4"))]
        if not dirs:
            sys.exit("no finished videos in output/")
        return dirs[-1]
    return os.path.abspath(arg)


# ------------------------------------------------------------------ posting
def post_one(cfg, vdir, platform, publish_at=None):
    from factory.db import DB
    db = DB(os.path.join(ROOT, "data", "factory.db"))
    meta = json.load(open(os.path.join(vdir, "metadata.json")))
    video = os.path.join(vdir, "video.mp4")
    vid = int(open(os.path.join(vdir, "video_id.txt")).read())
    pc = cfg["publishing"]
    try:
        if platform == "youtube":
            from factory.publish import youtube
            res = youtube.upload(ROOT, video, meta, pc.get("youtube", {}), publish_at=publish_at,
                                 thumbnail=os.path.join(vdir, "thumbnail.jpg"), captions=os.path.join(vdir, "captions.srt"))
        elif platform == "instagram":
            from factory.publish import instagram
            res = instagram.upload(video, meta, pc.get("instagram", {}))
        elif platform == "tiktok":
            from factory.publish import tiktok
            res = tiktok.upload(ROOT, video, meta, pc.get("tiktok", {}))
        else:
            raise ValueError(f"unknown platform {platform}")
    except Exception as e:
        db.add_post(vid, platform, None, None, "failed", publish_at, note=str(e)[:500])
        print(f"  {platform}: FAILED - {e}")
        return False
    db.add_post(vid, platform, res["remote_id"], res.get("url"), res["status"], publish_at)
    print(f"  {platform}: {res['status']} {res.get('url', '')}")
    if platform == "tiktok" and res["status"] == "uploaded_to_inbox":
        print("    -> open TikTok, tap the inbox notification, and post it (caption is in metadata.json)")
    return True


def queue_path():
    return os.path.join(ROOT, "data", "queue.json")


def load_queue():
    return json.load(open(queue_path())) if os.path.exists(queue_path()) else []


def save_queue(q):
    os.makedirs(os.path.dirname(queue_path()), exist_ok=True)
    json.dump(q, open(queue_path(), "w"), indent=2)


def next_slots(cfg, n, taken):
    """Next n free posting times from config post_times (or learned best hours)."""
    from factory.pipeline import load_strategy
    times = cfg["publishing"].get("post_times", ["17:30"])
    best = load_strategy(ROOT).get("best_hours")
    if best:
        times = [f"{h:02d}:30" for h in sorted(best)]
    slots, day = [], dt.date.today()
    now = dt.datetime.now()
    while len(slots) < n:
        for t in times:
            h, m = map(int, t.split(":"))
            s = dt.datetime.combine(day, dt.time(h, m))
            if s > now + dt.timedelta(minutes=20) and s.isoformat() not in taken:
                slots.append(s.isoformat())
                if len(slots) == n:
                    break
        day += dt.timedelta(days=1)
    return slots


def cmd_schedule(cfg, vdirs, platforms):
    q = load_queue()
    taken = {e["due"] for e in q}
    for vdir, slot in zip(vdirs, next_slots(cfg, len(vdirs), taken)):
        for p in platforms:
            q.append({"dir": vdir, "platform": p, "due": slot, "done": False})
        print(f"  queued {os.path.basename(vdir)} for {slot} on {', '.join(platforms)}")
    save_queue(q)


def cmd_worker(cfg):
    q = load_queue()
    now = dt.datetime.now()
    due = [e for e in q if not e["done"] and e.get("attempts", 0) < 3 and dt.datetime.fromisoformat(e["due"]) <= now]
    if not due:
        print("nothing due")
    for e in due:
        print(f"posting {os.path.basename(e['dir'])} -> {e['platform']}")
        e["done"] = post_one(cfg, e["dir"], e["platform"])
        e["attempts"] = e.get("attempts", 0) + 1
        e["attempted"] = now.isoformat(timespec="seconds")
    save_queue(q)


# ------------------------------------------------------------------ GitHub Actions mode
def cmd_ci(cfg):
    """One run = one Short: make it, quality-check it, post it to every platform, keep the database.
    GitHub runs this 3x a day (see .github/workflows/daily-shorts.yml). A failed run exits non-zero,
    so GitHub e-mails you."""
    import time as _t
    from factory import pipeline, qc, notify
    from factory.db import DB
    from factory.publish import base as pub
    cfg = dict(cfg)
    plan = cfg.get("daily_plan") or [cfg.get("format", "in_this_town")]
    slot = int(os.environ.get("SLOT", "1") or 1)
    cfg["format"] = plan[(slot - 1) % len(plan)]
    print(f"slot {slot}/{len(plan)}: format {cfg['format']}")
    r, ok, problems = None, False, []
    for attempt in range(2):
        if cfg["format"] == "satisfying":
            from factory import format_satisfying
            r = format_satisfying.make(cfg, ROOT)
        else:
            r = pipeline.make_video(cfg, ROOT, kind="short")
        ok, problems, info = qc.check(r["dir"], "short", cfg)
        if ok:
            break
        print(f"QC failed ({'; '.join(problems)}), rendering a new one")
    if not ok:
        notify.send("Short failed quality control", "; ".join(problems))
        sys.exit(1)
    meta = json.load(open(os.path.join(r["dir"], "metadata.json")))
    db = DB(os.path.join(ROOT, "data", "factory.db"))
    failures = []
    for plat in cfg["publishing"].get("platforms_short", ["youtube"]):
        p = pub.get(ROOT, cfg, plat)
        title = pub.title_for(plat, meta)
        try:
            existing = p.find_existing(title)
            if existing:
                print(f"  {plat}: already online ({existing}), skipping"); continue
            res = None
            for k in range(3):
                try:
                    res = p.upload(os.path.join(r["dir"], "video.mp4"), meta, captions=os.path.join(r["dir"], "captions.srt"))
                    break
                except (pub.QuotaError, pub.AuthError):
                    raise
                except Exception as e:
                    print(f"  {plat}: attempt {k + 1} failed: {e}")
                    _t.sleep(30 * (k + 1))
            if not res:
                raise RuntimeError("3 upload attempts failed")
            db.add_post(r["id"], plat, res["remote_id"], res.get("url"), res["status"])
            print(f"  {plat}: posted {res.get('url') or res['remote_id']}")
        except Exception as e:
            failures.append(f"{plat}: {e}")
            print(f"  {plat}: FAILED {e}")
    # videos are not kept in the repository; titles, scripts and stats are.
    # With publishing.save_video_for_download the file stays on the runner so the workflow can attach it
    # to the run (Actions -> run -> Artifacts) for manual posting, e.g. on TikTok.
    if cfg["publishing"].get("email_each_short"):
        try:
            from factory import mailer
            mailer.send_short(os.path.join(r["dir"], "video.mp4"), meta, slot=slot, total=len(plan),
                              fmt=cfg["format"], duration=float(info.get("duration", 60)))
        except Exception as e:
            print(f"  email FAILED: {e}")
            failures.append(f"email: {e}")
    if cfg["publishing"].get("save_video_for_download"):
        with open(os.path.join(r["dir"], "tiktok_caption.txt"), "w", encoding="utf-8") as f:
            f.write(meta.get("tiktok", {}).get("caption", ""))
    else:
        for fn in ("video.mp4",):
            try:
                os.remove(os.path.join(r["dir"], fn))
            except OSError:
                pass
    if failures:
        notify.send("Upload failed", "\n".join(failures))
        sys.exit(1)


# ------------------------------------------------------------------ main
def main():
    load_env()
    cfg = load_cfg()
    ap = argparse.ArgumentParser(description="Roblox-style story video factory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make"); m.add_argument("-n", "--count", type=int, default=1); m.add_argument("--seed", type=int)
    m.add_argument("--story", help="path to a story JSON to render instead of inventing one")
    m.add_argument("--long", action="store_true", help="make a 16:9 long-form episode")
    sub.add_parser("cycle"); sub.add_parser("research"); sub.add_parser("dashboard"); sub.add_parser("ci")
    for name in ("publish", "schedule"):
        p = sub.add_parser(name); p.add_argument("video", nargs="+", help="video folder(s) or 'latest'")
        p.add_argument("-p", "--platforms", default=",".join(cfg["publishing"].get("platforms", ["youtube"])))
        p.add_argument("--confirm", action="store_true", help="required: confirms you want this posted")
    d = sub.add_parser("daily"); d.add_argument("--publish", action="store_true")
    sub.add_parser("worker")
    a = sub.add_parser("auth"); a.add_argument("platform", choices=["youtube", "tiktok"])
    sub.add_parser("stats"); sub.add_parser("learn"); sub.add_parser("report")
    args = ap.parse_args()

    if args.cmd in ("make", "daily"):
        from factory import pipeline
        n = args.count if args.cmd == "make" else int(cfg["production"].get("videos_per_day", 3))
        story = json.load(open(args.story)) if args.cmd == "make" and args.story else None
        made = []
        for i in range(n):
            print(f"\n=== video {i + 1}/{n} ===")
            seed = (args.seed + i) if args.cmd == "make" and args.seed is not None else None
            made.append(pipeline.make_video(cfg, ROOT, seed=seed, story=story,
                                            kind="long" if args.cmd == "make" and args.long else "short"))
        print("\nfinished:")
        for r in made:
            print(f"  {r['duration']:.0f}s  {r['title']}\n        {r['video']}")
        if args.cmd == "daily" and args.publish:
            if not cfg["publishing"].get("auto_publish"):
                print("\nauto_publish is false in config.yaml: videos were NOT queued. Review them, then use `schedule`.")
            else:
                cmd_schedule(cfg, [r["dir"] for r in made], cfg["publishing"].get("platforms", ["youtube"]))
    elif args.cmd in ("publish", "schedule"):
        if not args.confirm:
            sys.exit("Add --confirm to post. Nothing was uploaded.")
        plats = [p.strip() for p in args.platforms.split(",") if p.strip()]
        dirs = [resolve_dir(v) for v in args.video]
        if args.cmd == "publish":
            for v in dirs:
                print(f"publishing {os.path.basename(v)}")
                for p in plats:
                    post_one(cfg, v, p)
        else:
            cmd_schedule(cfg, dirs, plats)
    elif args.cmd == "worker":
        cmd_worker(cfg)
    elif args.cmd == "ci":
        cmd_ci(cfg)
    elif args.cmd == "cycle":
        from factory import daily; print(daily.run_cycle(ROOT, cfg))
    elif args.cmd == "research":
        from factory import research; research.run(ROOT, cfg, force=True)
    elif args.cmd == "dashboard":
        from factory import dashboard; print(dashboard.write(ROOT, cfg))
    elif args.cmd == "auth":
        if args.platform == "youtube":
            from factory.publish import youtube; youtube.auth(ROOT)
        else:
            from factory.publish import tiktok; tiktok.auth(ROOT)
    elif args.cmd == "stats":
        from factory import analytics; analytics.collect(ROOT, cfg)
    elif args.cmd == "learn":
        from factory import analytics; analytics.learn(ROOT)
    elif args.cmd == "report":
        from factory import analytics; analytics.report(ROOT)


if __name__ == "__main__":
    main()
