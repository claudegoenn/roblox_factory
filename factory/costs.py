"""API cost tracking with daily / monthly spending caps.

Every paid call records its cost; guard() refuses a call once a cap is reached, and the pipeline then
falls back to free options (offline stories, Kokoro voice) or skips the job.
Prices live in config.yaml (costs.prices) so you can update them when providers change rates.
"""
import datetime as dt
import os
import sqlite3
import time


class BudgetExceeded(RuntimeError):
    pass


def _con(root):
    p = os.path.join(root, "data", "factory.db")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE IF NOT EXISTS costs (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, day TEXT, month TEXT,"
                " service TEXT, usd REAL, note TEXT)")
    return con


def record(root, service, usd, note=""):
    now = dt.datetime.now()
    con = _con(root)
    con.execute("INSERT INTO costs(ts,day,month,service,usd,note) VALUES(?,?,?,?,?,?)",
                (time.time(), now.strftime("%Y-%m-%d"), now.strftime("%Y-%m"), service, float(usd), note))
    con.commit()
    con.close()


def totals(root):
    now = dt.datetime.now()
    con = _con(root)
    d = con.execute("SELECT COALESCE(SUM(usd),0) FROM costs WHERE day=?", (now.strftime("%Y-%m-%d"),)).fetchone()[0]
    m = con.execute("SELECT COALESCE(SUM(usd),0) FROM costs WHERE month=?", (now.strftime("%Y-%m"),)).fetchone()[0]
    by = dict(con.execute("SELECT service, SUM(usd) FROM costs WHERE month=? GROUP BY service", (now.strftime("%Y-%m"),)).fetchall())
    con.close()
    return {"today": round(d, 4), "month": round(m, 4), "by_service": by}


def guard(root, cfg, service=""):
    c = cfg.get("costs", {})
    t = totals(root)
    if c.get("daily_limit_usd") is not None and t["today"] >= float(c["daily_limit_usd"]):
        raise BudgetExceeded(f"daily limit ${c['daily_limit_usd']} reached (${t['today']:.2f} spent today)")
    if c.get("monthly_limit_usd") is not None and t["month"] >= float(c["monthly_limit_usd"]):
        raise BudgetExceeded(f"monthly limit ${c['monthly_limit_usd']} reached (${t['month']:.2f} this month)")


def record_anthropic(root, cfg, model, usage):
    prices = cfg.get("costs", {}).get("prices", {}).get("anthropic", {})
    p = prices.get(model) or prices.get("default") or {"input": 2.0, "output": 10.0}
    usd = (getattr(usage, "input_tokens", 0) * p["input"] + getattr(usage, "output_tokens", 0) * p["output"]) / 1e6
    record(root, "anthropic", usd, f"{model} in={getattr(usage, 'input_tokens', 0)} out={getattr(usage, 'output_tokens', 0)}")
    return usd


def record_tts(root, cfg, engine, chars):
    per_k = cfg.get("costs", {}).get("prices", {}).get("tts_per_1k_chars", {}).get(engine)
    if per_k:
        record(root, f"tts:{engine}", chars / 1000.0 * float(per_k), f"{chars} chars")
