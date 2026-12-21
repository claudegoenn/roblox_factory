"""The autonomous daily cycle.

run_cycle() is safe to call as often as you like (the scheduler calls it every few minutes). Each call:
  1. recovers from crashes (jobs stuck mid-render, uploads interrupted mid-flight)
  2. plans today's jobs (3 Shorts + 1 long-form) once, idempotently
  3. researches topics once a day
  4. renders whatever is still pending (one job per call, so the loop stays responsive)
  5. quality-checks renders; failures are re-rendered (max attempts) and never published
  6. publishes uploads whose time has come, with verification, retries, backoff and duplicate prevention
  7. pulls stats + learns once a day, cleans up old files, writes the dashboard, alerts on critical failures

Everything lives in data/factory.db, so a restart continues exactly where it stopped.
"""
import datetime as dt
import json
import os
import shutil
import sqlite3
import time
import traceback
from zoneinfo import ZoneInfo

from . import notify, qc, research
from .publish import base as pub

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, kind TEXT, slot INTEGER, status TEXT, attempts INTEGER DEFAULT 0,
  video_dir TEXT, video_id INTEGER, title TEXT, error TEXT, created REAL, updated REAL, UNIQUE(day, kind, slot));
CREATE TABLE IF NOT EXISTS uploads (
  id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, platform TEXT, status TEXT, due TEXT, attempts INTEGER DEFAULT 0,
  next_try REAL DEFAULT 0, remote_id TEXT, url TEXT, error TEXT, updated REAL, UNIQUE(job_id, platform));
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, level TEXT, area TEXT, msg TEXT);
CREATE TABLE IF NOT EXISTS daily_flags (day TEXT, flag TEXT, ts REAL, PRIMARY KEY(day, flag));
"""
BACKOFF = [300, 1800, 7200, 21600]  # 5 min, 30 min, 2 h, 6 h


class Store:
    def __init__(self, root):
        self.root = root
        os.makedirs(os.path.join(root, "data"), exist_ok=True)
        self.con = sqlite3.connect(os.path.join(root, "data", "factory.db"), timeout=30)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.executescript(SCHEMA)

    def q(self, sql, args=()):
        return [dict(r) for r in self.con.execute(sql, args).fetchall()]

    def x(self, sql, args=()):
        cur = self.con.execute(sql, args)
        self.con.commit()
        return cur

    def event(self, level, area, msg):
        self.x("INSERT INTO events(ts,level,area,msg) VALUES(?,?,?,?)", (time.time(), level, area, msg[:2000]))
        print(f"[{dt.datetime.now():%H:%M:%S}] {level.upper():5} {area}: {msg}", flush=True)

    def flag(self, day, name):
        return bool(self.q("SELECT 1 FROM daily_flags WHERE day=? AND flag=?", (day, name)))

    def set_flag(self, day, name):
        self.x("INSERT OR REPLACE INTO daily_flags(day,flag,ts) VALUES(?,?,?)", (day, name, time.time()))


def tz(cfg):
    return ZoneInfo(cfg["publishing"].get("timezone", "Europe/Berlin"))


def now_local(cfg):
    return dt.datetime.now(tz(cfg))


# ------------------------------------------------------------------ 1. recovery
def recover(store, cfg):
    stale = time.time() - float(cfg.get("production", {}).get("stale_render_hours", 3)) * 3600
    for j in store.q("SELECT * FROM jobs WHERE status='rendering' AND updated<?", (stale,)):
        store.x("UPDATE jobs SET status='pending', updated=? WHERE id=?", (time.time(), j["id"]))
        store.event("warn", "recover", f"job {j['id']} ({j['kind']} #{j['slot']}) was interrupted while rendering; restarting it")
    for u in store.q("SELECT * FROM uploads WHERE status='uploading'"):
        # we can't know if the upload finished before the crash: check the platform instead of re-uploading
        store.x("UPDATE uploads SET status='verify', updated=? WHERE id=?", (time.time(), u["id"]))
        store.event("warn", "recover", f"upload {u['id']} ({u['platform']}) was interrupted; will verify before retrying")


# ------------------------------------------------------------------ 2. plan
def plan_day(store, cfg, day):
    p = cfg.get("production", {})
    n_short, n_long = int(p.get("shorts_per_day", 3)), int(p.get("long_per_day", 1))
    for kind, n in (("short", n_short), ("long", n_long)):
        for slot in range(1, n + 1):
            store.x("INSERT OR IGNORE INTO jobs(day,kind,slot,status,created,updated) VALUES(?,?,?,?,?,?)",
                    (day, kind, slot, "pending", time.time(), time.time()))


def slot_time(cfg, day, kind, slot, platform):
    cal = cfg["publishing"].get("calendar", {})
    key = f"{platform}_{kind}"
    times = cal.get(key) or cal.get(f"youtube_{kind}") or ["18:00"]
    hhmm = times[(slot - 1) % len(times)]
    h, m = map(int, hhmm.split(":"))
    d = dt.date.fromisoformat(day)
    return dt.datetime(d.year, d.month, d.day, h, m, tzinfo=tz(cfg))


# ------------------------------------------------------------------ 4. produce
def produce_one(store, cfg, root, day, log):
    pmax = int(cfg.get("production", {}).get("max_attempts", 3))
    jobs = store.q("SELECT * FROM jobs WHERE day=? AND status='pending' AND attempts<? ORDER BY kind DESC, slot", (day, pmax))
    # Shorts first (kind DESC puts 'short' before 'long'), they publish earlier in the day
    if not jobs:
        return False
    j = jobs[0]
    store.x("UPDATE jobs SET status='rendering', attempts=attempts+1, updated=? WHERE id=?", (time.time(), j["id"]))
    store.event("info", "produce", f"rendering {j['kind']} #{j['slot']} for {day} (attempt {j['attempts'] + 1})")
    try:
        from .pipeline import make_video
        idea = research.take(root, j["kind"], f"job{j['id']}")
        out = os.path.join(root, "output", day, f"{j['kind']}_{j['slot']}")
        if os.path.exists(out):
            shutil.rmtree(out)
        r = make_video(cfg, root, seed=int(time.time()) % 100000, log=log, kind=j["kind"], idea=idea, outdir=out)
        store.x("UPDATE jobs SET status='rendered', video_dir=?, video_id=?, title=?, error=NULL, updated=? WHERE id=?",
                (r["dir"], r["id"], r["title"], time.time(), j["id"]))
        store.event("info", "produce", f"rendered {j['kind']} #{j['slot']}: \"{r['title']}\" ({r['duration']:.0f}s)")
    except Exception as e:
        err = f"{type(e).__name__}: {e}"
        failed = j["attempts"] + 1 >= pmax
        store.x("UPDATE jobs SET status=?, error=?, updated=? WHERE id=?", ("failed" if failed else "pending", err[:1500], time.time(), j["id"]))
        store.event("error", "produce", f"{j['kind']} #{j['slot']} failed: {err}\n{traceback.format_exc()[-1500:]}")
        if failed:
            notify.send("Video production failed", f"{day} {j['kind']} #{j['slot']} failed {pmax} times: {err}")
    return True


# ------------------------------------------------------------------ 5. quality control
def run_qc(store, cfg, day):
    pmax = int(cfg.get("production", {}).get("max_attempts", 3))
    for j in store.q("SELECT * FROM jobs WHERE day=? AND status='rendered'", (day,)):
        ok, problems, info = qc.check(j["video_dir"], j["kind"], cfg)
        with open(os.path.join(j["video_dir"], "qc.json"), "w") as f:
            json.dump({"ok": ok, "problems": problems, "info": info}, f, indent=2)
        if ok:
            store.x("UPDATE jobs SET status='ready', updated=? WHERE id=?", (time.time(), j["id"]))
            platforms = cfg["publishing"].get("platforms_" + j["kind"], ["youtube"])
            for plat in platforms:
                due = slot_time(cfg, day, j["kind"], j["slot"], plat)
                store.x("INSERT OR IGNORE INTO uploads(job_id,platform,status,due,updated) VALUES(?,?,?,?,?)",
                        (j["id"], plat, "pending", due.isoformat(), time.time()))
            store.event("info", "qc", f"{j['kind']} #{j['slot']} passed QC ({info.get('duration', 0):.0f}s, {info.get('mean_volume_db')} dB)")
        else:
            again = j["attempts"] < pmax
            store.x("UPDATE jobs SET status=?, error=?, updated=? WHERE id=?",
                    ("pending" if again else "qc_failed", "; ".join(problems), time.time(), j["id"]))
            store.event("warn" if again else "error", "qc", f"{j['kind']} #{j['slot']} failed QC: {'; '.join(problems)}"
                        + (" -> re-rendering" if again else " -> NOT published"))
            if not again:
                notify.send("Video failed quality control", f"{day} {j['kind']} #{j['slot']}: {'; '.join(problems)}")


# ------------------------------------------------------------------ 6. publish
def publish_due(store, cfg, root):
    if not cfg["publishing"].get("auto_publish", False):
        return
    now = now_local(cfg)
    lead = dt.timedelta(minutes=int(cfg["publishing"].get("youtube_schedule_lead_minutes", 0)))
    rows = store.q("SELECT u.*, j.video_dir, j.kind, j.slot, j.day FROM uploads u JOIN jobs j ON j.id=u.job_id "
                   "WHERE u.status IN ('pending','verify','retry','processing') AND u.next_try<=?", (time.time(),))
    for u in rows:
        due = dt.datetime.fromisoformat(u["due"])
        schedule_ahead = u["platform"] == "youtube" and cfg["publishing"].get("youtube", {}).get("use_publish_at", True)
        if u["status"] in ("pending", "retry") and not schedule_ahead and now < due - lead:
            continue
        if u["status"] in ("pending", "retry") and schedule_ahead and now < due - dt.timedelta(hours=20):
            continue  # don't upload more than ~a day ahead
        publish_one(store, cfg, root, u, due, schedule_ahead and now < due)


def publish_one(store, cfg, root, u, due, use_publish_at):
    p = pub.get(root, cfg, u["platform"])
    meta = json.load(open(os.path.join(u["video_dir"], "metadata.json")))
    title = pub.title_for(u["platform"], meta)
    try:
        # verification path (after a crash, or processing check)
        if u["status"] in ("verify", "processing"):
            rid = u["remote_id"] or p.find_existing(title)
            if rid:
                st = p.verify(rid)
                if st == "ok":
                    store.x("UPDATE uploads SET status='published', remote_id=?, updated=? WHERE id=?", (rid, time.time(), u["id"]))
                    store.event("info", "publish", f"verified {u['platform']} upload {rid} ({title[:50]})")
                    return
                if st == "processing":
                    store.x("UPDATE uploads SET status='processing', remote_id=?, next_try=?, updated=? WHERE id=?",
                            (rid, time.time() + 600, time.time(), u["id"]))
                    return
            store.x("UPDATE uploads SET status='retry', updated=? WHERE id=?", (time.time(), u["id"]))
            u["status"] = "retry"
        # duplicate prevention: never upload a title that is already on the channel
        existing = p.find_existing(title)
        if existing:
            store.x("UPDATE uploads SET status='published', remote_id=?, updated=? WHERE id=?", (existing, time.time(), u["id"]))
            store.event("warn", "publish", f"{u['platform']} already had \"{title[:50]}\" ({existing}); not uploading again")
            return
        store.x("UPDATE uploads SET status='uploading', attempts=attempts+1, updated=? WHERE id=?", (time.time(), u["id"]))
        publish_at = due.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if use_publish_at else None
        res = p.upload(os.path.join(u["video_dir"], "video.mp4"), meta,
                       thumbnail=os.path.join(u["video_dir"], "thumbnail.jpg") if u["kind"] == "long" else None,
                       captions=os.path.join(u["video_dir"], "captions.srt"), publish_at=publish_at)
        store.x("UPDATE uploads SET status='processing', remote_id=?, url=?, next_try=?, error=NULL, updated=? WHERE id=?",
                (res["remote_id"], res.get("url"), time.time() + 60, time.time(), u["id"]))
        store.event("info", "publish", f"{u['platform']}: uploaded {u['kind']} #{u['slot']} -> {res['remote_id']}"
                    + (f" (goes public {due:%H:%M})" if publish_at else ""))
        if pub.DryRunPublisher.__name__ == type(p).__name__:
            store.x("UPDATE uploads SET status='published', updated=? WHERE id=?", (time.time(), u["id"]))
    except pub.QuotaError as e:
        store.x("UPDATE uploads SET status='retry', next_try=?, error=?, updated=? WHERE id=?",
                (time.time() + 3600, f"quota: {e}"[:1000], time.time(), u["id"]))
        store.event("warn", "publish", f"{u['platform']} rate limit/quota, retrying in 1 h: {e}")
    except pub.AuthError as e:
        store.x("UPDATE uploads SET status='retry', next_try=?, error=?, updated=? WHERE id=?",
                (time.time() + 6 * 3600, f"auth: {e}"[:1000], time.time(), u["id"]))
        store.event("error", "publish", f"{u['platform']} needs re-authorisation: {e}")
        if not store.flag(dt.date.today().isoformat(), f"auth_{u['platform']}"):
            store.set_flag(dt.date.today().isoformat(), f"auth_{u['platform']}")
            notify.send(f"{u['platform']} login expired", "Run the auth step once (see README: 'Re-authorise'). Uploads are paused for this platform.")
    except Exception as e:
        n = u["attempts"] + 1
        maxa = int(cfg["publishing"].get("max_upload_attempts", 5))
        status = "failed" if n >= maxa else "retry"
        store.x("UPDATE uploads SET status=?, next_try=?, error=?, updated=? WHERE id=?",
                (status, time.time() + BACKOFF[min(n - 1, len(BACKOFF) - 1)], str(e)[:1000], time.time(), u["id"]))
        store.event("error" if status == "failed" else "warn", "publish", f"{u['platform']} upload failed (attempt {n}): {e}")
        if status == "failed":
            notify.send("Upload failed", f"{u['platform']} {u['kind']} #{u['slot']} failed {maxa} times: {e}")


# ------------------------------------------------------------------ 7. housekeeping
def cleanup(store, cfg, root):
    keep = int(cfg.get("storage", {}).get("keep_videos_days", 14))
    cutoff = dt.date.today() - dt.timedelta(days=keep)
    out = os.path.join(root, "output")
    freed = 0
    for d in sorted(os.listdir(out)) if os.path.isdir(out) else []:
        try:
            day = dt.date.fromisoformat(d)
        except ValueError:
            continue
        if day < cutoff:
            for dirpath, _, files in os.walk(os.path.join(out, d)):
                for fn in files:
                    if fn.endswith((".mp4", ".wav", ".png")) or "_work" in dirpath:
                        fp = os.path.join(dirpath, fn)
                        freed += os.path.getsize(fp)
                        os.remove(fp)
    for w in [os.path.join(dp, x) for dp, dirs, _ in os.walk(out) for x in dirs if x == "_work"]:
        shutil.rmtree(w, ignore_errors=True)
    du = shutil.disk_usage(root)
    pct = du.used / du.total * 100
    if freed:
        store.event("info", "storage", f"freed {freed / 1e9:.2f} GB of videos older than {keep} days (metadata kept)")
    if pct > float(cfg.get("storage", {}).get("alert_percent", 85)):
        store.event("error", "storage", f"disk {pct:.0f}% full")
        if not store.flag(dt.date.today().isoformat(), "disk"):
            store.set_flag(dt.date.today().isoformat(), "disk")
            notify.send("Disk almost full", f"Server disk is {pct:.0f}% full.")


def daily_stats(store, cfg, root, day):
    if store.flag(day, "stats") or cfg["publishing"].get("mode", "dry_run") != "live":
        return
    try:
        from . import analytics
        analytics.collect(root, cfg, log=lambda m: store.event("info", "stats", m))
        analytics.learn(root, log=lambda m: None)
    except Exception as e:
        store.event("warn", "stats", f"stats collection failed: {e}")
    store.set_flag(day, "stats")


def _publish_rows_to_db(store, root):
    """Mirror orchestrator uploads into the analytics posts table (once each)."""
    from .db import DB
    db = DB(os.path.join(root, "data", "factory.db"))
    have = {(p["video_id"], p["platform"]) for p in db.posts()}
    for u in store.q("SELECT u.*, j.video_id FROM uploads u JOIN jobs j ON j.id=u.job_id WHERE u.status='published'"):
        if (u["video_id"], u["platform"]) not in have and u["remote_id"]:
            db.add_post(u["video_id"], u["platform"], u["remote_id"], u["url"], "published", u["due"])


# ------------------------------------------------------------------ the cycle
def run_cycle(root, cfg, log=print, produce=True):
    store = Store(root)
    now = now_local(cfg)
    day = now.date().isoformat()
    recover(store, cfg)
    start = cfg.get("production", {}).get("start_time", "01:30")
    h, m = map(int, start.split(":"))
    if (now.hour, now.minute) >= (h, m):
        plan_day(store, cfg, day)
        if not store.flag(day, "research"):
            try:
                research.run(root, cfg, log=lambda s: store.event("info", "research", s.strip()))
            except Exception as e:
                store.event("warn", "research", f"research failed, using story engine defaults: {e}")
            store.set_flag(day, "research")
    run_qc(store, cfg, day)
    publish_due(store, cfg, root)
    if produce:
        produce_one(store, cfg, root, day, log)
        run_qc(store, cfg, day)
        publish_due(store, cfg, root)
    _publish_rows_to_db(store, root)
    if now.hour >= int(cfg.get("production", {}).get("stats_hour", 23)):
        daily_stats(store, cfg, root, day)
    if not store.flag(day, "cleanup"):
        cleanup(store, cfg, root)
        store.set_flag(day, "cleanup")
    try:
        from . import dashboard
        dashboard.write(root, cfg)
    except Exception as e:
        store.event("warn", "dashboard", f"dashboard failed: {e}")
    pending = store.q("SELECT COUNT(*) n FROM jobs WHERE day=? AND status IN ('pending','rendering','rendered')", (day,))[0]["n"]
    return {"day": day, "pending_jobs": pending}
