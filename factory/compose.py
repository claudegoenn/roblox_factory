"""Turns a voiced script into a finished 1080x1920 video: staging, camera, subtitles, export."""
import math
import os
import subprocess

_ACTIVE = None


def _render_part(f0, f1, path):
    return _ACTIVE._render_range(f0, f1, path, None, None, threads=1)

import numpy as np

import random

from . import avatar, locations, town
from .gfx import cairo, hex_rgb, lerp, ease, clamp
from .renderer3d import Camera, Renderer

MARK_X = {"far_left": -3.6, "left": -1.8, "center": 0.0, "right": 1.8, "far_right": 3.6}


# ------------------------------------------------------------------ camera
def shot_camera(shot, p, fx, actors_x, other_x, seed, cut_age, hs=1.0):
    """Return (eye, target, fov) for a shot at progress p (0..1) through the scene.

    hs scales the framing for big characters (creatures are 2-2.6x taller).
    """
    eye, tgt, fov = _shot(shot, p, fx, actors_x, other_x, seed)
    if hs != 1.0 and shot not in ("aerial",):
        eye = (fx + (eye[0] - fx) * hs, eye[1] * hs, eye[2] * hs)
        tgt = (tgt[0], tgt[1] * hs, tgt[2])
    return eye, tgt, fov


def _shot(shot, p, fx, actors_x, other_x, seed):
    cx = sum(actors_x) / len(actors_x) if actors_x else 0.0
    side = 1 if (seed * 7) % 2 > 1 else -1
    k = ease(p)
    if shot == "aerial":
        a = (seed * 1.7) % 1.0 - 0.5
        eye, tgt, fov = (a * 30 + lerp(-4, 4, p), lerp(46, 40, k), lerp(58, 46, k)), (a * 10, 0, -60), 50
        return eye, tgt, fov
    if shot == "tracking":
        eye, tgt, fov = (fx + side * 2.6, 4.6, 7.5), (fx, 4.0, -1.0), 48
    elif shot == "wide":
        span = (max(actors_x) - min(actors_x)) if len(actors_x) > 1 else 0
        d = lerp(18.5, 16.5, k) + span * 0.9
        eye, tgt, fov = (cx * 0.5, 6.2, d), (cx * 0.5, 3.2, 0), 48
    elif shot == "thumb_land":  # landscape thumbnail: subject in the right third, text space on the left
        eye, tgt, fov = (fx - 2.6, 4.9, 7.2), (fx - 2.0, 4.45, 0), 40
    elif shot == "thumb":  # thumbnail: faces big in the lower half, room for text on top
        eye, tgt, fov = (cx * 0.7 + 0.3, 5.0, 7.2 + 1.8 * (len(actors_x) - 1)), (cx * 0.8, 5.6, 0), 46
    elif shot == "two_shot":
        d = lerp(13.5, 12.3, k)
        eye, tgt, fov = (cx + side * 0.8, 4.9, d), (cx, 3.6, 0), 46
    elif shot == "closeup":
        d = lerp(6.4, 5.7, k)
        eye, tgt, fov = (fx + side * 0.7, 5.0, d), (fx, 4.35, 0), 42
    elif shot == "low_angle":
        d = lerp(8.0, 7.0, k)
        eye, tgt, fov = (fx + side * 1.0, 1.4, d), (fx, 4.5, 0), 50
    elif shot == "high_angle":
        eye, tgt, fov = (fx + side * 0.5, lerp(11.5, 10.5, k), 9.5), (fx, 2.6, 0), 50
    elif shot == "over_shoulder" and other_x is not None:
        s = 1 if other_x >= fx else -1
        eye, tgt, fov = (other_x + s * 1.6, 5.3, lerp(5.4, 4.9, k)), (fx, 4.2, 0), 46
    elif shot == "dolly_in":
        d = lerp(12.0, 6.0, ease(p * 1.05))
        y = lerp(4.6, 4.95, k)
        eye, tgt, fov = (lerp(fx * 0.6, fx + side * 0.5, k), y, d), (fx, lerp(3.8, 4.35, k), 0), 44
    elif shot == "orbit":
        a = lerp(-0.45, 0.45, p) * side
        r = 9.5
        eye, tgt, fov = (fx + r * math.sin(a), 5.0, r * math.cos(a)), (fx, 3.9, 0), 45
    else:  # medium
        d = lerp(11.0, 10.0, k)
        eye, tgt, fov = (fx * 0.6 + side * 0.4, 4.7, d), (fx * 0.85, 3.8, 0), 45
    # handheld drift
    t = p * 3.0 + seed
    eye = (eye[0] + 0.06 * math.sin(t * 1.7), eye[1] + 0.05 * math.sin(t * 2.3 + 1), eye[2])
    return eye, tgt, fov


ALT_SHOT = {"closeup": "medium", "medium": "closeup", "wide": "closeup", "two_shot": "closeup", "low_angle": "closeup",
            "over_shoulder": "closeup", "high_angle": "closeup", "tracking": "closeup", "aerial": "aerial",
            "dolly_in": None, "orbit": None}


# ------------------------------------------------------------------ text helpers
def _font(ctx, family, size):
    ctx.select_font_face(family, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(size)


def _wrap(ctx, text, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if ctx.text_extents(trial)[4] <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


def chunk_words(words, max_words=3, max_chars=16):
    """Group word timings into short subtitle chunks (2-3 words, TikTok style)."""
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        text = " ".join(x["word"] for x in cur)
        end_punct = w["word"][-1:] in ".,!?;:"
        if len(cur) >= max_words or len(text) >= max_chars or end_punct:
            chunks.append(cur); cur = []
    if cur:
        chunks.append(cur)
    return chunks


class Composer:
    def __init__(self, cfg, story, designs, timeline, words_abs, assets_dir):
        self.cfg = cfg
        v = cfg["video"]
        self.W, self.H, self.fps = v.get("width", 1080), v.get("height", 1920), v.get("fps", 30)
        self.font = v.get("font", "Montserrat")
        self.story = story
        self.designs = designs
        self.timeline = timeline  # [{start, end, line, speech_start, speech_end}]
        self.chunks = []
        for li, ws in enumerate(words_abs):
            for ch in chunk_words(ws, v.get("subtitle_words", 3)):
                self.chunks.append({"line": li, "words": ch, "start": ch[0]["start"],
                                    "end": ch[-1]["end"]})
        # each chunk stays until the next starts (no flicker), capped
        for i, c in enumerate(self.chunks):
            nxt = self.chunks[i + 1]["start"] if i + 1 < len(self.chunks) else c["end"] + 0.6
            c["show_until"] = min(nxt, c["end"] + 0.7)
        self.loc_cache = {}
        self.char_by_id = {c["id"]: c for c in story["characters"]}
        self._vignette = self._make_vignette()
        self.is_town = story.get("format") == "in_this_town"
        self.theme = story.get("theme", "desert_kingdom")
        self.crowd_cache = {}
        self._orb_side = 0
        r = random.Random(7)
        self.stars = [(r.uniform(-1, 1), r.uniform(0.08, 0.9), -1.0, r.uniform(0.8, 2.6), r.uniform(0.3, 1.0)) for _ in range(160)]

    def _make_vignette(self):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.W, self.H)
        ctx = cairo.Context(surf)
        g = cairo.RadialGradient(self.W / 2, self.H * 0.45, self.H * 0.25, self.W / 2, self.H * 0.45, self.H * 0.75)
        g.add_color_stop_rgba(0, 0, 0, 0, 0)
        g.add_color_stop_rgba(1, 0, 0, 0, 0.45)
        ctx.set_source(g); ctx.paint()
        return surf

    def _location(self, line, idx):
        if self.is_town:
            key = (line["location"], line.get("time", "night"))
            if key not in self.loc_cache:
                self.loc_cache[key] = town.build_scene(self.theme, key[0], key[1], seed=self.cfg.get("_seed", 0) % 5)
            return self.loc_cache[key]
        key = line["location"]
        if key not in self.loc_cache:
            self.loc_cache[key] = locations.build(key, seed=self.cfg.get("_seed", 0) % 7)
        return self.loc_cache[key]

    def _crowd_boxes(self, L, t, key):
        spots = L.get("crowd") or []
        if not spots:
            return []
        if key not in self.crowd_cache:
            r = random.Random(hash(key) & 0xffff)
            self.crowd_cache[key] = [avatar.villager_design(self.theme, r) for _ in spots]
        out = []
        for d, sp in zip(self.crowd_cache[key], spots):
            act = sp["action"]
            x, z, yaw = sp["x"], sp["z"], sp["yaw"]
            if act == "walk_z":
                direction = 1 if math.cos(yaw) > 0 else -1
                z = sp["z"] + direction * (((t * 1.6 + sp["seed"] * 3) % 30) - 15)
                yaw = 0.0 if direction > 0 else math.pi
                P, _ = avatar.pose_for("walk", t + sp["seed"], 0.5)
            else:
                P, _ = avatar.pose_for(act, t + sp["seed"], 0.5, seed=sp["seed"])
            out += avatar.build_avatar(d, x, z, yaw, P, "neutral", t + sp["seed"], False, seed=sp["seed"])
        return out

    def _sky_decor(self, ctx, cam, orb, night):
        W, H = self.W, self.H
        def proj(d):
            p = cam.eye + np.array(d, float) / np.linalg.norm(d) * 900.0
            v = cam.to_view(p[None, :])
            if v[0, 2] <= 1:
                return None
            return cam.project_view(v)[0]
        if night:
            for (x, y, z, sz, a) in self.stars:
                q = proj((x, y, z))
                if q is not None and 0 <= q[0] < W and 0 <= q[1] < H:
                    ctx.set_source_rgba(1, 1, 1, a * 0.8)
                    ctx.arc(q[0], q[1], sz * W / 1080, 0, 2 * math.pi); ctx.fill()
        if not orb:
            return
        d, col, rad, glow = {"moon": ((-0.22, 0.42, -1), (0.96, 0.97, 1.0), 62, (0.8, 0.85, 1.0)),
                             "sun": ((0.35, 0.6, -1), (1.0, 0.97, 0.8), 70, (1.0, 0.95, 0.7)),
                             "sun_low": ((0.15, 0.12, -1), (1.0, 0.78, 0.45), 95, (1.0, 0.6, 0.35))}[orb]
        q = proj(d)
        if q is None or not (0.08 * W < q[0] < 0.92 * W and 0.03 * H < q[1] < 0.45 * H):
            if orb == "sun_low":
                return
            # keep the moon/sun in frame like a cinematic plate (top area, away from the subtitles)
            q = (W * (0.3 if (self._orb_side % 2) else 0.7), H * 0.13)
        rad *= W / 1080
        g = cairo.RadialGradient(q[0], q[1], rad * 0.8, q[0], q[1], rad * 3.2)
        g.add_color_stop_rgba(0, *glow, 0.45); g.add_color_stop_rgba(1, *glow, 0.0)
        ctx.set_source(g); ctx.arc(q[0], q[1], rad * 3.2, 0, 2 * math.pi); ctx.fill()
        ctx.set_source_rgb(*col); ctx.arc(q[0], q[1], rad, 0, 2 * math.pi); ctx.fill()
        if orb == "moon":
            for (dx, dy, rr) in ((-0.3, -0.2, 0.18), (0.25, 0.15, 0.22), (0.05, -0.4, 0.1), (-0.1, 0.35, 0.12)):
                ctx.set_source_rgba(0.78, 0.8, 0.88, 0.7)
                ctx.arc(q[0] + dx * rad, q[1] + dy * rad, rr * rad, 0, 2 * math.pi); ctx.fill()

    # -------------------------------------------------------------- one frame
    def draw_frame(self, ctx, t, force_scene=None, overlays=True, shot_override=None, pose_override=None):
        W, H = self.W, self.H
        si = force_scene if force_scene is not None else self._scene_at(t)
        sc = self.timeline[si]
        line = self.story["lines"][sc["line"]]
        dur = max(0.01, sc["end"] - sc["start"])
        lt = t - sc["start"]
        p = clamp(lt / dur)
        L = self._location(line, si)

        # mid-line cut: long lines get a second camera angle (fast pacing)
        shot = shot_override or line["shot"]
        cut_t = dur * 0.55
        if shot_override is None and dur > float(self.cfg["video"].get("cut_after", 3.2)) and lt > cut_t and ALT_SHOT.get(shot):
            shot = ALT_SHOT[shot]
            p_cam = clamp((lt - cut_t) / max(0.01, dur - cut_t))
            age = lt - cut_t
        else:
            p_cam = p if lt <= cut_t or not ALT_SHOT.get(shot) or dur <= float(self.cfg["video"].get("cut_after", 3.2)) else p
            age = lt

        # staging
        actors = line["actors"]
        spread = 1.45 if len(actors) >= 3 else 1.0
        xs = {a["id"]: MARK_X.get(a["mark"], 0.0) * spread for a in actors}
        focus = line["focus"]
        fx = xs.get(focus, 0.0)
        others = [x for i, x in xs.items() if i != focus]
        other_x = others[0] if others else None
        speaking_id = line["speaker"] if line["speaker"] != "narrator" else None
        talking_now = sc["speech_start"] <= t <= sc["speech_end"]
        fdesign = self.designs.get(focus, {})
        hs = fdesign.get("creature", {}).get("scale", 1.0) if fdesign.get("creature") else 1.0
        if len(actors) > 1 and any(self.designs[a["id"]].get("creature") for a in actors) and shot in ("wide", "two_shot", "medium"):
            hs = max(hs, 1.6)

        # walking scenes in towns: actors move toward the camera, the camera travels with them
        travel = 0.0
        if self.is_town and shot == "tracking":
            travel = lt * 2.2

        boxes = list(L["boxes"])
        if self.is_town:
            boxes += self._crowd_boxes(L, t, (line["location"], line.get("time")))
        for k, a in enumerate(actors):
            d = self.designs[a["id"]]
            x = xs[a["id"]]
            z = 0.0
            side = 1 if x > 0.01 else (-1 if x < -0.01 else (1 if k % 2 else -1))
            act = pose_override or a["action"]
            if travel and act in ("walk", "run", "sneak"):
                act_pose = "walk" if act != "run" else "run"
                P, face_override = avatar.pose_for(act_pose, lt, 0.5, side=side, seed=k * 1.3 + si * 0.7, dur=dur)
                z = travel * (1.6 if act == "run" else 1.0)
                face_override = 0.0
            else:
                P, face_override = avatar.pose_for(act, lt, p, side=side, seed=k * 1.3 + si * 0.7, dur=dur)
            if d.get("creature") and len(actors) > 1:
                z = -5.0  # big creatures stand further back
            if face_override is not None:
                yaw = face_override
            elif len(actors) > 1:
                partner = [xx for ii, xx in xs.items() if ii != a["id"]]
                px = sum(partner) / len(partner)
                turn = 0.32 if (shot in ("closeup", "dolly_in") and a["id"] == focus) else 0.55
                yaw = turn * (1 if px > x else -1)
            else:
                yaw = 0.0
            spk = bool(speaking_id == a["id"] and talking_now)
            boxes += avatar.build_avatar(d, x, z, yaw, P, a["emotion"], lt, spk, seed=k * 2.1)

        # camera
        eye, tgt, fov = shot_camera(shot, p_cam, fx, list(xs.values()), other_x, seed=si * 1.37, cut_age=age, hs=hs)
        if travel:
            eye = (eye[0], eye[1], eye[2] + travel)
            tgt = (tgt[0], tgt[1], tgt[2] + travel)
        roll = 0.0
        if line.get("twist") or line.get("sfx") == "boom":
            sh = max(0.0, 1 - lt / 0.45)
            eye = (eye[0] + 0.12 * sh * math.sin(lt * 70), eye[1] + 0.1 * sh * math.sin(lt * 53), eye[2])
            roll = 0.02 * sh * math.sin(lt * 40)
        if self.is_town and shot in ("low_angle", "closeup") and line.get("intensity", 0) >= 0.8:
            roll += 0.06 * (1 if si % 2 else -1)  # dutch angle on big moments
        cam = Camera(eye, tgt, fov, W, H, roll=roll)

        # sky / background
        g = cairo.LinearGradient(0, 0, 0, H)
        g.add_color_stop_rgb(0, *hex_rgb(L["sky"][0]))
        g.add_color_stop_rgb(1, *hex_rgb(L["sky"][1]))
        ctx.set_source(g); ctx.paint()
        if self.is_town:
            self._orb_side = si
            self._sky_decor(ctx, cam, L.get("orb"), L.get("time") in ("night", "dusk") and L.get("orb") is not None)

        # zoom punch on every cut, stronger on twists
        punch = (0.16 if line.get("twist") else 0.07) * max(0.0, 1 - age / 0.22) ** 2
        ctx.save()
        if punch > 0:
            zf = 1 + punch
            ctx.translate(W / 2, H * 0.45); ctx.scale(zf, zf); ctx.translate(-W / 2, -H * 0.45)
        Renderer(ctx, cam, L.get("light")).render(L["quads"], boxes, L["lines"])
        ctx.restore()
        ctx.set_source_surface(self._vignette, 0, 0); ctx.paint()

        if line.get("twist") and lt < 0.18:  # white flash
            ctx.set_source_rgba(1, 1, 1, 0.85 * (1 - lt / 0.18)); ctx.paint()

        if overlays:
            if line.get("chapter_title") and lt < 2.6:
                self._chapter_card(ctx, line, lt)
            ts = self.cfg["video"].get("title_seconds", 3.0)
            if ts and t < ts:
                self._title_card(ctx, t)
            if self.cfg["video"].get("subtitle_mode", "chunks") == "word":
                self._word_subtitle(ctx, t)
            else:
                self._subtitles(ctx, t)
            self._handle(ctx)
        return si

    def _scene_at(self, t):
        for i, sc in enumerate(self.timeline):
            if t < sc["end"]:
                return i
        return len(self.timeline) - 1

    # -------------------------------------------------------------- overlays
    def _title_card(self, ctx, t):
        W = self.W
        title = self.story["title"]
        a = ease(clamp(t / 0.25))
        _font(ctx, self.font, 74)
        lines = _wrap(ctx, title, W * 0.8)
        lh = 90
        box_h = lh * len(lines) + 50
        box_w = max(ctx.text_extents(l)[4] for l in lines) + 70
        x0 = (W - box_w) / 2
        y0 = 210 - (1 - a) * 60
        ctx.save()
        ctx.translate(W / 2, y0 + box_h / 2); s = 0.85 + 0.15 * a; ctx.scale(s, s); ctx.translate(-W / 2, -(y0 + box_h / 2))
        r = 26
        ctx.new_sub_path()
        ctx.arc(x0 + box_w - r, y0 + r, r, -math.pi / 2, 0)
        ctx.arc(x0 + box_w - r, y0 + box_h - r, r, 0, math.pi / 2)
        ctx.arc(x0 + r, y0 + box_h - r, r, math.pi / 2, math.pi)
        ctx.arc(x0 + r, y0 + r, r, math.pi, 1.5 * math.pi)
        ctx.close_path()
        ctx.set_source_rgba(1, 1, 1, 0.96 * a); ctx.fill()
        for i, l in enumerate(lines):
            ext = ctx.text_extents(l)
            ctx.move_to((W - ext[4]) / 2 - ext[0], y0 + 25 + lh * (i + 1) - 18)
            ctx.set_source_rgba(0.07, 0.07, 0.07, a)
            ctx.show_text(l)
        ctx.restore()

    def _subtitles(self, ctx, t):
        W, H = self.W, self.H
        cur = None
        for c in self.chunks:
            if c["start"] <= t < c["show_until"]:
                cur = c
        if not cur:
            return
        size = self.cfg["video"].get("subtitle_size", 92)
        age = t - cur["start"]
        pop = 1.0 + 0.18 * max(0.0, 1 - age / 0.12)
        words = [w["word"] for w in cur["words"]]
        upper = self.cfg["video"].get("subtitle_uppercase", True)
        disp = [w.upper() if upper else w for w in words]
        _font(ctx, self.font, size)
        space = ctx.text_extents(" ")[4] + size * 0.18
        widths = [ctx.text_extents(w)[4] for w in disp]
        total = sum(widths) + space * (len(disp) - 1)
        scale = min(1.0, (W * 0.86) / max(total, 1))
        y = H * self.cfg["video"].get("subtitle_y", 0.63)
        ctx.save()
        ctx.translate(W / 2, y); ctx.scale(pop * scale, pop * scale)
        x = -total / 2
        line = self.story["lines"][cur["line"]]
        hi = hex_rgb(self.cfg["video"].get("highlight_color", "#ffe14d"))
        # speaker name tag for quoted dialogue
        if line["speaker"] != "narrator":
            ch = self.char_by_id.get(line["speaker"])
            if ch:
                _font(ctx, self.font, size * 0.62)
                tag = ch["name"].upper()
                te = ctx.text_extents(tag)
                ctx.move_to(-te[4] / 2, -size * 1.0)
                ctx.text_path(tag)
                ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(10); ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.stroke_preserve()
                ctx.set_source_rgb(*hex_rgb(self.designs[ch["id"]]["shirt"] if self.designs[ch["id"]]["shirt"] not in ("#111111", "#222222") else "#ff4d8d")); ctx.fill()
                _font(ctx, self.font, size)
        for w, wd, word in zip(disp, widths, cur["words"]):
            active = word["start"] <= t
            ctx.move_to(x, 0)
            ctx.text_path(w)
            ctx.set_source_rgb(0, 0, 0)
            ctx.set_line_width(size * 0.2)
            ctx.set_line_join(cairo.LINE_JOIN_ROUND)
            ctx.stroke_preserve()
            is_now = word["start"] <= t < word["end"] + 0.05
            ctx.set_source_rgb(*(hi if is_now else ((1, 1, 1) if active else (0.92, 0.92, 0.92))))
            ctx.fill()
            x += wd + space
        ctx.restore()

    def _chapter_card(self, ctx, line, lt):
        W, H = self.W, self.H
        a = min(1.0, lt / 0.25, max(0.0, (2.6 - lt) / 0.4))
        g = cairo.LinearGradient(0, H * 0.3, 0, H * 0.7)
        g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(0.5, 0, 0, 0, 0.6 * a); g.add_color_stop_rgba(1, 0, 0, 0, 0)
        ctx.set_source(g); ctx.rectangle(0, H * 0.3, W, H * 0.4); ctx.fill()
        fam = self.cfg["video"].get("word_font", self.font)
        small = H * 0.04
        ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(small)
        lab = f"CHAPTER {line.get('chapter_no', '')}".strip()
        e = ctx.text_extents(lab)
        ctx.move_to((W - e[4]) / 2, H * 0.44); ctx.set_source_rgba(*hex_rgb(self.cfg["video"].get("word_color", "#e8ff3a")), a); ctx.show_text(lab)
        big = H * 0.085
        ctx.set_font_size(big)
        title = line["chapter_title"]
        e = ctx.text_extents(title)
        sc = min(1.0, W * 0.9 / max(1, e[4]))
        ctx.save(); ctx.translate(W / 2, H * 0.55); ctx.scale(sc, sc)
        ctx.move_to(-e[4] / 2 - e[0], 0); ctx.text_path(title)
        ctx.set_source_rgba(0, 0, 0, a); ctx.set_line_width(big * 0.12); ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.stroke_preserve()
        ctx.set_source_rgba(1, 1, 1, a); ctx.fill(); ctx.restore()

    def _word_subtitle(self, ctx, t):
        """One word at a time, centred, lime-yellow with a dark outline (In-this-town style)."""
        v = self.cfg["video"]
        cur = None
        for c in self.chunks:
            for w in c["words"]:
                if w["start"] <= t:
                    cur = w
        if not cur:
            return
        nxt_start = None
        for c in self.chunks:
            for w in c["words"]:
                if w["start"] > cur["start"]:
                    nxt_start = w["start"]; break
            if nxt_start:
                break
        if t > cur["end"] + 0.5 and (nxt_start is None or t < nxt_start - 0.05):
            return
        word = cur["word"].strip(".,!?;:\"'\u201c\u201d()")
        if not word:
            return
        size = v.get("word_size", 104)
        age = t - cur["start"]
        pop = 1.0 + 0.12 * max(0.0, 1 - age / 0.09)
        ctx.select_font_face(v.get("word_font", "Fredoka"), cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(size)
        ext = ctx.text_extents(word)
        sc = min(1.0, self.W * 0.86 / max(1, ext[4]))
        ctx.save()
        ctx.translate(self.W / 2, self.H * v.get("word_y", 0.555))
        ctx.scale(pop * sc, pop * sc)
        x, y = -ext[4] / 2 - ext[0], -(ext[1] + ext[3] / 2)
        # soft shadow
        ctx.move_to(x + size * 0.05, y + size * 0.07); ctx.text_path(word)
        ctx.set_source_rgba(0, 0, 0, 0.45); ctx.set_line_width(size * 0.16); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.stroke_preserve(); ctx.fill()
        ctx.new_path()
        ctx.move_to(x, y); ctx.text_path(word)
        ctx.set_source_rgb(*hex_rgb(v.get("word_outline", "#1d1d12"))); ctx.set_line_width(size * 0.13); ctx.stroke_preserve()
        ctx.set_source_rgb(*hex_rgb(v.get("word_color", "#e8ff3a"))); ctx.fill()
        ctx.restore()

    def _handle(self, ctx):
        h = self.cfg["video"].get("watermark", "")
        if not h:
            return
        _font(ctx, self.font, 34)
        ext = ctx.text_extents(h)
        ctx.move_to((self.W - ext[4]) / 2, self.H * 0.775)
        ctx.text_path(h)
        ctx.set_source_rgba(0, 0, 0, 0.35); ctx.set_line_width(5); ctx.stroke_preserve()
        ctx.set_source_rgba(1, 1, 1, 0.55); ctx.fill()

    # -------------------------------------------------------------- export
    def _encode_cmd(self, out_path, audio_path=None, threads=None):
        v = self.cfg["video"]
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "bgr0", "-s", f"{self.W}x{self.H}", "-r", str(self.fps), "-i", "-"]
        if audio_path:
            cmd += ["-i", audio_path]
        cmd += ["-c:v", "libx264", "-preset", v.get("x264_preset", "veryfast"), "-crf", str(v.get("crf", 20)),
                "-pix_fmt", "yuv420p", "-g", str(self.fps * 2)]
        if threads:
            cmd += ["-threads", str(threads)]
        if audio_path:
            cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart"]
        else:
            cmd += ["-an"]
        return cmd + [out_path]

    def _render_range(self, f0, f1, out_path, audio_path=None, log=None, threads=None):
        proc = subprocess.Popen(self._encode_cmd(out_path, audio_path, threads), stdin=subprocess.PIPE)
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, self.W, self.H)
        ctx = cairo.Context(surf)
        ctx.set_antialias(cairo.ANTIALIAS_GOOD)
        n = f1 - f0
        step = max(1, n // 10)
        for f in range(f0, f1):
            self.draw_frame(ctx, f / self.fps)
            surf.flush()
            proc.stdin.write(bytes(surf.get_data()))
            if log and (f - f0) % step == 0:
                log(f"    rendering {int(100 * (f - f0) / max(1, n)):3d}%")
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed while encoding")
        return out_path

    def render_video(self, audio_path, out_path, total_dur, log=print):
        """Render all frames. Long videos are split across CPU cores (Linux/macOS fork) and joined losslessly."""
        n_frames = int(math.ceil(total_dur * self.fps))
        workers = int(self.cfg["video"].get("render_workers", 0)) or (os.cpu_count() or 1)
        workers = max(1, min(workers, n_frames // (self.fps * 20) or 1))
        import multiprocessing as mp
        if workers <= 1 or "fork" not in mp.get_all_start_methods():
            return self._render_range(0, n_frames, out_path, audio_path, log)
        global _ACTIVE
        _ACTIVE = self
        bounds = [round(n_frames * k / workers) for k in range(workers + 1)]
        parts = [f"{out_path}.part{k:02d}.mp4" for k in range(workers)]
        log(f"    rendering {n_frames} frames on {workers} cores")
        ctx = mp.get_context("fork")
        with ctx.Pool(workers) as pool:
            res = [pool.apply_async(_render_part, (bounds[k], bounds[k + 1], parts[k])) for k in range(workers)]
            done = 0
            for r in res:
                r.get()
                done += 1
                log(f"    rendering {int(100 * done / workers):3d}% ({done}/{workers} parts)")
        lst = out_path + ".parts.txt"
        with open(lst, "w") as f:
            for pth in parts:
                f.write(f"file '{os.path.abspath(pth)}'\n")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-i", audio_path,
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path], check=True)
        for pth in parts + [lst]:
            os.remove(pth)
        return out_path

    def render_still(self, t, png_path, scene=None, overlays=False, shot=None, pose=None):
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, self.W, self.H)
        ctx = cairo.Context(surf)
        self.draw_frame(ctx, t, force_scene=scene, overlays=overlays, shot_override=shot, pose_override=pose)
        surf.write_to_png(png_path)
        return png_path
