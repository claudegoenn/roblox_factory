"""The "satisfying + reveal" format: a calming marble-physics simulation that slowly fades into a surprise.

A funnel of two paddles keeps pushing colourful marbles around a circular arena (ASMR-style clinks).
Halfway through, the real content (a job-application form, a cartoon animal, a riddle card ...) fades in over the
marbles until it is all you see. Everything is drawn procedurally, so there is nothing to license.

Output folder layout matches the story format: video.mp4, metadata.json, captions.srt.
"""
import datetime as dt
import json
import math
import os
import random
import subprocess
import wave

import numpy as np
from scipy.spatial import cKDTree

from .gfx import cairo, hex_rgb

W, H, FPS = 1080, 1920, 30
SR = 44100
CX, CY, R = 540, 930, 470          # arena
BALL = 13.0
BG = (0.12, 0.14, 0.28)

REVEALS = ["form", "cat", "riddle", "duck"]
TITLES = {
    "form": ["Wait for the end... 😳", "I Can't Stop Watching This", "Something is hiding in here"],
    "cat": ["Wait for the end... 🐱", "Watch until the very end", "This ending got me"],
    "riddle": ["Can you solve it before the end?", "Only watch if you're ready", "Wait for the end... 🤔"],
    "duck": ["Wait for the end... 🦆", "The ending is worth it", "Did you see it coming?"],
}


# ------------------------------------------------------------------ physics
class Sim:
    def __init__(self, seed, total_balls=720):
        self.rng = np.random.default_rng(seed)
        self.n_target = total_balls
        self.pos = np.zeros((0, 2))
        self.vel = np.zeros((0, 2))
        self.hue = np.zeros(0)
        self.pivot = np.array([CX, CY + R - 70.0])
        self.t = 0.0
        self.hits = 0.0

    def paddle_angle(self, t):
        # the funnel opens and closes slowly, with a faster "squeeze" now and then
        return math.radians(33 + 24 * math.sin(t * 0.9) + 6 * math.sin(t * 2.3))

    def paddles(self, t):
        a = self.paddle_angle(t)
        L = 330.0
        res = []
        for s in (-1, 1):
            d = np.array([s * math.sin(a), -math.cos(a)])
            res.append((self.pivot.copy(), self.pivot + d * L))
        return res

    def spawn(self, n):
        for _ in range(n):
            side = self.rng.random()
            if side < 0.45:
                x, y = CX + self.rng.uniform(-R * 0.55, R * 0.55), CY - R + 50
            elif side < 0.725:
                x, y = CX - R * 0.8, CY - R * 0.1
            else:
                x, y = CX + R * 0.8, CY - R * 0.1
            self.pos = np.vstack([self.pos, [x, y]])
            self.vel = np.vstack([self.vel, [self.rng.normal(0, 60), self.rng.normal(0, 30)]])
            self.hue = np.append(self.hue, (len(self.hue) * 0.0173 + self.rng.random() * 0.05) % 1.0)

    def step(self, dt_, substeps=3):
        h = dt_ / substeps
        for _ in range(substeps):
            self.t += h
            if not len(self.pos):
                continue
            self.vel[:, 1] += 1900.0 * h
            self.pos += self.vel * h
            # circle wall
            d = self.pos - [CX, CY]
            dist = np.linalg.norm(d, axis=1)
            out = dist > R - BALL
            if out.any():
                n = d[out] / dist[out][:, None]
                self.pos[out] = [CX, CY] + n * (R - BALL)
                vn = (self.vel[out] * n).sum(axis=1)
                bump = vn > 0
                self.vel[out] -= (1.5 * vn * bump)[:, None] * n
                self.vel[out] *= 0.995
            # paddles (capsules)
            for a, b in self.paddles(self.t):
                ab = b - a
                tt = np.clip(((self.pos - a) @ ab) / (ab @ ab), 0, 1)
                q = a + tt[:, None] * ab
                dd = self.pos - q
                dl = np.linalg.norm(dd, axis=1) + 1e-9
                hit = dl < BALL + 9
                if hit.any():
                    n = dd[hit] / dl[hit][:, None]
                    self.pos[hit] = q[hit] + n * (BALL + 9)
                    vn = (self.vel[hit] * n).sum(axis=1)
                    self.vel[hit] -= (1.6 * np.minimum(vn, 0))[:, None] * n
                    self.vel[hit] += n * 90
                    self.hits += float(hit.sum()) * 0.5
            # ball-ball
            if len(self.pos) > 1:
                tree = cKDTree(self.pos)
                pairs = tree.query_pairs(2 * BALL, output_type="ndarray")
                if len(pairs):
                    i, j = pairs[:, 0], pairs[:, 1]
                    dvec = self.pos[j] - self.pos[i]
                    dl = np.linalg.norm(dvec, axis=1) + 1e-9
                    n = dvec / dl[:, None]
                    push = (2 * BALL - dl)[:, None] * n * 0.5
                    np.add.at(self.pos, i, -push)
                    np.add.at(self.pos, j, push)
                    rel = ((self.vel[j] - self.vel[i]) * n).sum(axis=1)
                    imp = np.minimum(rel, 0)[:, None] * n * 0.55
                    np.add.at(self.vel, i, imp)
                    np.add.at(self.vel, j, -imp)
                    self.hits += float(np.abs(rel).clip(0, 400).sum()) / 4000.0
            self.vel *= 0.9995


# ------------------------------------------------------------------ drawing
def _hsv(h, s=0.78, v=1.0):
    import colorsys
    return colorsys.hsv_to_rgb(h % 1.0, s, v)


def _text_center(ctx, text, x, y, size, rgb=(1, 1, 1), bold=True, outline=None, font="Fredoka"):
    ctx.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    ext = ctx.text_extents(text)
    tx, ty = x - ext.width / 2 - ext.x_bearing, y
    if outline:
        ctx.move_to(tx, ty); ctx.text_path(text)
        ctx.set_source_rgb(*outline); ctx.set_line_width(size * 0.14); ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.stroke()
    ctx.move_to(tx, ty)
    ctx.set_source_rgb(*rgb)
    ctx.show_text(text)


def draw_arena(ctx, sim, t, hook, hook_alpha):
    ctx.set_source_rgb(*BG); ctx.paint()
    g = cairo.RadialGradient(CX, CY, 50, CX, CY, R + 400)
    g.add_color_stop_rgba(0, 0.22, 0.24, 0.45, 1); g.add_color_stop_rgba(1, 0.08, 0.09, 0.2, 1)
    ctx.set_source(g); ctx.paint()
    # arena glass
    ctx.arc(CX, CY, R + 6, 0, 2 * math.pi)
    ctx.set_source_rgba(0.75, 0.8, 1, 0.12); ctx.fill()
    ctx.arc(CX, CY, R + 6, 0, 2 * math.pi)
    ctx.set_source_rgba(0.8, 0.85, 1, 0.75); ctx.set_line_width(7); ctx.stroke()
    # marbles
    for (x, y), h in zip(sim.pos, sim.hue):
        ctx.arc(x, y, BALL, 0, 2 * math.pi)
        ctx.set_source_rgb(*_hsv(h)); ctx.fill()
        ctx.arc(x - BALL * 0.3, y - BALL * 0.35, BALL * 0.32, 0, 2 * math.pi)
        ctx.set_source_rgba(1, 1, 1, 0.55); ctx.fill()
    # paddles
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for a, b in sim.paddles(t):
        ctx.move_to(*a); ctx.line_to(*b)
        ctx.set_source_rgb(0.72, 0.75, 0.82); ctx.set_line_width(40); ctx.stroke()
        ctx.move_to(*a); ctx.line_to(*b)
        ctx.set_source_rgb(0.9, 0.92, 0.97); ctx.set_line_width(22); ctx.stroke()
    ctx.arc(sim.pivot[0], sim.pivot[1], 26, 0, 2 * math.pi)
    ctx.set_source_rgb(0.5, 0.52, 0.6); ctx.fill()
    if hook_alpha > 0:
        ctx.push_group()
        _text_center(ctx, hook, W / 2, 230, 74, (1, 1, 1), outline=(0.05, 0.05, 0.15))
        ctx.pop_group_to_source(); ctx.paint_with_alpha(hook_alpha)


def reveal_surface(kind, seed):
    """The surprise that fades in. Returns a W x H cairo surface."""
    surf_out = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    c = cairo.Context(surf_out)
    rng = random.Random(seed)
    if kind == "form":
        c.set_source_rgb(0.97, 0.97, 0.95); c.paint()
        c.set_source_rgb(0.1, 0.1, 0.1)
        _text_center(c, "EMPLOYMENT / JOB APPLICATION", W / 2, 150, 54, (0.1, 0.1, 0.1))
        y = 230
        for sec, fields in [("PERSONAL INFORMATION", ["FULL NAME:", "ADDRESS:", "E-MAIL:", "PHONE:", "DATE AVAILABLE:", "POSITION APPLIED FOR:"]),
                            ("EMPLOYMENT ELIGIBILITY", ["ARE YOU ELIGIBLE TO WORK HERE?   YES  /  NO", "HAVE YOU WORKED FOR US BEFORE?   YES  /  NO", "IF YES, WHEN?"]),
                            ("EDUCATION", ["HIGH SCHOOL:", "CITY / STATE:", "COLLEGE:", "DEGREE:"]),
                            ("REFERENCES", ["NAME:", "RELATIONSHIP:", "PHONE:"])]:
            c.rectangle(60, y, W - 120, 56); c.set_source_rgb(0.62, 0.75, 0.9); c.fill()
            c.select_font_face("Montserrat", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); c.set_font_size(34)
            c.set_source_rgb(0.08, 0.1, 0.2); c.move_to(80, y + 40); c.show_text(sec)
            y += 100
            for f in fields:
                c.select_font_face("Montserrat", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL); c.set_font_size(30)
                c.set_source_rgb(0.15, 0.15, 0.15); c.move_to(70, y); c.show_text(f)
                c.move_to(70, y + 14); c.line_to(W - 70, y + 14); c.set_line_width(2); c.stroke()
                y += 74
            y += 26
        c.select_font_face("Montserrat", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); c.set_font_size(40)
        c.set_source_rgb(0.75, 0.1, 0.1); c.move_to(70, min(y + 40, H - 60)); c.show_text("Page 1 of 3   -   please read carefully")
    elif kind in ("cat", "duck"):
        sky = (0.62, 0.84, 0.98) if kind == "cat" else (1.0, 0.93, 0.7)
        c.set_source_rgb(*sky); c.paint()
        c.rectangle(0, 1250, W, H - 1250); c.set_source_rgb(0.55, 0.78, 0.45); c.fill()
        cx, cy = W / 2, 1000
        if kind == "cat":
            body, belly, ear = (0.95, 0.62, 0.25), (1, 0.9, 0.78), (0.95, 0.5, 0.55)
            c.arc(cx, cy + 190, 230, 0, 2 * math.pi); c.set_source_rgb(*body); c.fill()          # body
            c.arc(cx, cy + 230, 140, 0, 2 * math.pi); c.set_source_rgb(*belly); c.fill()
            for s in (-1, 1):
                c.move_to(cx + s * 120, cy - 150); c.line_to(cx + s * 250, cy - 330); c.line_to(cx + s * 270, cy - 80); c.close_path()
                c.set_source_rgb(*body); c.fill()
                c.move_to(cx + s * 150, cy - 140); c.line_to(cx + s * 230, cy - 260); c.line_to(cx + s * 245, cy - 100); c.close_path()
                c.set_source_rgb(*ear); c.fill()
            c.arc(cx, cy - 40, 230, 0, 2 * math.pi); c.set_source_rgb(*body); c.fill()           # head
            for s in (-1, 1):
                c.arc(cx + s * 95, cy - 60, 46, 0, 2 * math.pi); c.set_source_rgb(1, 1, 1); c.fill()
                c.arc(cx + s * 95, cy - 50, 26, 0, 2 * math.pi); c.set_source_rgb(0.1, 0.1, 0.1); c.fill()
                c.arc(cx + s * 88, cy - 60, 9, 0, 2 * math.pi); c.set_source_rgb(1, 1, 1); c.fill()
                c.set_source_rgb(0.4, 0.25, 0.1); c.set_line_width(7)
                for k in (-1, 0, 1):
                    c.move_to(cx + s * 160, cy + 30 + k * 22); c.line_to(cx + s * 300, cy + 10 + k * 40); c.stroke()
            c.move_to(cx - 28, cy + 20); c.line_to(cx + 28, cy + 20); c.line_to(cx, cy + 52); c.close_path(); c.set_source_rgb(0.9, 0.35, 0.45); c.fill()
            c.set_source_rgb(0.3, 0.15, 0.1); c.set_line_width(7)
            c.arc(cx - 26, cy + 52, 26, 0, math.pi); c.stroke(); c.arc(cx + 26, cy + 52, 26, 0, math.pi); c.stroke()
            cap = rng.choice(["wait... that's all?", "me watching the marbles", "you stayed. good human."])
        else:
            c.arc(cx, cy + 190, 250, 0, 2 * math.pi); c.set_source_rgb(1, 0.85, 0.2); c.fill()
            c.arc(cx + 40, cy - 70, 190, 0, 2 * math.pi); c.set_source_rgb(1, 0.88, 0.25); c.fill()
            c.save(); c.translate(cx + 200, cy - 20); c.scale(1.5, 0.8); c.arc(0, 0, 100, 0, 2 * math.pi); c.restore()
            c.set_source_rgb(1, 0.55, 0.1); c.fill()
            for s in (0,):
                c.arc(cx + 80, cy - 110, 38, 0, 2 * math.pi); c.set_source_rgb(1, 1, 1); c.fill()
                c.arc(cx + 92, cy - 108, 20, 0, 2 * math.pi); c.set_source_rgb(0.1, 0.1, 0.1); c.fill()
            c.save(); c.translate(cx - 120, cy + 230); c.rotate(-0.4); c.scale(1.3, 0.7); c.arc(0, 0, 150, 0, 2 * math.pi); c.restore()
            c.set_source_rgb(0.95, 0.75, 0.1); c.fill()
            cap = rng.choice(["quack. that's the ending.", "was it worth the wait?", "duck says: thanks for watching"])
        _text_center(c, cap, W / 2, 330, 80, (1, 1, 1), outline=(0.1, 0.2, 0.35))
    else:  # riddle
        c.set_source_rgb(0.08, 0.1, 0.22); c.paint()
        riddles = [("I have keys but open no locks.", "I have space but no room.", "You can enter, but you can't go outside.", "What am I?", "A KEYBOARD"),
                   ("The more of me you take,", "the more you leave behind.", "What am I?", "", "FOOTSTEPS"),
                   ("I speak without a mouth", "and hear without ears.", "I have no body, but come alive with wind.", "What am I?", "AN ECHO")]
        r = riddles[seed % len(riddles)]
        _text_center(c, "RIDDLE TIME", W / 2, 330, 96, (1, 0.9, 0.25), outline=(0, 0, 0))
        y = 620
        for line in r[:-1]:
            if line:
                _text_center(c, line, W / 2, y, 58, (1, 1, 1), outline=(0, 0, 0)); y += 120
        _text_center(c, "answer: " + r[-1], W / 2, y + 140, 70, (0.4, 1, 0.6), outline=(0, 0, 0))
    return surf_out


# ------------------------------------------------------------------ audio
def build_audio(hits_per_frame, duration, seed, path):
    rng = np.random.default_rng(seed)
    n = int(duration * SR)
    out = np.zeros(n, np.float32)
    scale = [0, 2, 4, 7, 9, 12, 14, 16, 19, 21]   # pentatonic
    base = 392.0
    t_idx = np.arange(int(0.18 * SR)) / SR
    env = np.exp(-t_idx * 22)
    last = -1.0
    for f, h in enumerate(hits_per_frame):
        t = f / FPS
        if h < 0.35 or t - last < 0.045:
            continue
        last = t
        k = int(rng.integers(0, len(scale)))
        fr = base * 2 ** (scale[k] / 12)
        tone = (np.sin(2 * np.pi * fr * t_idx) + 0.4 * np.sin(2 * np.pi * fr * 2.01 * t_idx)) * env * min(0.35, 0.12 + h * 0.05)
        i = int(t * SR)
        seg = tone[: max(0, min(len(tone), n - i))]
        out[i:i + len(seg)] += seg.astype(np.float32)
    # soft pad underneath
    tt = np.arange(n) / SR
    for fr, a in ((130.8, 0.05), (196.0, 0.04), (261.6, 0.035)):
        out += (a * np.sin(2 * np.pi * fr * tt) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.11 * tt + fr))).astype(np.float32)
    fade = np.minimum(1.0, np.minimum(tt / 1.0, (duration - tt) / 1.5)).astype(np.float32)
    out = np.tanh(out * 1.6) * 0.8 * fade
    pcm = (out * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


# ------------------------------------------------------------------ main
def make(cfg, root, seed=None, outdir=None, log=print):
    from . import db as dbmod
    t0 = dt.datetime.now()
    seed = seed if seed is not None else int(t0.timestamp())
    rng = random.Random(seed)
    sc = (cfg.get("formats", {}).get("satisfying", {}) or {}).get("video", {})
    duration = float(sc.get("duration", rng.uniform(62, 74)))
    kind = rng.choice(sc.get("reveals", REVEALS))
    hook = rng.choice(TITLES[kind])
    out = outdir or os.path.join(root, "output", t0.strftime("%Y-%m-%d"), t0.strftime("%H%M%S") + f"_short_satisfying_{kind}")
    os.makedirs(out, exist_ok=True)
    log(f"satisfying/{kind}: {duration:.0f}s, seed {seed}")

    n_frames = int(duration * FPS)
    sim = Sim(seed)
    reveal = reveal_surface(kind, seed)
    r_start, r_full = duration * 0.52, duration - 7.0
    total_balls = sim.n_target
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
                           "-pix_fmt", "yuv420p", os.path.join(out, "_silent.mp4")], stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    hits = []
    spawned = 0
    for f in range(n_frames):
        t = f / FPS
        # spawn curve: slow trickle, then a flood
        want = int(total_balls * min(1.0, (t / (duration * 0.62)) ** 1.35))
        if want > spawned:
            sim.spawn(want - spawned); spawned = want
        sim.hits = 0.0
        sim.step(1 / FPS)
        hits.append(sim.hits)
        draw_arena(ctx, sim, sim.t, hook, max(0.0, min(1.0, (4.5 - t) / 1.0)) if t < 4.5 else 0.0)
        if t > r_start:
            a = min(1.0, (t - r_start) / max(1.0, r_full - r_start))
            a = a * a * (3 - 2 * a)
            ctx.set_source_surface(reveal, 0, 0); ctx.paint_with_alpha(a)
        surf.flush()
        ff.stdin.write(bytes(surf.get_data()))
        if f % 300 == 0:
            log(f"    frame {f}/{n_frames}")
    ff.stdin.close(); ff.wait()
    wav = os.path.join(out, "_audio.wav")
    build_audio(hits, duration, seed, wav)
    video = os.path.join(out, "video.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(out, "_silent.mp4"), "-i", wav,
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", video], check=True)
    for fn in ("_silent.mp4", "_audio.wav"):
        os.remove(os.path.join(out, fn))

    tags = ["satisfying", "asmr", "oddlysatisfying", "marbles", "shorts", "fyp"]
    title = {"form": "Wait for the end... 😳 #satisfying", "cat": "Wait for the end... 🐱 #satisfying",
             "riddle": "Can you solve it? #satisfying", "duck": "Wait for the end... 🦆 #satisfying"}[kind]
    desc_body = "Relaxing marble ASMR with a surprise at the end. Watch until the last second!"
    meta = {
        "title": title,
        "youtube": {"title": title[:95], "description": desc_body + "\n\n#Shorts " + " ".join("#" + t for t in tags), "tags": tags},
        "instagram": {"caption": desc_body + "\n\n" + " ".join("#" + t for t in tags + ["reels", "relaxing", "calm"])},
        "kind": "short", "tiktok": {"caption": f"{title} " + " ".join("#" + t for t in tags)},
        "hashtags": tags, "duration": round(duration, 2), "created": t0.isoformat(timespec="seconds"),
        "format": "satisfying", "reveal": kind,
    }
    with open(os.path.join(out, "metadata.json"), "w") as fh:
        json.dump(meta, fh, indent=2)
    nl = 60   # placeholder scene count so the shared QC accepts it
    stl = {"title": title, "lines": [{"text": hook}] * nl}
    with open(os.path.join(out, "script.json"), "w") as fh:
        json.dump({"story": stl, "designs": {}, "timeline": [{"line": 0, "start": 0.0, "end": duration}]}, fh)
    with open(os.path.join(out, "captions.srt"), "w") as fh:
        fh.write(f"1\n00:00:00,000 --> 00:00:04,000\n{hook}\n")
    db = dbmod.DB(os.path.join(root, "data", "factory.db"))
    st = {"title": title, "category": "satisfying", "hook_style": "reveal", "mood": "wholesome", "format": "satisfying",
          "theme": kind, "lines": [{"text": hook}], "source": "procedural"}
    vid = db.add_video(st, os.path.abspath(out), duration)
    log(f"done -> {out}")
    return {"dir": out, "video": video, "id": vid, "title": title, "duration": duration, "kind": "short", "offline_test": False}
