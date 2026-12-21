"""Procedural themed towns for the "In this town" format.

build_scene(theme, kind, time, seed) -> dict(sky, quads, boxes, lines, light, orb, crowd, kind)

kinds: town_aerial, town_street, town_square, home_interior, great_hall, secret_passage, outskirts, landmark
Characters stand around z = 0 (x in [-4, 4]); the default camera looks toward -z.
"""
import math
import random
import zlib

from .gfx import T, Rx, Ry, Rz, hex_rgb
from .renderer3d import Box, Quad
from .themes import THEMES, TIMES

KINDS = ["town_aerial", "town_street", "town_square", "home_interior", "great_hall", "secret_passage", "outskirts", "landmark"]
KIND_ALIASES = {
    "aerial": "town_aerial", "overview": "town_aerial", "skyline": "town_aerial", "street": "town_street",
    "market": "town_street", "road": "town_street", "square": "town_square", "plaza": "town_square",
    "bell": "town_square", "home": "home_interior", "house": "home_interior", "bedroom": "home_interior",
    "room": "home_interior", "kitchen": "home_interior", "hall": "great_hall", "temple": "great_hall",
    "throne": "great_hall", "palace": "great_hall", "chamber": "great_hall", "tunnel": "secret_passage",
    "passage": "secret_passage", "underground": "secret_passage", "cave": "secret_passage", "secret": "secret_passage",
    "edge": "outskirts", "outside": "outskirts", "desert": "outskirts", "forest": "outskirts", "field": "outskirts",
    "gate": "outskirts", "outskirts": "outskirts", "landmark": "landmark", "pyramid": "landmark", "castle": "landmark",
    "mountain": "landmark", "tower": "landmark",
}


def resolve_kind(name):
    n = str(name or "").lower().replace(" ", "_")
    if n in KINDS:
        return n
    for k, v in KIND_ALIASES.items():
        if k in n:
            return v
    return "town_street"


def bx(x, y, z, sx, sy, sz, color, decals=None, M=None, emissive=False):
    """Static box with its bottom centre at (x, y, z) (in M's frame if given)."""
    m = T(x, y + sy / 2, z)
    if M is not None:
        m = M @ m
    return Box(m, (sx, sy, sz), color, decals=decals, emissive=emissive, static=True)


def _shade_hex(h, k):
    r, g, b = hex_rgb(h)
    return "#%02x%02x%02x" % tuple(int(max(0, min(1, c * k)) * 255) for c in (r, g, b))


# ------------------------------------------------------------------ pieces
def house(x, z, yaw, th, r, w=None, h=None, d=None, detail=True):
    """A house whose front (door side) faces local +x, placed at (x, z) rotated by yaw."""
    w = w or r.uniform(5.0, 7.0)
    h = h or r.uniform(4.0, 6.5)
    d = d or r.uniform(5.5, 7.5)
    M = T(x, 0, z) @ Ry(yaw)
    wall = r.choice(th["walls"])
    B = []
    dec = None
    if detail:
        dec = {"right": [
            ("flat", [(-0.12, -0.5), (0.12, -0.5), (0.12, -0.05), (-0.12, -0.05)], th["door"]),
            ("flat", [(-0.42, 0.12), (-0.24, 0.12), (-0.24, 0.34), (-0.42, 0.34)], th["window"]),
            ("flat", [(0.24, 0.12), (0.42, 0.12), (0.42, 0.34), (0.24, 0.34)], th["window"]),
            ("flat", [(-0.5, 0.42), (0.5, 0.42), (0.5, 0.47), (-0.5, 0.47)], th["trim"]),
        ]}
    B.append(bx(0, 0, 0, d, h, w, wall, decals=dec, M=M))  # depth along local x, width along z
    roof = th["roof"]
    rc = th["roof_col"]
    if roof == "flat":
        B.append(bx(0, h, 0, d + 0.3, 0.35, w + 0.3, _shade_hex(wall, 0.9), M=M))
        if r.random() < 0.5:  # second storey
            B.append(bx(-d * 0.15, h + 0.35, w * 0.12, d * 0.55, h * 0.45, w * 0.5, wall, M=M,
                        decals={"right": [("flat", [(-0.2, -0.1), (0.2, -0.1), (0.2, 0.25), (-0.2, 0.25)], th["window"])]} if detail else None))
    elif roof in ("pitched", "straw"):
        over = 1.0 if roof == "straw" else 0.5
        a = 0.62
        half = (d / 2 + over)
        for s in (-1, 1):
            m = M @ T(s * half * 0.5 * math.cos(a), h + half * 0.5 * math.sin(a), 0) @ Rz(-s * a)
            B.append(Box(m @ T(0, 0.18, 0), (half * 1.02, 0.36, w + over * 2), rc, static=True))
    elif roof == "pagoda":
        B.append(bx(0, h, 0, d + 2.0, 0.4, w + 2.0, rc, M=M))
        B.append(bx(0, h + 0.4, 0, d * 0.7, 1.2, w * 0.7, _shade_hex(wall, 0.95), M=M))
        B.append(bx(0, h + 1.6, 0, d * 0.9 + 1.0, 0.35, w * 0.9 + 1.0, rc, M=M))
    return B


def tree(x, z, kind, r, s=1.0):
    if kind == "none":
        return []
    if kind == "palm":
        lean = r.uniform(-0.25, 0.25)
        trunk = T(x, 0, z) @ Rz(lean)
        B = [Box(trunk @ T(0, 3.0 * s, 0), (0.5 * s, 6.0 * s, 0.5 * s), "#8d6e4a", static=True)]
        top = trunk @ T(0, 6.0 * s, 0)
        for k in range(5):
            m = top @ Ry(k * 2 * math.pi / 5 + r.random()) @ Rx(0.45) @ T(0, 0, 1.3 * s)
            B.append(Box(m, (0.9 * s, 0.12 * s, 2.8 * s), "#3f9d4a", static=True))
        return B
    if kind == "pine":
        B = [bx(x, 0, z, 0.6 * s, 1.5 * s, 0.6 * s, "#6d4c41")]
        for i, w in enumerate((4.0, 3.0, 2.0, 1.0)):
            B.append(bx(x, (1.2 + i * 1.3) * s, z, w * s, 1.5 * s, w * s, "#2f6b4f" if i % 2 else "#357a59"))
            B.append(bx(x, (2.5 + i * 1.3) * s, z, w * 0.8 * s, 0.25 * s, w * 0.8 * s, "#f4f8ff"))
        return B
    if kind == "cactus":
        return [bx(x, 0, z, 0.8 * s, 4.0 * s, 0.8 * s, "#4f8a3c"), bx(x + 0.8 * s, 1.8 * s, z, 0.9 * s, 0.6 * s, 0.6 * s, "#4f8a3c"),
                bx(x + 1.1 * s, 1.8 * s, z, 0.6 * s, 1.8 * s, 0.6 * s, "#4f8a3c")]
    leaf = {"oak": "#4f9a3e", "cherry": "#f7a8c8", "jungle": "#2f8a3e"}.get(kind, "#4f9a3e")
    B = [bx(x, 0, z, 0.9 * s, 3.6 * s, 0.9 * s, "#7a5535"), bx(x, 3.0 * s, z, 3.8 * s, 3.0 * s, 3.8 * s, leaf),
         bx(x + 0.5 * s, 5.6 * s, z - 0.3 * s, 2.4 * s, 1.4 * s, 2.4 * s, leaf)]
    if kind == "jungle":
        B.append(bx(x - 1.2 * s, 2.0 * s, z + 1.0 * s, 0.15 * s, 2.5 * s, 0.15 * s, "#3a7a2e"))
    return B


def torch(x, z, h=3.2):
    return [bx(x, 0, z, 0.22, h, 0.22, "#4a3324"), bx(x, h, z, 0.6, 0.3, 0.6, "#6b4a2b"),
            bx(x, h + 0.3, z, 0.42, 0.55, 0.42, "#ff8a1f", emissive=True), bx(x, h + 0.45, z, 0.22, 0.45, 0.22, "#fff27a", emissive=True)]


def lantern(x, z, h=3.2, col="#e63946"):
    return [bx(x, 0, z, 0.18, h, 0.18, "#3b2a20"), bx(x, h, z, 0.7, 0.9, 0.7, col, emissive=True)]


def stall(x, z, yaw, col, r):
    M = T(x, 0, z) @ Ry(yaw)
    B = [bx(0, 0, 0, 2.2, 1.2, 3.2, "#8d6e4a", M=M)]
    for sx in (-1, 1):
        for sz in (-1, 1):
            B.append(bx(sx * 1.0, 0, sz * 1.5, 0.15, 3.0, 0.15, "#6b4a2b", M=M))
    B.append(bx(0, 3.0, 0, 2.6, 0.25, 3.6, col, M=M,
                decals={"top": [("flat", [(-0.5, -0.17), (0.5, -0.17), (0.5, 0.17), (-0.5, 0.17)], "#ffffff", 0.8)]}))
    for i in range(3):
        B.append(bx(r.uniform(-0.6, 0.6), 1.2, r.uniform(-1.2, 1.2), 0.5, 0.4, 0.5, r.choice(["#e76f51", "#e9c46a", "#90be6d", "#f4a261"]), M=M))
    return B


def prop(x, z, kind, r):
    if kind == "pots":
        c = r.choice(["#b5562f", "#c46a3a", "#a14a28"])
        return [bx(x, 0, z, 0.9, 0.9, 0.9, c), bx(x, 0.9, z, 0.6, 0.3, 0.6, _shade_hex(c, 0.85))]
    if kind == "barrels":
        return [bx(x, 0, z, 1.0, 1.3, 1.0, "#8d5a2b",
                   decals={"front": [("flat", [(-0.5, 0.25), (0.5, 0.25), (0.5, 0.32), (-0.5, 0.32)], "#4a3324"),
                                     ("flat", [(-0.5, -0.32), (0.5, -0.32), (0.5, -0.25), (-0.5, -0.25)], "#4a3324")]})]
    return lantern(x, z, 1.4, r.choice(["#ffbe0b", "#e63946"]))


def banner_string(z, x0, x1, y, cols, r):
    """A string of pennant flags across the street; returns (line, boxes)."""
    line = ((x0, y, z), (x1, y - 0.3, z), (0.15, 0.12, 0.1), 2.0, 0.9)
    B = []
    n = int(abs(x1 - x0) / 1.3)
    for i in range(1, n):
        t = i / n
        x = x0 + (x1 - x0) * t
        sag = math.sin(math.pi * t) * 0.6
        B.append(Box(T(x, y - 0.3 * t - sag - 0.45, z) @ Rz(math.pi / 4), (0.6, 0.6, 0.05), cols[i % len(cols)], static=True))
    return line, B


def pyramid_quads(cx, cz, base, height, col, cap=None):
    hb = base / 2
    a = (cx, height, cz)
    c = [(cx - hb, 0, cz + hb), (cx + hb, 0, cz + hb), (cx + hb, 0, cz - hb), (cx - hb, 0, cz - hb)]
    Q = [Quad([c[i], c[(i + 1) % 4], a], col, layer=2) for i in range(4)]
    if cap:
        k = 0.22
        cc = [(cx + (p[0] - cx) * k, height * (1 - k), cz + (p[2] - cz) * k) for p in c]
        Q += [Quad([cc[i], cc[(i + 1) % 4], a], cap, layer=3) for i in range(4)]
    return Q


def landmark(kind, z, r, near=False, scale=1.0):
    """Big background structure. Returns (quads, boxes)."""
    Q, B = [], []
    s = scale
    if kind == "pyramids":
        Q += pyramid_quads(-30 * s, z, 60 * s, 42 * s, "#e0b878", cap="#f2d9a0")
        Q += pyramid_quads(35 * s, z - 30 * s, 80 * s, 56 * s, "#d8ad6a", cap="#f2d9a0")
        Q += pyramid_quads(90 * s, z + 10 * s, 40 * s, 26 * s, "#e3bd80")
    elif kind == "mountain":
        Q += pyramid_quads(0, z - 40, 160 * s, 80 * s, "#8a9bb0", cap="#f4f8ff")
        Q += pyramid_quads(-90 * s, z - 20, 110 * s, 55 * s, "#7d8ea3", cap="#f4f8ff")
    elif kind == "mesa":
        for (x, w, h) in ((-50, 40, 22), (20, 60, 30), (85, 35, 18)):
            B.append(bx(x * s, 0, z - r.uniform(0, 30), w * s, h * s, 30 * s, "#b5532f"))
            B.append(bx(x * s, h * s, z - 10, w * s * 0.9, 1.5 * s, 26 * s, "#c8653a"))
    elif kind == "castle":
        cz = z
        B.append(bx(0, 0, cz, 46 * s, 14 * s, 16 * s, "#a7a7a7"))
        for x in (-23, 23, -8, 8):
            B.append(bx(x * s, 0, cz + 8, 7 * s, 24 * s, 7 * s, "#9a9a9a"))
            B.append(bx(x * s, 24 * s, cz + 8, 8.5 * s, 5 * s, 8.5 * s, "#2f3e6b"))
        B.append(bx(0, 14 * s, cz, 12 * s, 16 * s, 10 * s, "#b0b0b0"))
        B.append(bx(0, 30 * s, cz, 13 * s, 5 * s, 11 * s, "#2f3e6b"))
        B.append(bx(0, 0, cz + 8.2, 5 * s, 7 * s, 0.5, "#3a2a1e"))
    elif kind == "pagoda":
        for i in range(5):
            w = (16 - i * 2.5) * s
            y = i * 6 * s
            B.append(bx(0, y, z, w * 0.7, 4.5 * s, w * 0.7, "#c1121f"))
            B.append(bx(0, y + 4.5 * s, z, w * 1.25, 1.2 * s, w * 1.25, "#38404f"))
        B.append(bx(0, 30 * s, z, 0.8 * s, 6 * s, 0.8 * s, "#ffd166"))
    elif kind == "lighthouse":
        for i in range(6):
            B.append(bx(25 * s, i * 5 * s, z, (7 - i * 0.5) * s, 5 * s, (7 - i * 0.5) * s, "#ffffff" if i % 2 else "#c1121f"))
        B.append(bx(25 * s, 30 * s, z, 4 * s, 4 * s, 4 * s, "#fff3b0", emissive=True))
        B.append(bx(25 * s, 34 * s, z, 5 * s, 1.5 * s, 5 * s, "#2b2d42"))
        Q.append(Quad([(-300, 0.03, -20), (300, 0.03, -20), (300, 0.03, z - 200), (-300, 0.03, z - 200)], "#2a7fb8", layer=1))
    elif kind == "ziggurat":
        for i in range(7):
            w = (50 - i * 6.5) * s
            B.append(bx(0, i * 4.5 * s, z, w, 4.5 * s, w, "#8a9a6a" if i % 2 else "#7d8d5e"))
        B.append(bx(0, 31.5 * s, z, 7 * s, 6 * s, 7 * s, "#6b7a50", decals={"front": [("flat", [(-0.2, -0.5), (0.2, -0.5), (0.2, 0.1), (-0.2, 0.1)], "#1b1b10")]}))
    elif kind == "tower":
        for (x, w, h) in ((0, 14, 110), (-30, 12, 70), (28, 16, 85), (-55, 10, 55), (55, 12, 60)):
            B.append(bx(x * s, 0, z - r.uniform(0, 20), w * s, h * s, w * s, "#1d1d3a",
                        decals={"front": [("flat", [(-0.45, y0), (0.45, y0), (0.45, y0 + 0.012), (-0.45, y0 + 0.012)],
                                           r.choice(["#ff2e88", "#4cc9f0", "#f9f871"])) for y0 in [k * 0.08 - 0.45 for k in range(12)]]}))
    return Q, B


def villager_spots(r, n, x_range, z_range, avoid=None):
    spots = []
    for _ in range(n * 3):
        if len(spots) >= n:
            break
        x, z = r.uniform(*x_range), r.uniform(*z_range)
        if avoid and avoid[0][0] < x < avoid[0][1] and avoid[1][0] < z < avoid[1][1]:
            continue
        act = r.choice(["walk_z", "walk_z", "idle", "talk", "idle"])
        spots.append(dict(x=x, z=z, yaw=r.choice([0.0, math.pi, r.uniform(-1.5, 1.5)]), action=act, seed=r.random() * 10))
    return spots


# ------------------------------------------------------------------ scenes
def _room_quads(floor, wall, depth=-8.0, width=8.0, height=9.0, front=16.0, ceiling=None):
    return [
        Quad([(-width, 0, front), (width, 0, front), (width, 0, depth), (-width, 0, depth)], floor, layer=0),
        Quad([(-width, 0, depth), (width, 0, depth), (width, height, depth), (-width, height, depth)], wall, layer=2),
        Quad([(-width, 0, front), (-width, 0, depth), (-width, height, depth), (-width, height, front)], _shade_hex(wall, 0.92), layer=2),
        Quad([(width, 0, depth), (width, 0, front), (width, height, front), (width, height, depth)], _shade_hex(wall, 0.92), layer=2),
        Quad([(-width, height, depth), (width, height, depth), (width, height, front), (-width, height, front)], ceiling or _shade_hex(wall, 0.8), layer=2),
    ]


def build_scene(theme, kind, time="day", seed=0):
    th = THEMES.get(theme) or THEMES["desert_kingdom"]
    kind = resolve_kind(kind)
    tm = TIMES.get(time) or TIMES["day"]
    r = random.Random(zlib.crc32(f"{theme}|{kind}|{seed}".encode()))
    Q, B, L, crowd = [], [], [], []
    sky = tm["sky"]
    orb = tm["orb"]
    fog = (35.0, 220.0)
    if th is THEMES["neon_city"] and time == "day":
        tm = TIMES["night"]; sky = tm["sky"]; orb = "moon"

    if kind in ("town_street", "town_square", "town_aerial", "outskirts", "landmark"):
        Q.append(Quad([(-400, 0, 60), (400, 0, 60), (400, 0, -500), (-400, 0, -500)], th["ground"], layer=0))

    if time in ("night", "dusk") and kind in ("town_street", "town_square", "outskirts"):
        th = dict(th, window="#ffc15a")
    if kind == "town_street":
        Q.append(Quad([(-4.5, 0.02, 40), (4.5, 0.02, 40), (4.5, 0.02, -140), (-4.5, 0.02, -140)], th["road"], layer=1))
        for side in (-1, 1):
            z = 12.0
            while z > -120:
                w = r.uniform(5.0, 7.5)
                B += house(side * (8.5 + r.uniform(0, 1.0)), z - w / 2, 0 if side < 0 else math.pi, th, r, w=w, detail=z > -70)
                if r.random() < 0.35 and z > -60:
                    B += prop(side * 5.0, z - w / 2 + r.uniform(-1.5, 1.5), th["prop"], r)
                z -= w + r.uniform(0.6, 2.0)
            for z in range(8, -70, -12):
                if th["torch"]:
                    B += torch(side * 5.2, z + side * 3)
                elif th["prop"] == "lanterns":
                    B += lantern(side * 5.2, z + side * 3, 3.0, th["banner"][0])
        for z in range(-6, -60, -13):
            line, flags = banner_string(z, -7.5, 7.5, 8.0, th["banner"], r)
            L.append(line); B += flags
        for i in range(3):
            B += stall(r.choice((-1, 1)) * 5.8, -14 - i * 15 + r.uniform(-3, 3), 0, r.choice(th["banner"]), r)
        q2, b2 = landmark(th["landmark"], -230, r)
        Q += q2; B += b2
        for k in range(10):
            B += tree(r.choice((-1, 1)) * r.uniform(14, 30), r.uniform(-120, 10), th["tree"], r, r.uniform(0.9, 1.3))
        crowd = villager_spots(r, 12, (-3.5, 3.5), (-40, -5))
    elif kind == "town_square":
        Q.append(Quad([(-16, 0.02, 30), (16, 0.02, 30), (16, 0.02, -26), (-16, 0.02, -26)], th["road"], layer=1))
        # bell tower in the middle back
        B.append(bx(0, 0, -14, 6, 16, 6, _shade_hex(th["walls"][0], 0.95),
                    decals={"front": [("flat", [(-0.3, 0.1), (0.3, 0.1), (0.3, 0.42), (-0.3, 0.42)], "#2b1d12")]}))
        B.append(bx(0, 16, -14, 7, 0.8, 7, th["trim"]))
        B.append(bx(0, 11.2, -10.8, 2.0, 2.2, 1.6, "#c8902e"))
        B.append(bx(0, 16.8, -14, 4, 3, 4, th["roof_col"]))
        for a in range(14):
            ang = math.pi * (0.1 + 0.8 * a / 13)
            x, z = -math.cos(ang) * 22, -math.sin(ang) * 22 + 6
            B += house(x, z, math.atan2(-x, -(z - 6)) - math.pi / 2, th, r)
        for x in (-7, 7):
            B += torch(x, 2) if th["torch"] else lantern(x, 2, 3.0, th["banner"][0])
        q2, b2 = landmark(th["landmark"], -230, r)
        Q += q2; B += b2
        crowd = villager_spots(r, 14, (-12, 12), (-10, 6), avoid=((-4.5, 4.5), (-2.5, 3.0)))
    elif kind == "town_aerial":
        for i in range(-6, 7):
            for j in range(0, 12):
                if r.random() < 0.12:
                    continue
                x = i * 10 + r.uniform(-1.5, 1.5)
                z = -j * 10 - 8 + r.uniform(-1.5, 1.5)
                B += house(x, z, r.choice([0, math.pi / 2, math.pi, -math.pi / 2]), dict(th, window="#ffc15a") if time in ("night", "dusk") else th, r,
                           detail=(j < 6))
                if time in ("night", "dusk") and th["torch"] and r.random() < 0.3:
                    B.append(bx(x + 4.5, 0, z + 4.5, 0.6, 3.0, 0.6, "#ff9a2f", emissive=True))
        for k in range(30):
            B += tree(r.uniform(-70, 70), r.uniform(-120, 10), th["tree"], r, r.uniform(1.0, 1.5))
        q2, b2 = landmark(th["landmark"], -200, r)
        Q += q2; B += b2
        fog = (60.0, 320.0)
    elif kind == "outskirts":
        q2, b2 = landmark(th["landmark"], -90, r, scale=0.8)
        Q += q2; B += b2
        for k in range(14):
            B += house(r.uniform(-90, -25), r.uniform(-70, -20), r.uniform(-3, 3), th, r, detail=False)
        for k in range(12):
            B += tree(r.uniform(-40, 40), r.uniform(-60, 8), th["tree"], r, r.uniform(0.9, 1.4))
        for k in range(10):
            s = r.uniform(0.6, 2.0)
            B.append(bx(r.uniform(-30, 30), 0, r.uniform(-50, 5), s * 1.4, s, s, _shade_hex(th["ground"], 0.75)))
        fog = (45.0, 260.0)
    elif kind == "landmark":
        q2, b2 = landmark(th["landmark"], -45, r, scale=0.55)
        Q += q2; B += b2
        for x in (-6, 6):
            B += torch(x, -4) if th["torch"] else lantern(x, -4, 3.0, th["banner"][0])
        for k in range(6):
            B += tree(r.choice((-1, 1)) * r.uniform(12, 30), r.uniform(-30, 5), th["tree"], r)
    elif kind == "home_interior":
        Q += _room_quads(th["floor_in"], th["interior_wall"], ceiling=_shade_hex(th["interior_wall"], 0.75))
        for z in (-6, -2, 2, 6, 10):
            B.append(bx(0, 8.3, z, 16, 0.7, 0.8, "#6b4428"))
        B += [bx(-5.2, 0, -5.2, 4.2, 1.3, 5.2, "#8d6748"), bx(-5.2, 1.3, -5.2, 4.0, 0.5, 5.0, r.choice(th["clothes"])),
              bx(-5.2, 1.8, -7.0, 2.6, 0.5, 1.2, "#f5efe0")]
        B += [bx(4.8, 0, -5.0, 3.8, 2.2, 2.4, "#7a5535"), bx(4.8, 0, -2.8, 1.2, 1.4, 1.2, "#6b4a2b")]
        B.append(bx(4.8, 2.2, -5.4, 0.5, 0.7, 0.5, "#ffcf5a", emissive=True))
        sky_col = TIMES.get(time, TIMES["day"])["sky"][1]
        B.append(bx(0, 3.6, -7.95, 3.4, 2.8, 0.1, "#6b4428",
                    decals={"front": [("flat", [(-0.42, 0.42), (0.42, 0.42), (0.42, -0.42), (-0.42, -0.42)], sky_col)]}))
        for i in range(3):
            B.append(bx(-7.6, 0, 4 - i * 1.4, 0.9, 1.0, 0.9, "#b5562f"))
        B.append(bx(7.2, 4.5, 2.0, 0.8, 0.12, 4.0, "#6b4428"))
        fog = (400.0, 900.0)
        night = time in ("night", "dusk")
        tm = dict(tm, tint=(1.05, 0.88, 0.7) if night else (1.05, 0.98, 0.9), ambient=0.6 if night else 0.68, fog=tm["fog"])
        sky = ("#2a1a10", "#3a2616") if night else ("#c9a27a", "#e6c9a3")
        orb = None
    elif kind == "great_hall":
        hall = th["hall"]
        Q += _room_quads(_shade_hex(hall, 1.25), _shade_hex(hall, 0.85), depth=-80, width=11, height=16, front=20,
                         ceiling=_shade_hex(hall, 0.6))
        Q.append(Quad([(-2.2, 0.03, 20), (2.2, 0.03, 20), (2.2, 0.03, -75), (-2.2, 0.03, -75)], "#fff1b8", layer=1, emissive=True))
        for z in range(10, -72, -8):
            for x in (-7.5, 7.5):
                B.append(bx(x, 0, z, 1.8, 15, 1.8, _shade_hex(hall, 1.1),
                            decals={"front": [("flat", [(-0.5, 0.36), (0.5, 0.36), (0.5, 0.4), (-0.5, 0.4)], th["trim"])]}))
                B.append(bx(x, 0, z, 2.4, 0.8, 2.4, _shade_hex(hall, 0.8)))
            for x in (-4.0, 4.0):  # kneeling stone statues with glowing eyes
                yaw = math.pi / 2 if x < 0 else -math.pi / 2
                M = T(x, 0, z - 4) @ Ry(yaw)
                B.append(bx(0, 0, 0, 1.6, 1.4, 1.8, "#3a3a44", M=M))
                B.append(bx(0, 1.4, -0.2, 1.4, 1.6, 1.0, "#44444f", M=M))
                B.append(bx(0, 3.0, 0.0, 1.0, 1.0, 1.0, "#4a4a56", M=M,
                            decals={"front": [("flat", [(-0.35, 0.05), (-0.1, 0.05), (-0.1, 0.18), (-0.35, 0.18)], "#7ff6ff"),
                                              ("flat", [(0.1, 0.05), (0.35, 0.05), (0.35, 0.18), (0.1, 0.18)], "#7ff6ff")]}))
            B += torch(-5.8, z - 2, 2.2) + torch(5.8, z - 2, 2.2)
        for i in range(5):
            B.append(bx(0, i * 0.6, -66 - i * 0.8, 14 - i * 1.5, 0.6, 4, _shade_hex(hall, 1.2)))
        B.append(bx(0, 3.0, -72, 3.4, 5.5, 1.6, "#d4a017",
                    decals={"front": [("flat", [(-0.3, -0.2), (0.3, -0.2), (0.3, 0.4), (-0.3, 0.4)], "#2ec4b6")]}))
        B.append(bx(0, 8.6, -72, 2.0, 2.0, 0.4, "#fff3b0", emissive=True))
        sky = ("#3a2508", _shade_hex(hall, 0.9))
        orb = None
        tm = dict(TIMES["golden"])
        fog = (30.0, 110.0)
    elif kind == "secret_passage":
        Q += _room_quads("#5a4a3a", "#6b5a48", depth=-90, width=3.2, height=6.5, front=14, ceiling="#4a3c2e")
        Q.append(Quad([(-3.1, 0.02, -89.9), (3.1, 0.02, -89.9), (3.1, 6.4, -89.9), (-3.1, 6.4, -89.9)], "#fff6c8", layer=3, emissive=True))
        for z in range(8, -86, -7):
            B += [bx(-2.9, 2.6, z, 0.3, 0.3, 0.3, "#4a3324"), bx(-2.75, 2.9, z, 0.35, 0.45, 0.35, "#ff9a2f", emissive=True)]
            B += [bx(2.9, 2.6, z - 3.5, 0.3, 0.3, 0.3, "#4a3324"), bx(2.75, 2.9, z - 3.5, 0.35, 0.45, 0.35, "#ff9a2f", emissive=True)]
            B.append(bx(0, 6.2, z, 6.4, 0.3, 0.6, "#3b2f24"))
        sky = ("#1a130c", "#2a2016")
        orb = None
        tm = dict(TIMES["golden"], ambient=0.5, tint=(1.05, 0.8, 0.55))
        fog = (12.0, 80.0)

    if tm.get("fog_k"):
        fog = (fog[0] * 1.6, fog[1] / tm["fog_k"])
    light = dict(color=tm["tint"], ambient=tm["ambient"], diffuse=tm["diffuse"], fog=hex_rgb(tm["fog"]) if kind != "home_interior" else None,
                 fog_start=fog[0], fog_end=fog[1], emissive_boost=1.15 if time == "night" else 1.0,
                 dir=(-0.4, 0.75, 0.55) if orb != "sun_low" else (-0.8, 0.35, 0.3))
    return dict(kind=kind, theme=theme, time=time, sky=sky, quads=Q, boxes=B, lines=L, light=light, orb=orb, crowd=crowd)
