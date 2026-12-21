"""Monitoring dashboard: a single self-refreshing HTML page written to data/dashboard.html after every cycle.
The scheduler can also serve it on a port (see scheduler.py). Read-only: nothing here needs to be operated."""
import datetime as dt
import html
import json
import os
import shutil
import sqlite3
import time

from . import costs


def _q(con, sql, args=()):
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    except sqlite3.OperationalError:
        return []


def _dir_size(p):
    tot = 0
    for dp, _, fs in os.walk(p):
        for f in fs:
            try:
                tot += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    return tot


def _badge(status):
    col = {"published": "#1f9d55", "ready": "#1f9d55", "scheduled": "#2b6cb0", "processing": "#2b6cb0", "rendered": "#2b6cb0",
           "rendering": "#b7791f", "pending": "#718096", "retry": "#b7791f", "verify": "#b7791f", "uploading": "#b7791f",
           "failed": "#c53030", "qc_failed": "#c53030"}.get(status, "#718096")
    return f'<span class="b" style="background:{col}">{html.escape(status)}</span>'


def write(root, cfg):
    con = sqlite3.connect(os.path.join(root, "data", "factory.db"))
    con.row_factory = sqlite3.Row
    from zoneinfo import ZoneInfo
    now = dt.datetime.now(ZoneInfo(cfg["publishing"].get("timezone", "Europe/Berlin")))
    today = now.date().isoformat()
    jobs = _q(con, "SELECT * FROM jobs WHERE day=? ORDER BY kind DESC, slot", (today,))
    ups = _q(con, "SELECT u.*, j.kind, j.slot, j.title, j.day FROM uploads u JOIN jobs j ON j.id=u.job_id "
                  "WHERE j.day>=? ORDER BY u.due", ((now.date() - dt.timedelta(days=1)).isoformat(),))
    failed = _q(con, "SELECT 'job' t, day, kind, slot, status, error, updated FROM jobs WHERE status IN ('failed','qc_failed') AND updated>? "
                     "UNION ALL SELECT 'upload', j.day, j.kind || ' ' || u.platform, j.slot, u.status, u.error, u.updated FROM uploads u "
                     "JOIN jobs j ON j.id=u.job_id WHERE u.status='failed' AND u.updated>? ORDER BY updated DESC",
                (time.time() - 7 * 86400, time.time() - 7 * 86400))
    stats = _q(con, "SELECT platform, SUM(views) v, SUM(likes) l, SUM(comments) c, SUM(shares) s, SUM(subs_gained) sg FROM stats "
                    "WHERE id IN (SELECT MAX(id) FROM stats GROUP BY video_id, platform) GROUP BY platform")
    events = _q(con, "SELECT * FROM events ORDER BY id DESC LIMIT 40")
    health = {}
    for area in ("publish", "produce", "research", "stats"):
        last_ok = _q(con, "SELECT MAX(ts) t FROM events WHERE area=? AND level='info'", (area,))
        last_err = _q(con, "SELECT MAX(ts) t, msg FROM events WHERE area=? AND level='error'", (area,))
        health[area] = (last_ok[0]["t"] if last_ok else None, last_err[0]["t"] if last_err else None, last_err[0]["msg"] if last_err else "")
    c = costs.totals(root)
    lim = cfg.get("costs", {})
    du = shutil.disk_usage(root)
    out_size = _dir_size(os.path.join(root, "output"))

    def ts(t):
        return dt.datetime.fromtimestamp(t, now.tzinfo).strftime("%d.%m %H:%M") if t else "never"

    produced = sum(1 for j in jobs if j["status"] in ("ready", "rendered"))
    published = sum(1 for u in ups if u["status"] == "published" and u["day"] == today and dt.datetime.fromisoformat(u["due"]) <= now)
    scheduled = sum(1 for u in ups if u["status"] == "published" and dt.datetime.fromisoformat(u["due"]) > now)
    upcoming = [u for u in ups if u["status"] != "published" and dt.datetime.fromisoformat(u["due"]) > now]
    tot_views = sum((s["v"] or 0) for s in stats)
    tot_eng = sum((s["l"] or 0) + (s["c"] or 0) + (s["s"] or 0) for s in stats)
    subs = sum((s["sg"] or 0) for s in stats)
    mode = cfg["publishing"].get("mode", "dry_run")

    rows_jobs = "".join(f"<tr><td>{j['kind']}</td><td>{j['slot']}</td><td>{_badge(j['status'])}</td><td>{html.escape(j['title'] or '')}</td>"
                        f"<td>{j['attempts']}</td><td class='err'>{html.escape((j['error'] or '')[:140])}</td></tr>" for j in jobs) \
        or "<tr><td colspan=6>No jobs yet today (production starts at " + cfg.get("production", {}).get("start_time", "01:30") + ")</td></tr>"
    rows_ups = "".join(f"<tr><td>{dt.datetime.fromisoformat(u['due']).strftime('%a %H:%M')}</td><td>{u['platform']}</td><td>{u['kind']} #{u['slot']}</td>"
                       f"<td>{_badge('scheduled' if u['status'] == 'published' and dt.datetime.fromisoformat(u['due']) > now else u['status'])}</td><td>{html.escape((u['title'] or '')[:60])}</td>"
                       f"<td>{('<a href=' + html.escape(u['url']) + '>link</a>') if u.get('url') and u['url'].startswith('http') else html.escape(u.get('remote_id') or '')}</td></tr>"
                       for u in ups) or "<tr><td colspan=6>Nothing scheduled yet</td></tr>"
    rows_fail = "".join(f"<tr><td>{f['day']}</td><td>{f['t']}</td><td>{html.escape(str(f['kind']))} #{f['slot']}</td><td>{_badge(f['status'])}</td>"
                        f"<td class='err'>{html.escape((f['error'] or '')[:200])}</td></tr>" for f in failed) or "<tr><td colspan=5>None in the last 7 days</td></tr>"
    rows_stats = "".join(f"<tr><td>{s['platform']}</td><td>{s['v'] or 0:,}</td><td>{s['l'] or 0:,}</td><td>{s['c'] or 0:,}</td><td>{s['s'] or 0:,}</td><td>{s['sg'] or 0:,}</td></tr>"
                         for s in stats) or "<tr><td colspan=6>No stats yet (collected nightly once uploads are live)</td></tr>"
    rows_health = "".join(f"<tr><td>{a}</td><td>{ts(ok)}</td><td>{ts(er)}</td><td class='err'>{html.escape((m or '')[:120]) if er and (not ok or er > ok) else ''}</td>"
                          f"<td>{'&#9888;' if er and (not ok or er > ok) else '&#10003;'}</td></tr>" for a, (ok, er, m) in health.items())
    rows_ev = "".join(f"<tr><td>{ts(e['ts'])}</td><td>{e['level']}</td><td>{e['area']}</td><td>{html.escape(e['msg'][:220])}</td></tr>" for e in events)

    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta http-equiv="refresh" content="60">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Factory dashboard</title>
<style>
body{{font:14px/1.45 -apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#f5f6f8;color:#1a202c}}
header{{background:#1a202c;color:#fff;padding:14px 22px;display:flex;justify-content:space-between;align-items:center}}
main{{padding:18px 22px;max-width:1280px;margin:auto}} h2{{font-size:15px;margin:22px 0 8px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px}}
.card{{background:#fff;border-radius:10px;padding:12px 14px;box-shadow:0 1px 2px #0001}} .card b{{font-size:22px;display:block}}
.card span{{color:#718096;font-size:12px}} table{{width:100%;border-collapse:collapse;background:#fff;border-radius:10px;overflow:hidden;box-shadow:0 1px 2px #0001}}
td,th{{padding:7px 10px;border-bottom:1px solid #edf0f3;text-align:left;vertical-align:top}} th{{background:#fafbfc;font-weight:600;font-size:12px;color:#4a5568}}
.b{{color:#fff;border-radius:999px;padding:1px 8px;font-size:12px}} .err{{color:#9b2c2c;font-size:12px}}
.mode{{background:{'#c53030' if mode == 'live' else '#b7791f'};padding:3px 10px;border-radius:6px;font-size:12px}}
</style></head><body>
<header><div><b>Story factory</b> &middot; {now:%A %d %B %Y, %H:%M} ({cfg['publishing'].get('timezone', 'Europe/Berlin')})</div>
<div class="mode">{'LIVE publishing' if mode == 'live' else 'DRY RUN (not posting to real accounts)'}{'' if cfg['publishing'].get('auto_publish') else ' &middot; auto-publish OFF'}</div></header>
<main>
<div class="cards">
<div class="card"><b>{produced}/{len(jobs) or 0}</b><span>videos produced today</span></div>
<div class="card"><b>{published}</b><span>placements published today</span></div>
<div class="card"><b>{len(upcoming) + scheduled}</b><span>upcoming ({scheduled} already scheduled on YouTube)</span></div>
<div class="card"><b>{len(failed)}</b><span>failures (7 days)</span></div>
<div class="card"><b>${c['today']:.2f}</b><span>spent today{f" / ${lim['daily_limit_usd']}" if lim.get('daily_limit_usd') is not None else ''}</span></div>
<div class="card"><b>${c['month']:.2f}</b><span>this month{f" / ${lim['monthly_limit_usd']}" if lim.get('monthly_limit_usd') is not None else ''} (+ hosting ~${lim.get('hosting_usd_per_month', 0)})</span></div>
<div class="card"><b>{tot_views:,}</b><span>total views</span></div>
<div class="card"><b>{(tot_eng / tot_views * 100) if tot_views else 0:.1f}%</b><span>engagement rate</span></div>
<div class="card"><b>{subs:+,}</b><span>subscribers gained</span></div>
<div class="card"><b>{du.used / du.total * 100:.0f}%</b><span>disk used ({out_size / 1e9:.1f} GB videos, {du.free / 1e9:.0f} GB free)</span></div>
</div>
<h2>Today's production</h2><table><tr><th>Type</th><th>#</th><th>Status</th><th>Title</th><th>Tries</th><th>Last error</th></tr>{rows_jobs}</table>
<h2>Publishing calendar</h2><table><tr><th>When</th><th>Platform</th><th>Video</th><th>Status</th><th>Title</th><th>Link / ID</th></tr>{rows_ups}</table>
<h2>Failures (last 7 days)</h2><table><tr><th>Day</th><th>What</th><th>Item</th><th>Status</th><th>Error</th></tr>{rows_fail}</table>
<h2>Performance</h2><table><tr><th>Platform</th><th>Views</th><th>Likes</th><th>Comments</th><th>Shares</th><th>Subs gained</th></tr>{rows_stats}</table>
<h2>API health</h2><table><tr><th>Area</th><th>Last success</th><th>Last error</th><th>Error</th><th></th></tr>{rows_health}</table>
<h2>Costs this month by service</h2><table><tr><th>Service</th><th>USD</th></tr>{''.join(f"<tr><td>{k}</td><td>${v:.2f}</td></tr>" for k, v in c['by_service'].items()) or '<tr><td colspan=2>No paid API calls yet</td></tr>'}</table>
<h2>Recent events</h2><table><tr><th>Time</th><th>Level</th><th>Area</th><th>Message</th></tr>{rows_ev}</table>
</main></body></html>"""
    path = os.path.join(root, "data", "dashboard.html")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(page)
    os.replace(path + ".tmp", path)
    con.close()
    return path
