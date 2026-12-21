"""SQLite store for videos, posts and performance stats."""
import json
import os
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created REAL, title TEXT, category TEXT, hook_style TEXT, mood TEXT, hook TEXT,
  duration REAL, words INTEGER, lines INTEGER, path TEXT, fingerprint TEXT, template_id TEXT, source TEXT
);
CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id INTEGER, platform TEXT, remote_id TEXT, url TEXT, status TEXT,
  scheduled_for TEXT, posted_at REAL, note TEXT
);
CREATE TABLE IF NOT EXISTS stats (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id INTEGER, platform TEXT, fetched_at REAL,
  views INTEGER, likes INTEGER, comments INTEGER, shares INTEGER, saves INTEGER,
  avg_view_sec REAL, avg_view_pct REAL, subs_gained INTEGER, raw TEXT
);
"""


class DB:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        try:
            self.con.execute("ALTER TABLE videos ADD COLUMN theme TEXT")
            self.con.execute("ALTER TABLE videos ADD COLUMN format TEXT")
        except sqlite3.OperationalError:
            pass

    def add_video(self, story, path, duration):
        vid = self._insert_video(story, path, duration)
        self.con.execute("UPDATE videos SET theme=?, format=? WHERE id=?", (story.get("theme"), story.get("format", "classic"), vid))
        self.con.commit()
        return vid

    def _insert_video(self, story, path, duration):
        cur = self.con.execute(
            "INSERT INTO videos(created,title,category,hook_style,mood,hook,duration,words,lines,path,fingerprint,template_id,source)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (time.time(), story["title"], story["category"], story["hook_style"], story["mood"], story["lines"][0]["text"],
             duration, sum(len(l["text"].split()) for l in story["lines"]), len(story["lines"]), path,
             story.get("fingerprint"), story.get("template_id"), story.get("source")))
        self.con.commit()
        return cur.lastrowid

    def history(self, limit=200):
        rows = self.con.execute("SELECT * FROM videos ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    def video_by_path(self, path):
        r = self.con.execute("SELECT * FROM videos WHERE path=?", (os.path.abspath(path),)).fetchone()
        return dict(r) if r else None

    def add_post(self, video_id, platform, remote_id, url, status, scheduled_for=None, note=""):
        self.con.execute("INSERT INTO posts(video_id,platform,remote_id,url,status,scheduled_for,posted_at,note) VALUES(?,?,?,?,?,?,?,?)",
                         (video_id, platform, remote_id, url, status, scheduled_for, time.time(), note))
        self.con.commit()

    def posts(self, platform=None):
        q = "SELECT * FROM posts" + (" WHERE platform=?" if platform else "")
        return [dict(r) for r in self.con.execute(q, (platform,) if platform else ()).fetchall()]

    def add_stats(self, video_id, platform, s):
        self.con.execute("INSERT INTO stats(video_id,platform,fetched_at,views,likes,comments,shares,saves,avg_view_sec,avg_view_pct,subs_gained,raw)"
                         " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                         (video_id, platform, time.time(), s.get("views"), s.get("likes"), s.get("comments"), s.get("shares"),
                          s.get("saves"), s.get("avg_view_sec"), s.get("avg_view_pct"), s.get("subs_gained"), json.dumps(s)))
        self.con.commit()

    def latest_stats(self):
        q = """SELECT s.*, v.title, v.category, v.hook_style, v.mood, v.hook, v.duration, v.created AS v_created, p.posted_at
               FROM stats s JOIN videos v ON v.id = s.video_id
               LEFT JOIN posts p ON p.video_id = s.video_id AND p.platform = s.platform
               WHERE s.id IN (SELECT MAX(id) FROM stats GROUP BY video_id, platform)"""
        return [dict(r) for r in self.con.execute(q).fetchall()]
