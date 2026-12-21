"""Daily trend research + topic database.

Once a day, Claude (with its web search tool) looks at what is working in the channel's niche and returns
scored, ORIGINAL premises. They are stored in the `topics` table; each video takes the best unused one,
and a premise is never used twice. Without an API key the factory simply skips research.
"""
import datetime as dt
import json
import os
import sqlite3
import time

from . import costs
from .themes import THEMES

PROMPT = """You are the research lead for a faceless YouTube/Instagram channel.
Niche: {niche}
Today is {today}. Use web search to look at what is trending right now in this niche and nearby ones
(TikTok/Shorts story formats, recurring hooks, popular settings, mysteries, seasonal moments, gaming culture).
Then invent {n} ORIGINAL video premises that ride those trends without copying anyone's story or characters.
Each premise must fit an "In this town..." mystery episode set in one of these town themes: {themes}.
Avoid these already-used premises:
{used}
Return ONLY JSON:
{{"trends": ["short notes on what you found, with the source site names"],
  "ideas": [{{"premise": "2-3 sentences: the town's strange rule, the secret, the twist",
             "theme": one of the themes, "hook": "the first line, starting 'In this town,'",
             "why": "why it should perform", "score": 1-10, "kind": "short" or "long" or "both"}}]}}"""


def _con(root):
    con = sqlite3.connect(os.path.join(root, "data", "factory.db"))
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS topics (id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL, day TEXT,"
                " premise TEXT, theme TEXT, hook TEXT, why TEXT, score REAL, kind TEXT, used_at REAL, used_by TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS research_runs (day TEXT PRIMARY KEY, created REAL, trends TEXT)")
    return con


def run(root, cfg, n=12, log=print, force=False):
    today = dt.date.today().isoformat()
    con = _con(root)
    if not force and con.execute("SELECT 1 FROM research_runs WHERE day=?", (today,)).fetchone():
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        log("  research skipped (no ANTHROPIC_API_KEY)")
        return 0
    costs.guard(root, cfg, "anthropic")
    import anthropic
    used = [r["premise"] for r in con.execute("SELECT premise FROM topics ORDER BY id DESC LIMIT 80")]
    rc = cfg.get("research", {})
    prompt = PROMPT.format(niche=rc.get("niche", "animated blocky-character mystery stories"), today=today, n=n,
                           themes=list(THEMES), used="\n".join(f"- {u[:140]}" for u in used) or "- (none)")
    client = anthropic.Anthropic()
    model = rc.get("model", cfg["story"].get("model", "claude-sonnet-5-5"))
    msg = client.messages.create(model=model, max_tokens=6000, messages=[{"role": "user", "content": prompt}],
                                 tools=[{"type": rc.get("web_search_tool", "web_search_20250305"), "name": "web_search",
                                         "max_uses": int(rc.get("max_searches", 6))}])
    costs.record_anthropic(root, cfg, model, msg.usage)
    searches = getattr(getattr(msg.usage, "server_tool_use", None), "web_search_requests", 0) or 0
    if searches:
        costs.record(root, "anthropic:web_search", searches * float(rc.get("usd_per_search", 0.01)), f"{searches} searches")
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    from .story import _extract_json
    data = _extract_json(text)
    added = 0
    for idea in data.get("ideas", []):
        if not idea.get("premise"):
            continue
        theme = idea.get("theme") if idea.get("theme") in THEMES else None
        con.execute("INSERT INTO topics(created,day,premise,theme,hook,why,score,kind) VALUES(?,?,?,?,?,?,?,?)",
                    (time.time(), today, idea["premise"], theme, idea.get("hook"), idea.get("why"),
                     float(idea.get("score", 5)), idea.get("kind", "both")))
        added += 1
    con.execute("INSERT OR REPLACE INTO research_runs(day,created,trends) VALUES(?,?,?)",
                (today, time.time(), json.dumps(data.get("trends", []))))
    con.commit()
    log(f"  research: {added} new ideas ({searches} web searches)")
    return added


def take(root, kind, used_by):
    """Best unused idea for 'short' or 'long' (or None). Marks it used."""
    con = _con(root)
    row = con.execute("SELECT * FROM topics WHERE used_at IS NULL AND (kind=? OR kind='both') ORDER BY score DESC, id DESC LIMIT 1",
                      (kind,)).fetchone()
    if not row:
        return None
    con.execute("UPDATE topics SET used_at=?, used_by=? WHERE id=?", (time.time(), used_by, row["id"]))
    con.commit()
    return dict(row)
