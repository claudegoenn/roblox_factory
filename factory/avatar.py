"""Blocky avatars: design, facial expressions and animated poses."""
import hashlib
import math
import random

from .gfx import T, Rx, Ry, Rz, lerp, ease, clamp
from .renderer3d import Box

SKINS = ["#f6d2b0", "#eab58c", "#d39a6a", "#a86b45", "#7a4a2c", "#ffd9b8", "#f2c28f"]
HAIR_COLORS = ["#1d1410", "#3b2416", "#6b3e1f", "#c8913f", "#e8d08a", "#b0432a", "#ff6fae", "#5b7cff", "#f4f4f4"]
SHIRTS = ["#e84a5f", "#2a9d8f", "#3a86ff", "#ffbe0b", "#8338ec", "#fb5607", "#06d6a0", "#ef476f", "#118ab2", "#f15bb5", "#ffffff", "#222222"]
PANTS = ["#2b2d42", "#1d3557", "#3d405b", "#6d597a", "#264653", "#4a4e69", "#111111", "#5c4033"]
HAIR_F = ["long", "ponytail", "bun", "long", "pigtails"]
HAIR_M = ["short", "spiky", "short", "cap", "fade"]

EMOTIONS = ["neutral", "happy", "sad", "angry", "shock", "scared", "smug", "love", "nervous", "laugh", "cry", "confused"]


def _rng(name):
    return random.Random(int(hashlib.md5(name.lower().encode()).hexdigest()[:8], 16))


def design_character(name, gender="f", role="", overrides=None):
    """Deterministic look from the name + role so a character always looks the same."""
    r = _rng(name + role)
    role = (role or "").lower()
    d = {
        "name": name,
        "gender": gender,
        "skin": r.choice(SKINS),
        "hair": r.choice(HAIR_F if gender == "f" else HAIR_M),
        "hair_color": r.choice(HAIR_COLORS[:6] if r.random() < 0.8 else HAIR_COLORS),
        "shirt": r.choice(SHIRTS),
        "pants": r.choice(PANTS),
        "shoes": r.choice(["#ffffff", "#111111", "#d62828", "#444444"]),
        "accessory": "none",
        "shirt_detail": r.choice(["none", "stripe", "logo", "collar", "heart" if gender == "f" else "stripe"]),
    }
    if any(k in role for k in ("rich", "popular", "princess", "ceo", "spoiled")):
        d.update(shirt=r.choice(["#ffffff", "#111111", "#f7c6d9", "#d4af37"]), accessory=r.choice(["crown", "chain", "glasses_gold"]),
                 shirt_detail="tie" if gender == "m" else "heart")
    elif any(k in role for k in ("poor", "homeless", "broke")):
        d.update(shirt=r.choice(["#8d6e63", "#7d7d6a", "#9e9e9e"]), pants="#5c4033", shirt_detail="patch", shoes="#5a4a3a")
    elif any(k in role for k in ("nerd", "smart", "teacher", "principal")):
        d.update(accessory="glasses", shirt_detail=r.choice(["tie", "collar"]))
    elif any(k in role for k in ("bully", "villain", "mean", "cheater", "liar")):
        d.update(shirt=r.choice(["#222222", "#7b2cbf", "#9d0208"]), accessory=r.choice(["none", "cap", "chain"]))
    elif any(k in role for k in ("mom", "dad", "parent")):
        d.update(shirt=r.choice(["#6a994e", "#bc4749", "#577590", "#f2e8cf"]), shirt_detail="collar")
    if overrides:
        d.update({k: v for k, v in overrides.items() if v})
    if d["hair"] == "cap" and d["accessory"] == "cap":
        d["accessory"] = "none"
    return d


# ---------------------------------------------------------------- faces
def face_decals(emotion, t, speaking=False, seed=0.0, lashes=False, wide_eyes=False, freckles=False, glow=None):
    """Decals for the head front face (u right, v up, both in [-0.5, 0.5])."""
    D = []
    blink_phase = (t + seed * 3.7) % 3.4
    blink = 0.12 if blink_phase < 0.12 else 1.0
    ex, ey, eru, erv = 0.19, 0.07, 0.065, 0.11
    brow = None  # (inner_dv, outer_dv)
    mouth = "smile_small"
    extras = []

    e = emotion
    if e == "happy":
        mouth = "smile"
    elif e == "laugh":
        mouth = "laugh"; extras.append("happy_eyes")
    elif e == "sad":
        mouth = "frown"; brow = (0.05, -0.03)
    elif e == "cry":
        mouth = "cry"; brow = (0.06, -0.03); extras.append("tears")
    elif e == "angry":
        mouth = "grit"; brow = (-0.06, 0.03); erv = 0.09
    elif e == "shock":
        mouth = "o"; brow = (0.06, 0.06); eru, erv = 0.08, 0.14
    elif e == "scared":
        mouth = "wavy"; brow = (0.06, 0.02); eru, erv = 0.08, 0.13; extras.append("sweat")
    elif e == "smug":
        mouth = "smirk"; erv = 0.06; brow = (0.0, 0.04)
    elif e == "love":
        mouth = "smile"; extras += ["blush", "heart_eyes"]
    elif e == "nervous":
        mouth = "wavy"; extras += ["sweat"]; brow = (0.04, 0.0)
    elif e == "confused":
        mouth = "flat"; brow = (0.05, -0.02)

    # eyes
    if glow:  # creatures: glowing slits
        for sx in (-1, 1):
            D.append(("flat", [(sx * 0.32, 0.14), (sx * 0.08, 0.06), (sx * 0.08, 0.0), (sx * 0.32, 0.06)], glow))
        return D
    big = wide_eyes and e in ("shock", "scared", "confused", "nervous")
    if big:
        for sx in (-1, 1):
            cx = sx * 0.2
            r_ = 0.125 if e == "shock" else 0.11
            D.append(("ellipse", cx, ey + 0.02, r_ + 0.022, r_ + 0.022, "#8a8f99"))
            D.append(("ellipse", cx, ey + 0.02, r_, r_, "#ffffff"))
            D.append(("ellipse", cx, ey + 0.02, r_ * 0.42, r_ * 0.42, "#5a5f6a"))
            D.append(("ellipse", cx + 0.02, ey + 0.05, r_ * 0.16, r_ * 0.16, "#ffffff"))
    elif "heart_eyes" in extras:
        for s in (-1, 1):
            cx = s * ex
            pts = []
            for i in range(24):
                a = 2 * math.pi * i / 24
                x = 16 * math.sin(a) ** 3
                y = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)
                pts.append((cx + x * 0.0055, ey + y * 0.0055))
            D.append(("flat", pts, "#ff2e63"))
    elif "happy_eyes" in extras and not big:
        for s in (-1, 1):
            cx = s * ex
            D.append(("line", [(cx - 0.07, ey - 0.02), (cx, ey + 0.05), (cx + 0.07, ey - 0.02)], "#111111", 0.035))
    elif not big:
        for s in (-1, 1):
            cx = s * ex
            D.append(("ellipse", cx, ey, eru, erv * blink, "#111111"))
            if lashes and blink > 0.5:
                top = ey + erv * 0.75
                D.append(("line", [(cx + s * 0.035, top), (cx + s * 0.1, top + 0.045)], "#111111", 0.022))
                D.append(("line", [(cx + s * 0.06, top - 0.03), (cx + s * 0.125, top + 0.0)], "#111111", 0.022))
            if blink > 0.5:
                D.append(("ellipse", cx + 0.022, ey + 0.04, 0.022, 0.03, "#ffffff"))
    # brows
    if brow:
        for s in (-1, 1):
            inner = (s * 0.09, ey + 0.17 + brow[0])
            outer = (s * 0.3, ey + 0.17 + brow[1])
            D.append(("line", [inner, outer], "#111111", 0.035))
    # mouth
    my = -0.2
    talk = 0.0
    if speaking:
        talk = 0.5 + 0.5 * math.sin(t * 17.0) * math.sin(t * 5.3 + 1.0)
        talk = clamp(abs(talk))
    if speaking and mouth not in ("laugh", "o", "cry"):
        D.append(("ellipse", 0.0, my - 0.02, 0.1, 0.025 + 0.06 * talk, "#3a0d0d"))
        if talk > 0.4:
            D.append(("ellipse", 0.0, my - 0.06 - 0.03 * talk, 0.06, 0.02, "#e05a6a"))
    elif mouth == "smile":
        D.append(("line", [(u, my + 0.04 - 0.09 * (1 - (u / 0.16) ** 2)) for u in [i * 0.032 - 0.16 for i in range(11)]], "#111111", 0.035))
    elif mouth == "smile_small":
        D.append(("line", [(u, my + 0.02 - 0.04 * (1 - (u / 0.11) ** 2)) for u in [i * 0.022 - 0.11 for i in range(11)]], "#111111", 0.03))
    elif mouth == "frown":
        D.append(("line", [(u, my - 0.07 + 0.07 * (1 - (u / 0.14) ** 2)) for u in [i * 0.028 - 0.14 for i in range(11)]], "#111111", 0.035))
    elif mouth == "cry":
        open_ = 0.05 + 0.02 * math.sin(t * 9)
        D.append(("poly", [(-0.13, my - 0.08)] + [(u, my - 0.08 + open_ * 2 * (1 - (u / 0.13) ** 2)) for u in [i * 0.026 - 0.13 for i in range(11)]], "#3a0d0d"))
    elif mouth == "laugh":
        pts = [(-0.17, my + 0.03), (0.17, my + 0.03)] + [(u, my + 0.03 - 0.15 * (1 - (u / 0.17) ** 2) ** 0.5) for u in [0.17 - i * 0.034 for i in range(11)]]
        D.append(("poly", pts, "#3a0d0d"))
        D.append(("poly", [(-0.15, my + 0.03), (0.15, my + 0.03), (0.13, my - 0.01), (-0.13, my - 0.01)], "#ffffff"))
    elif mouth == "o":
        if wide_eyes:
            D.append(("ellipse", 0.0, my - 0.05, 0.06, 0.085, "#3a0d0d"))
            D.append(("ellipse", 0.0, my - 0.07, 0.045, 0.05, "#ff7f8a"))
        else:
            D.append(("ellipse", 0.0, my - 0.04, 0.07, 0.09, "#3a0d0d"))
    elif mouth == "grit":
        D.append(("poly", [(-0.14, my), (0.14, my), (0.12, my - 0.08), (-0.12, my - 0.08)], "#ffffff"))
        D.append(("line", [(-0.14, my), (0.14, my), (0.12, my - 0.08), (-0.12, my - 0.08), (-0.14, my)], "#111111", 0.025))
        D.append(("line", [(-0.13, my - 0.04), (0.13, my - 0.04)], "#111111", 0.015))
    elif mouth == "smirk":
        D.append(("line", [(-0.1, my - 0.01), (0.04, my - 0.02), (0.13, my + 0.04)], "#111111", 0.035))
    elif mouth == "wavy":
        D.append(("line", [(u, my - 0.03 + 0.02 * math.sin(u * 60 + t * 8)) for u in [i * 0.028 - 0.14 for i in range(11)]], "#111111", 0.03))
    elif mouth == "flat":
        D.append(("line", [(-0.09, my - 0.02), (0.09, my)], "#111111", 0.03))
    # extras
    if freckles:
        for sx in (-1, 1):
            for (du, dv) in ((0.0, 0.0), (0.05, 0.025), (0.06, -0.03)):
                D.append(("ellipse", sx * (0.27 + du), -0.08 + dv, 0.014, 0.014, "#c97b4a"))
    if "blush" in extras:
        for s in (-1, 1):
            D.append(("ellipse", s * 0.3, -0.07, 0.08, 0.04, "#ff7aa2", 0.7))
    if "tears" in extras:
        for s in (-1, 1):
            for k in range(2):
                ph = ((t * 0.9 + k * 0.5 + (s + 1) * 0.13) % 1.0)
                D.append(("ellipse", s * (ex + 0.03), ey - 0.12 - ph * 0.32, 0.03, 0.05, "#58b6ff", 1 - ph * 0.6))
    if "sweat" in extras:
        y = 0.25 - 0.06 * ((t * 0.7) % 1.0)
        D.append(("poly", [(0.38, y + 0.08), (0.43, y - 0.02), (0.38, y - 0.06), (0.33, y - 0.02)], "#8fd3ff"))
    return D


def torso_decals(design):
    det = design.get("shirt_detail", "none")
    D = []
    if det == "stripe":
        D.append(("poly", [(-0.5, 0.05), (0.5, 0.05), (0.5, -0.12), (-0.5, -0.12)], "#ffffff", 0.85))
    elif det == "logo":
        D.append(("ellipse", 0.0, 0.1, 0.16, 0.16, "#ffffff", 0.9))
        D.append(("ellipse", 0.0, 0.1, 0.09, 0.09, design["pants"]))
    elif det == "heart":
        pts = []
        for i in range(24):
            a = 2 * math.pi * i / 24
            x = 16 * math.sin(a) ** 3
            y = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)
            pts.append((x * 0.011, 0.08 + y * 0.011))
        D.append(("poly", pts, "#ff4d8d"))
    elif det == "tie":
        D.append(("poly", [(-0.05, 0.5), (0.05, 0.5), (0.07, 0.38), (0.1, -0.15), (0.0, -0.28), (-0.1, -0.15), (-0.07, 0.38)], "#c1121f"))
    elif det == "collar":
        D.append(("poly", [(-0.25, 0.5), (0.0, 0.25), (0.25, 0.5)], "#ffffff", 0.9))
    elif det == "belt":
        D.append(("flat", [(-0.5, -0.36), (0.5, -0.36), (0.5, -0.46), (-0.5, -0.46)], design.get("belt", "#2aa198")))
    elif det == "cracks":
        acc = design.get("creature", {}).get("accent", "#2ec4b6")
        D.append(("line", [(-0.3, 0.35), (-0.1, 0.1), (-0.2, -0.15), (0.05, -0.4)], acc, 0.03))
        D.append(("line", [(0.25, 0.3), (0.1, 0.05), (0.3, -0.2)], acc, 0.03))
    elif det == "patch":
        D.append(("poly", [(0.12, -0.05), (0.35, -0.05), (0.35, -0.3), (0.12, -0.3)], "#6d4c41"))
        D.append(("line", [(-0.35, 0.3), (-0.15, 0.22)], "#4e342e", 0.02))
    if design.get("accessory") == "chain":
        D.append(("line", [(-0.3, 0.5)] + [(u, 0.5 - 0.35 * (1 - (u / 0.3) ** 2)) for u in [i * 0.06 - 0.3 for i in range(11)]], "#ffd43b", 0.04))
    return D


# ---------------------------------------------------------------- poses
def base_pose():
    return dict(lean=0.0, hp=0.0, hy=0.0, hr=0.0, aLp=0.0, aLo=0.05, aRp=0.0, aRo=0.05,
                lL=0.0, lR=0.0, bob=0.0, dx=0.0, dz=0.0, dyaw=0.0, tilt=0.0, prop=None)


def _walk(P, t, speed=1.0, amp=0.6):
    s = math.sin(t * 7.5 * speed)
    P.update(aLp=s * amp, aRp=-s * amp, lL=-s * amp, lR=s * amp, bob=abs(math.cos(t * 7.5 * speed)) * 0.15 * speed)


def pose_for(action, t, p, side=1, seed=0.0, dur=3.0):
    """Return (pose, facing_override) for an action at time t (s) / progress p (0..1).

    side: +1 if the actor stands on the right half of the stage, -1 on the left.
    Movement actions return dx/dz offsets relative to the actor's mark.
    """
    P = base_pose()
    face = None  # yaw override in radians (world), None = keep stage facing
    breath = math.sin(t * 2.2 + seed * 5) * 0.03
    P["bob"] = breath * 0.5
    P["aLo"] = 0.06 + breath
    P["aRo"] = 0.06 - breath
    a = action

    if a in ("idle", "stand", "listen"):
        P["hy"] = math.sin(t * 0.9 + seed) * 0.12
    elif a == "talk":
        g = math.sin(t * 3.1 + seed)
        P.update(aRp=0.45 + 0.25 * g, aRo=0.25, hp=0.05 * math.sin(t * 4.0), hr=0.05 * g)
    elif a in ("walk", "walk_in", "walk_out", "run", "run_in", "run_away"):
        run = a.startswith("run")
        speed = 1.7 if run else 1.0
        if a in ("walk_in", "run_in"):
            k = ease(clamp(p / (0.4 if run else 0.5)))
            P["dx"] = side * (6.0 if not run else 7.5) * (1 - k)
            moving = k < 0.999
            if moving:
                face = math.pi / 2 * (-side)  # walking toward the mark
        elif a in ("walk_out", "run_away"):
            k = ease(clamp((p - 0.15) / 0.85))
            P["dx"] = side * (11.0 if not run else 16.0) * k
            moving = k > 0.001
            if moving:
                face = math.pi / 2 * side
        else:
            moving = True
        if moving:
            _walk(P, t, speed=speed, amp=0.85 if run else 0.6)
            if run:
                P["lean"] = 0.25
        elif a in ("walk_in", "run_in"):
            g = math.sin(t * 3.1 + seed)
            P.update(aRp=0.35 + 0.2 * g, aRo=0.2)
    elif a == "point":
        k = ease(clamp(p / 0.2))
        P.update(aRp=1.5 * k, aRo=0.05, hp=-0.05, lean=-0.05 * k)
    elif a in ("shock", "gasp"):
        k = ease(clamp(p / 0.12))
        jump = math.sin(clamp(p / 0.25) * math.pi) * 0.9
        P.update(aLp=2.85 * k, aRp=2.85 * k, aLo=0.42 * k, aRo=0.42 * k, bob=jump, lean=-0.18 * k, dz=-0.6 * k)
    elif a in ("scared", "tremble"):
        sh = math.sin(t * 40) * 0.04
        P.update(aLp=1.2, aRp=1.2, aLo=-0.35, aRo=-0.35, lean=-0.12, dx=sh, hp=-0.1)
    elif a == "cry":
        sob = math.sin(t * 8) * 0.05
        P.update(hp=0.3 + sob, aLp=1.55, aRp=1.55, aLo=-0.28, aRo=-0.28, lean=0.12 + sob, bob=sob)
    elif a == "laugh":
        b = abs(math.sin(t * 9)) * 0.2
        P.update(lean=-0.2, hp=-0.25, aRp=0.6, aRo=-0.5, aLp=0.2, aLo=0.3, bob=b)
    elif a == "angry":
        sh = math.sin(t * 30) * 0.03
        stomp = max(0.0, math.sin(t * 6)) * 0.35
        P.update(aLo=0.35, aRo=0.35, aLp=-0.25, aRp=-0.25, lean=0.1, dx=sh, lL=-stomp, hp=0.08)
    elif a in ("push", "fight", "punch", "slap"):
        if a == "fight":
            ph = (t * 2.6) % 1.0
            arm = "aRp" if int(t * 2.6) % 2 == 0 else "aLp"
            P[arm] = 1.6 * math.sin(ph * math.pi)
            P.update(lean=0.15, aLo=0.2, aRo=0.2, bob=0.05 * math.sin(t * 10))
        else:
            k = clamp((p - 0.15) / 0.12)
            thrust = math.sin(k * math.pi) if k < 1 else 0.0
            P.update(aRp=0.4 + 1.3 * thrust, aLp=0.3 + 1.3 * thrust if a == "push" else 0.2, lean=0.25 * thrust, dz=0.3 * thrust)
    elif a in ("fall", "knocked_back", "get_pushed"):
        k = ease(clamp((p - 0.2) / 0.25))
        P.update(lean=-1.45 * k, bob=-0.4 * k, dz=-1.5 * k, aLp=1.2 * k, aRp=1.2 * k, aLo=0.6 * k, aRo=0.6 * k, lL=-0.6 * k, lR=-0.3 * k)
    elif a == "hug":
        k = ease(clamp(p / 0.25))
        P.update(aLp=1.5 * k, aRp=1.5 * k, aLo=-0.35 * k, aRo=-0.35 * k, lean=0.08 * k, hr=0.15 * k)
    elif a == "sit":
        P.update(lL=-1.57, lR=-1.57, bob=-0.0 + breath * 0.3, aLp=0.6, aRp=0.6)
    elif a == "dance":
        b = math.sin(t * 8)
        P.update(aLp=1.2 + 0.8 * b, aRp=1.2 - 0.8 * b, aLo=0.6, aRo=0.6, hr=0.2 * b, bob=abs(b) * 0.25, lL=0.3 * b, lR=-0.3 * b, dyaw=0.25 * math.sin(t * 4))
    elif a == "facepalm":
        k = ease(clamp(p / 0.25))
        P.update(aRp=2.3 * k, aRo=-0.55 * k, hp=0.3 * k, lean=0.05)
    elif a == "think":
        P.update(aRp=2.0, aRo=-0.5, aLp=0.9, aLo=-0.35, hr=0.15, hy=0.15 + 0.05 * math.sin(t))
    elif a == "wave":
        P.update(aRp=2.6, aRo=0.35 + 0.35 * math.sin(t * 10))
    elif a == "shrug":
        k = math.sin(clamp(p / 0.4) * math.pi)
        P.update(aLo=0.8 * k + 0.1, aRo=0.8 * k + 0.1, aLp=0.6 * k, aRp=0.6 * k, hr=0.15 * k, bob=0.1 * k)
    elif a == "clap":
        c = abs(math.sin(t * 9))
        P.update(aLp=1.3, aRp=1.3, aLo=-0.1 - 0.35 * c, aRo=-0.1 - 0.35 * c, bob=0.05 * c)
    elif a == "phone":
        P.update(aRp=1.4, aRo=-0.35, hp=0.25, aLp=0.9, aLo=-0.3, prop="phone")
    elif a == "sneak":
        P.update(lean=0.35, bob=-0.25, aLp=0.6, aRp=0.6, aLo=0.3, aRo=0.3, hy=math.sin(t * 2) * 0.4)
        P["dx"] = side * (1.5 - 3.0 * p)
    elif a == "kneel":
        P.update(lL=-1.57, lR=0.0, bob=-1.0, lean=0.12, hp=0.25, aRp=0.5, aRo=0.0, aLp=0.3)
    elif a == "smug":
        P.update(aLo=-0.5, aRo=-0.5, aLp=0.4, aRp=0.4, lean=-0.06, hp=-0.12, hr=0.1)
    elif a == "sad":
        P.update(hp=0.3, lean=0.1, aLo=0.0, aRo=0.0)
    elif a in ("jump", "celebrate"):
        j = abs(math.sin(t * 5)) * 1.2
        P.update(bob=j, aLp=2.6, aRp=2.6, aLo=0.4, aRo=0.4)
    elif a == "lie":
        P.update(lean=-1.57, bob=-1.5, dz=-1.0)
    else:  # unknown action → idle
        P["hy"] = math.sin(t * 0.9 + seed) * 0.12
    return P, face


# ---------------------------------------------------------------- geometry
def build_avatar(design, x, z, yaw, P, emotion="neutral", t=0.0, speaking=False, seed=0.0, scale=1.0):
    """Return the list of Boxes for one avatar standing at (x, z) facing `yaw`."""
    skin, shirt, pants, shoes = design["skin"], design["shirt"], design["pants"], design["shoes"]
    # dx moves along world x (stage left/right); dz moves along the avatar's facing direction
    root = T(x + P["dx"], P["bob"], z) @ Ry(yaw + P["dyaw"]) @ T(0, 0, P["dz"])
    cre = design.get("creature")
    if cre:
        scale = scale * cre.get("scale", 2.0)
    if scale != 1.0:
        root = root @ _scale(scale)
    boxes = []
    hips = root @ T(0, 2, 0)
    torso = hips @ Rx(P["lean"]) @ T(0, 1, 0)
    boxes.append(Box(torso, (2, 2, 1), shirt, decals={"front": torso_decals(design)}))
    # head
    head = torso @ T(0, 1.0, 0) @ Ry(P["hy"]) @ Rx(P["hp"]) @ Rz(P["hr"]) @ T(0, 0.62, 0)
    cre = design.get("creature")
    face = face_decals(emotion, t, speaking, seed, lashes=design.get("gender") == "f" and not cre,
                       wide_eyes=design.get("wide_eyes", False), freckles=design.get("freckles", False),
                       glow=cre["eyes"] if cre else None)
    acc = design.get("accessory", "none")
    if acc in ("glasses", "glasses_gold"):
        col = "#d4af37" if acc == "glasses_gold" else "#111111"
        for s in (-1, 1):
            face.append(("line", [(s * 0.19 - 0.11, 0.15), (s * 0.19 + 0.11, 0.15), (s * 0.19 + 0.11, -0.01), (s * 0.19 - 0.11, -0.01), (s * 0.19 - 0.11, 0.15)], col, 0.03))
        face.append(("line", [(-0.08, 0.12), (0.08, 0.12)], col, 0.03))
    boxes.append(Box(head, (1.25, 1.2, 1.2), skin, decals={"front": face}, round=0.34 if not design.get("creature") else 0.0))
    if design.get("creature"):
        boxes += _creature_parts(design, torso, head)
    else:
        boxes += _hair(design, head)
    if design.get("accessory") == "scarf":
        sc = design.get("scarf_color", "#d62828")
        boxes.append(Box(torso @ T(0, 0.92, 0.0), (2.08, 0.38, 1.12), sc))
        boxes.append(Box(torso @ T(0.45, 0.45, 0.58) @ Rz(0.15), (0.42, 0.8, 0.14), sc))
    # arms
    for s, pk, ok in ((-1, "aLp", "aLo"), (1, "aRp", "aRo")):
        sh = torso @ T(1.5 * s, 0.9, 0) @ Rz(P[ok] * s) @ Rx(-P[pk])
        boxes.append(Box(sh @ T(0, -0.35, 0), (1.0, 0.9, 1.0), shirt))
        boxes.append(Box(sh @ T(0, -1.35, 0), (0.96, 1.1, 0.96), skin))
        if s == 1 and P.get("prop") == "phone":
            boxes.append(Box(sh @ T(0, -1.95, 0.35) @ Rx(0.3), (0.55, 0.95, 0.12), "#111111",
                             decals={"front": [("flat", [(-0.42, 0.45), (0.42, 0.45), (0.42, -0.45), (-0.42, -0.45)], "#5ad1ff")]}))
        if s == 1 and P.get("prop") == "ring":
            boxes.append(Box(sh @ T(0, -2.0, 0.3), (0.5, 0.4, 0.5), "#c1121f"))
            boxes.append(Box(sh @ T(0, -1.75, 0.3), (0.2, 0.2, 0.2), "#ffd43b", emissive=True))
    # legs
    for s, k in ((-1, "lL"), (1, "lR")):
        hip = hips @ T(0.5 * s, 0, 0) @ Rx(P[k])
        boxes.append(Box(hip @ T(0, -0.8, 0), (0.98, 1.6, 1.0), pants))
        boxes.append(Box(hip @ T(0, -1.8, 0.05), (1.0, 0.4, 1.1), shoes))
    return boxes


def _creature_parts(d, torso, head):
    c = d["creature"]
    acc, body = c["accent"], c["body"]
    parts = c.get("parts", [])
    B = []
    if "shoulders" in parts:
        for s in (-1, 1):
            B.append(Box(torso @ T(1.55 * s, 1.0, 0), (1.35, 0.5, 1.3), acc))
    if "helmet" in parts:
        B.append(Box(head @ T(0, 0.45, -0.05), (1.4, 0.5, 1.35), acc))
        B.append(Box(head @ T(0, -0.05, 0.62), (1.3, 0.12, 0.08), acc))
    if "plume" in parts:
        B.append(Box(head @ T(0, 1.0, -0.2), (0.25, 0.8, 1.2), "#c1121f"))
    if "horns" in parts:
        for s in (-1, 1):
            B.append(Box(head @ T(0.5 * s, 0.85, 0.0) @ Rz(-0.35 * s), (0.25, 0.8, 0.25), "#f1e6cf" if body != "#f1f5fa" else "#9fb8cc"))
    if "hat" in parts:
        B.append(Box(head @ T(0, 0.65, 0), (1.9, 0.15, 1.7), "#111111"))
        B.append(Box(head @ T(0, 0.95, 0), (1.2, 0.6, 1.2), "#111111"))
    if "antenna" in parts:
        B.append(Box(head @ T(0, 0.95, 0), (0.12, 0.7, 0.12), "#cccccc"))
        B.append(Box(head @ T(0, 1.35, 0), (0.25, 0.25, 0.25), acc, emissive=True))
    if "mask" in parts:
        B.append(Box(head @ T(0, 0.0, 0.64), (1.0, 1.0, 0.1), acc, decals={"front": [
            ("flat", [(-0.35, 0.12), (-0.08, 0.05), (-0.08, -0.03), (-0.35, 0.04)], c["eyes"]),
            ("flat", [(0.35, 0.12), (0.08, 0.05), (0.08, -0.03), (0.35, 0.04)], c["eyes"]),
            ("flat", [(-0.25, -0.25), (0.25, -0.25), (0.25, -0.32), (-0.25, -0.32)], "#1b1b10")]}))
    if "fur" in parts:
        B.append(Box(head @ T(0, 0.6, -0.1), (1.45, 0.3, 1.3), body))
        B.append(Box(torso @ T(0, 0.2, -0.05), (2.25, 2.1, 1.2), _tone(body, 0.95)))
    return B


def _tone(h, k):
    h = h.lstrip("#")
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, int(h[i:i + 2], 16) * k))) for i in (0, 2, 4))


def creature_design(kind, name="Guardian"):
    from .themes import CREATURES
    c = dict(CREATURES.get(kind) or CREATURES["stone_golem"])
    body, acc = c["body"], c["accent"]
    det = {"stone_golem": "cracks", "stone_idol": "cracks", "black_knight": "stripe"}.get(kind, "none")
    return {"name": name, "gender": "m", "skin": body, "shirt": body, "pants": _tone(body, 0.8), "shoes": acc,
            "hair": "none", "hair_color": body, "accessory": "none", "shirt_detail": det, "creature": c,
            "creature_kind": kind}


def villager_design(theme, rng, name="villager", gender=None):
    from .themes import THEMES
    th = THEMES.get(theme) or THEMES["desert_kingdom"]
    g = gender or rng.choice("fm")
    return {"name": name, "gender": g, "skin": rng.choice(SKINS), "shirt": rng.choice(th["clothes"]),
            "pants": rng.choice(th["pants"]), "shoes": rng.choice(["#5a3d2b", "#3b2a20", "#222222"]),
            "hair": rng.choice(HAIR_F if g == "f" else HAIR_M),
            "hair_color": rng.choice(["#1d1410", "#3b2416", "#6b3e1f", "#2a1d14", "#e8d08a"]),  # never the hero's orange
            "accessory": "none", "shirt_detail": "belt", "belt": th["belt"]}


def hero_design(theme, gender="m", name="Me"):
    from .themes import THEMES, HERO
    th = THEMES.get(theme) or THEMES["desert_kingdom"]
    d = dict(HERO)
    def red(h):  # the shirt must not swallow the hero's red scarf
        r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
        return r > 120 and r > 1.8 * g and r > 1.6 * b
    shirt = next((c for c in th["clothes"] if not red(c)), "#f2e8d5")
    d.update(name=name, gender=gender, shirt=shirt, pants=th["pants"][0], shirt_detail="belt",
             belt=th["belt"], wide_eyes=True)
    if gender == "f":
        d.update(hair="ponytail")
    return d


def _scale(s):
    import numpy as np
    return np.diag([s, s, s, 1.0])


def _hair(d, head):
    c = d["hair_color"]
    st = d["hair"]
    acc = d.get("accessory", "none")
    B = []
    if st in ("short", "spiky", "fade", "ponytail", "bun", "long", "pigtails", "cap", "messy"):
        thick = 0.22 if st == "fade" else 0.32
        # sits on top of the head and never reaches past the face plane (z = 0.6)
        B.append(Box(head @ T(0, 0.6 + thick / 2, -0.03), (1.33, thick, 1.26), c))
        B.append(Box(head @ T(0, 0.12, -0.56), (1.33, 1.0 if st != "fade" else 0.7, 0.24), c))
        if st != "fade":
            for s in (-1, 1):
                B.append(Box(head @ T(0.65 * s, 0.32, -0.2), (0.12, 0.55, 0.8), c))
    if st == "messy":
        tufts = [(-0.45, 0.85, 0.35, 0.5), (-0.12, 0.92, 0.45, -0.3), (0.22, 0.9, 0.3, 0.4), (0.5, 0.82, 0.1, -0.5),
                 (-0.3, 0.88, -0.25, 0.2), (0.15, 0.86, -0.35, -0.2), (0.0, 0.95, 0.1, 0.1)]
        for (xx, yy, zz, rot) in tufts:
            B.append(Box(head @ T(xx, yy, zz) @ Rz(rot) @ Rx(-0.3), (0.42, 0.42, 0.5), c))
        B.append(Box(head @ T(0.25, 0.58, 0.56) @ Rz(-0.4), (0.6, 0.22, 0.16), c))
        B.append(Box(head @ T(-0.3, 0.6, 0.56) @ Rz(0.3), (0.45, 0.2, 0.16), c))
    if st == "spiky":
        for i, xx in enumerate((-0.45, -0.15, 0.15, 0.45)):
            B.append(Box(head @ T(xx, 0.92, 0.1 - i % 2 * 0.25) @ Rz(0.35 * (1 if xx < 0 else -1)) @ Rx(-0.4), (0.3, 0.55, 0.3), c))
    elif st == "long":
        B.append(Box(head @ T(0, -0.45, -0.58), (1.36, 2.0, 0.3), c))
        for s in (-1, 1):
            B.append(Box(head @ T(0.69 * s, -0.25, -0.12), (0.2, 1.55, 0.85), c))
        # fringe
        B.append(Box(head @ T(0, 0.57, 0.5), (1.3, 0.2, 0.22), c))
    elif st == "ponytail":
        B.append(Box(head @ T(0, 0.15, -0.85) @ Rx(0.35), (0.42, 1.2, 0.42), c))
    elif st == "bun":
        B.append(Box(head @ T(0, 0.95, -0.25), (0.6, 0.5, 0.6), c))
    elif st == "pigtails":
        for s in (-1, 1):
            B.append(Box(head @ T(0.85 * s, 0.05, -0.15) @ Rz(0.25 * s), (0.4, 1.0, 0.4), c))
    if st == "cap" or acc == "cap":
        capc = d.get("cap_color", d["shirt"] if d["shirt"] not in ("#ffffff",) else "#d62828")
        B.append(Box(head @ T(0, 0.72, -0.02), (1.36, 0.42, 1.32), capc))
        B.append(Box(head @ T(0, 0.58, 0.85), (1.2, 0.1, 0.6), capc))
    if acc == "crown":
        B.append(Box(head @ T(0, 0.95, 0), (1.0, 0.35, 1.0), "#ffd43b", emissive=False))
        for xx in (-0.38, 0.0, 0.38):
            B.append(Box(head @ T(xx, 1.22, 0.38), (0.18, 0.25, 0.18), "#ffd43b"))
        B.append(Box(head @ T(0, 0.98, 0.51), (0.2, 0.18, 0.05), "#e63946", emissive=True))
    if acc == "bow":
        for s in (-1, 1):
            B.append(Box(head @ T(0.35 + 0.2 * s, 0.95, 0.1) @ Rz(0.5 * s), (0.35, 0.25, 0.15), "#ff4d8d"))
    return B
