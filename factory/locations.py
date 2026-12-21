"""Location sets built from boxes. Characters stand around z = 0, x in [-5, 5]."""
import random
import zlib

from .gfx import T, Ry
from .renderer3d import Box, Quad

LOCATIONS = ["school_hallway", "classroom", "cafeteria", "bedroom", "mansion", "small_house",
             "park", "street", "mall", "party"]

ALIASES = {
    "school": "school_hallway", "hallway": "school_hallway", "class": "classroom", "lunch": "cafeteria",
    "cafeteria": "cafeteria", "room": "bedroom", "bedroom": "bedroom", "home": "small_house",
    "house": "small_house", "apartment": "small_house", "kitchen": "small_house", "living_room": "small_house",
    "mansion": "mansion", "rich_house": "mansion", "outside": "park", "playground": "park", "park": "park",
    "road": "street", "neighborhood": "street", "street": "street", "store": "mall", "shop": "mall",
    "mall": "mall", "party": "party", "club": "party", "dance": "party", "prom": "party", "gym": "party",
}


def resolve(name):
    if not name:
        return "school_hallway"
    n = str(name).lower().strip().replace(" ", "_")
    if n in LOCATIONS:
        return n
    for k, v in ALIASES.items():
        if k in n:
            return v
    return "school_hallway"


def bx(x, y, z, sx, sy, sz, color, decals=None, yaw=0.0, emissive=False):
    """Box with its BOTTOM centre at (x, y, z)."""
    return Box(T(x, y + sy / 2, z) @ Ry(yaw), (sx, sy, sz), color, decals=decals, emissive=emissive)


def _room(floor, wall, depth=-8.0, width=13.0, height=11.0, front=24.0, wall2=None):
    w2 = wall2 or wall
    q = [
        Quad([(-width, 0, front), (width, 0, front), (width, 0, depth), (-width, 0, depth)], floor),
        Quad([(-width, 0, depth), (width, 0, depth), (width, height, depth), (-width, height, depth)], wall),
        Quad([(-width, 0, front), (-width, 0, depth), (-width, height, depth), (-width, height, front)], w2),
        Quad([(width, 0, depth), (width, 0, front), (width, height, front), (width, height, depth)], w2),
        Quad([(-width, height, depth), (width, height, depth), (width, height, front), (-width, height, front)], _lighten(wall, 0.55), emissive=True),
    ]
    # ceiling light panels
    for x in (-6.0, 0.0, 6.0):
        for z in (-4.0, 4.0, 12.0):
            q.append(Quad([(x - 1.6, height - 0.02, z - 0.8), (x + 1.6, height - 0.02, z - 0.8),
                           (x + 1.6, height - 0.02, z + 0.8), (x - 1.6, height - 0.02, z + 0.8)], "#fffdf2", emissive=True))
    return q


def _lighten(hexcol, k):
    h = hexcol.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(int(c + (255 - c) * k) for c in (r, g, b))


def _grid(color=(0, 0, 0), alpha=0.08, depth=-8.0, width=13.0, front=24.0, step=4.0):
    lines = []
    x = -width
    while x <= width + 0.01:
        lines.append(((x, 0.01, depth), (x, 0.01, front), color, 1.5, alpha))
        x += step
    z = depth
    while z <= front + 0.01:
        lines.append(((-width, 0.01, z), (width, 0.01, z), color, 1.5, alpha))
        z += step
    return lines


def _outdoor(ground, horizon=-40.0, width=60.0, front=30.0):
    return [Quad([(-width, 0, front), (width, 0, front), (width, 0, horizon), (-width, 0, horizon)], ground)]


def _tree(x, z, s=1.0, leaf="#4caf50"):
    return [bx(x, 0, z, 1.0 * s, 4.0 * s, 1.0 * s, "#7f5539"),
            bx(x, 3.6 * s, z, 4.2 * s, 3.4 * s, 4.2 * s, leaf),
            bx(x + 0.6 * s, 6.4 * s, z - 0.3 * s, 2.6 * s, 1.6 * s, 2.6 * s, leaf)]


def _window(x, y, z, w=3.0, h=3.0, sky="#a8dadc", yaw=0.0):
    return bx(x, y, z, w, h, 0.15, "#ffffff", yaw=yaw,
              decals={"front": [("flat", [(-0.42, 0.42), (0.42, 0.42), (0.42, -0.42), (-0.42, -0.42)], sky),
                                ("flat", [(-0.02, 0.42), (0.02, 0.42), (0.02, -0.42), (-0.02, -0.42)], "#ffffff"),
                                ("flat", [(-0.42, 0.02), (0.42, 0.02), (0.42, -0.02), (-0.42, -0.02)], "#ffffff")]})


def build(name, seed=0):
    """Return dict(sky=(top, bottom), quads=[...], boxes=[...], lines=[...])."""
    name = resolve(name)
    r = random.Random(zlib.crc32(name.encode()) ^ seed)
    B, L = [], []
    sky = ("#7fc8ff", "#d8f0ff")

    if name == "school_hallway":
        Q = _room("#c7d3dd", "#f3e6cc", wall2="#efdcb8")
        L = _grid(alpha=0.10)
        locker_cols = ["#3a6ea5", "#3a6ea5", "#2f5d8c"]
        for i in range(12):
            x = -11 + i * 2.0
            dec = [("line", [(-0.25, 0.42), (0.25, 0.42)], "#1d3557", 0.03), ("line", [(-0.25, 0.37), (0.25, 0.37)], "#1d3557", 0.03),
                   ("flat", [(0.28, 0.02), (0.36, 0.02), (0.36, -0.06), (0.28, -0.06)], "#cfd8dc")]
            B.append(bx(x + 1, 0, -7.45, 1.92, 6.0, 1.0, locker_cols[i % 3], decals={"front": dec}))
        B.append(bx(0, 7.0, -7.9, 8.0, 1.6, 0.1, "#e63946", decals={"front": [("flat", [(-0.45, 0.3), (0.45, 0.3), (0.45, -0.3), (-0.45, -0.3)], "#ffd166")]}))
        for z in (-3, 5):
            B.append(bx(-12.6, 0, z, 0.8, 6.0, 1.9, "#3a6ea5"))
            B.append(bx(12.6, 0, z, 0.8, 6.0, 1.9, "#3a6ea5"))
    elif name == "classroom":
        Q = _room("#b98b62", "#e9f5db", wall2="#dfeec8")
        L = _grid(alpha=0.12, step=2.0)
        B.append(bx(0, 2.5, -7.85, 11, 4.2, 0.25, "#6d4c41", decals={"front": [("flat", [(-0.47, 0.44), (0.47, 0.44), (0.47, -0.44), (-0.47, -0.44)], "#2d6a4f"),
                                                                              ("line", [(-0.3, 0.2), (-0.05, 0.2), (0.1, 0.05)], "#ffffff", 0.01),
                                                                              ("line", [(0.15, -0.1), (0.35, -0.1)], "#ffffff", 0.01)]}))
        B.append(bx(6.5, 0, -5.5, 4.0, 2.4, 2.0, "#8d5524"))
        for x in (-9.5, 9.5):
            for z in (-2.5, 2.5, 7.5):
                B.append(bx(x, 0, z, 3.0, 2.2, 2.2, "#c8a27c"))
                B.append(bx(x, 2.2, z, 3.2, 0.25, 2.4, "#deb887"))
        for z in (-4, 2):
            B.append(_window(-12.9, 3.0, z, 3.5, 3.5, yaw=1.5708))
    elif name == "cafeteria":
        Q = _room("#e0e0e0", "#ffe8d6", wall2="#ffd7ba")
        L = _grid(alpha=0.09, step=2.0)
        B.append(bx(0, 0, -7.0, 18, 3.0, 1.6, "#adb5bd"))
        for i, c in enumerate(["#ffb703", "#fb8500", "#8ecae6", "#90be6d", "#f94144"]):
            B.append(bx(-6 + i * 3, 3.0, -7.0, 1.6, 0.4, 1.0, c))
        for x in (-9, 9):
            for z in (-2, 5):
                B.append(bx(x, 0, z, 5.0, 2.2, 2.6, "#577590"))
                B.append(bx(x, 2.2, z, 5.4, 0.3, 3.0, "#f1faee"))
                B.append(bx(x - 1, 2.5, z, 1.2, 0.2, 0.9, r.choice(["#e76f51", "#2a9d8f", "#e9c46a"])))
    elif name == "bedroom":
        Q = _room("#cdb4db", "#ffe5ec", wall2="#ffd6e0")
        B += [bx(-7.5, 0, -5.0, 6.0, 1.6, 4.5, "#ffffff"), bx(-7.5, 1.6, -5.0, 6.0, 0.8, 4.4, "#a2d2ff"),
              bx(-9.6, 2.4, -5.0, 1.4, 0.6, 3.2, "#ffffff"), bx(-7.5, 0, -7.4, 6.2, 3.8, 0.4, "#9d6b53")]
        B += [bx(7.5, 0, -6.0, 4.5, 2.6, 2.4, "#ddbea9"), bx(7.5, 2.6, -6.3, 1.6, 1.1, 0.12, "#222222",
              decals={"front": [("flat", [(-0.45, 0.42), (0.45, 0.42), (0.45, -0.42), (-0.45, -0.42)], "#7bdff2")]})]
        B.append(_window(0, 3.5, -7.9, 4.0, 3.5, sky="#bde0fe"))
        for x, c in ((5.0, "#ff006e"), (9.5, "#3a86ff"), (-3.5, "#ffbe0b")):
            B.append(bx(x, 5.0, -7.9, 2.0, 2.6, 0.06, c))
    elif name == "mansion":
        Q = _room("#f8f9fa", "#fff3d6", wall2="#ffeab8", height=14)
        L = _grid(color=(0.83, 0.68, 0.21), alpha=0.35, step=3.0)
        B.append(bx(0, 0.0, 6, 5.0, 0.05, 30, "#c1121f"))
        for x in (-10, -5.5, 5.5, 10):
            B.append(bx(x, 0, -6.5, 1.4, 12, 1.4, "#ffffff"))
            B.append(bx(x, 0, -6.5, 1.9, 0.8, 1.9, "#d4af37"))
            B.append(bx(x, 11.2, -6.5, 1.9, 0.8, 1.9, "#d4af37"))
        for i in range(6):
            B.append(bx(0, i * 0.7, -7.3 + i * -0.0, 7.0 - i * 0.2, 0.7, 2.4 - i * 0.3, "#f1f1f1"))
        B.append(bx(0, 10.5, 0, 3.0, 0.8, 3.0, "#d4af37"))
        B.append(bx(0, 9.9, 0, 2.0, 0.6, 2.0, "#fff3b0", emissive=True))
        B += [bx(-8.5, 0, 2.5, 2.4, 1.4, 5.0, "#6a040f"), bx(-9.5, 0, 2.5, 0.8, 3.0, 5.0, "#6a040f")]
        B.append(bx(9.0, 0, 3.0, 1.2, 3.5, 1.2, "#d4af37"))
        B.append(bx(9.0, 3.5, 3.0, 2.0, 1.6, 2.0, "#2d6a4f"))
    elif name == "small_house":
        Q = _room("#9c6644", "#d6ccc2", wall2="#cbbfb2")
        L = _grid(color=(0.3, 0.18, 0.1), alpha=0.25, step=1.5)
        B += [bx(-7.0, 0, -5.5, 6.0, 1.6, 2.6, "#6b705c"), bx(-7.0, 0, -6.6, 6.0, 3.2, 0.8, "#6b705c"),
              bx(-7.8, 1.6, -5.2, 1.2, 0.3, 1.0, "#a5a58d")]
        B += [bx(7.0, 0, -6.0, 3.0, 2.2, 2.0, "#b08968"), bx(7.0, 2.2, -6.2, 2.4, 1.8, 1.2, "#2b2d42",
              decals={"front": [("flat", [(-0.42, 0.4), (0.42, 0.4), (0.42, -0.4), (-0.42, -0.4)], "#6c757d")]})]
        B += [bx(9.5, 0, 2.0, 1.8, 1.6, 1.8, "#c9a66b"), bx(9.3, 1.6, 2.1, 1.4, 1.2, 1.4, "#b58a4c")]
        B.append(bx(0, 9.0, -1.0, 0.4, 0.6, 0.4, "#fff3b0", emissive=True))
        B.append(_window(1.0, 3.5, -7.9, 3.0, 3.0, sky="#cfe8ef"))
        B.append(bx(-2.5, 5.5, -7.92, 1.6, 0.06, 0.05, "#7f5539"))
    elif name == "park":
        Q = _outdoor("#7cc36b")
        Q.append(Quad([(-2.0, 0.02, 30), (2.0, 0.02, 30), (2.0, 0.02, -40), (-2.0, 0.02, -40)], "#ddb892"))
        for (x, z, s) in ((-9, -8, 1.1), (-15, -18, 1.4), (10, -9, 1.0), (16, -20, 1.5), (-6, -26, 1.6), (7, -30, 1.8), (-13, 4, 0.9), (13, 6, 1.0)):
            B += _tree(x, z, s, leaf=r.choice(["#4caf50", "#43a047", "#66bb6a"]))
        B += [bx(6.5, 0, -2.5, 4.0, 1.2, 1.2, "#8d5524"), bx(6.5, 1.2, -3.1, 4.0, 1.4, 0.25, "#8d5524")]
        for _ in range(10):
            B.append(bx(r.uniform(-12, 12), 0, r.uniform(-14, 6), 0.4, 0.4, 0.4, r.choice(["#ff595e", "#ffca3a", "#ffffff", "#c77dff"])))
    elif name == "street":
        Q = _outdoor("#bdbdbd")
        Q.append(Quad([(-60, 0.02, 10), (60, 0.02, 10), (60, 0.02, 3), (-60, 0.02, 3)], "#3d3d3d"))
        for i in range(-6, 7):
            B.append(bx(i * 5.0, 0.0, 6.5, 2.4, 0.04, 0.25, "#ffffff"))
        cols = ["#e9c46a", "#f4a261", "#a8dadc", "#ffb4a2", "#cdb4db", "#90be6d"]
        for i, x in enumerate((-22, -11, 0, 11, 22)):
            c = cols[(i + seed) % len(cols)]
            B.append(bx(x, 0, -12, 9.0, 7.0, 6.0, c))
            B.append(bx(x, 7.0, -12, 10.0, 1.4, 7.0, "#6d4c41"))
            B.append(_window(x - 2.5, 3.0, -8.95, 2.2, 2.2))
            B.append(_window(x + 2.5, 3.0, -8.95, 2.2, 2.2))
            B.append(bx(x, 0, -8.95, 1.6, 3.2, 0.12, "#7f5539"))
        B += [bx(-6.0, 0, -5.5, 0.35, 7.0, 0.35, "#444444"), bx(-6.0, 7.0, -5.0, 0.6, 0.4, 1.4, "#fff3b0", emissive=True)]
        B += [bx(10.0, 0.4, 13.0, 5.5, 1.6, 2.8, "#d62828"), bx(10.3, 2.0, 13.0, 3.2, 1.2, 2.6, "#8ecae6")]
        for xx in (8.2, 11.8):
            for zz in (11.7, 14.3):
                B.append(bx(xx, 0, zz, 1.0, 1.0, 0.5, "#111111"))
        B += _tree(16, -5, 1.0) + _tree(-16, -5, 1.1)
    elif name == "mall":
        Q = _room("#eeeeee", "#fafafa", wall2="#f0f0f0", height=12, width=16)
        L = _grid(alpha=0.08, step=4.0, width=16)
        for i, (c, s) in enumerate((("#ff006e", "#ffd6e7"), ("#3a86ff", "#d6e4ff"), ("#ffbe0b", "#fff3c4"))):
            x = -10 + i * 10
            B.append(bx(x, 0, -7.8, 8.0, 7.0, 0.3, "#ffffff", decals={"front": [("flat", [(-0.45, 0.05), (0.45, 0.05), (0.45, -0.48), (-0.45, -0.48)], s)]}))
            B.append(bx(x, 7.0, -7.7, 8.0, 1.5, 0.5, c, emissive=True))
        for x in (-14, 14):
            B.append(bx(x, 0, 1.0, 1.6, 1.2, 1.6, "#bc6c25"))
            B.append(bx(x, 1.2, 1.0, 2.0, 2.6, 2.0, "#52b788"))
        B.append(bx(-6, 0, 4.0, 4.0, 1.0, 1.4, "#adb5bd"))
    else:  # party
        Q = _room("#1b1b2f", "#22223b", wall2="#2a2a4a")
        L = _grid(color=(0.55, 0.3, 1.0), alpha=0.35, step=2.0)
        for i, c in enumerate(["#ff006e", "#8338ec", "#3a86ff", "#06d6a0", "#ffbe0b", "#ff006e"]):
            B.append(bx(-10 + i * 4, 5.5, -7.9, 2.6, 2.6, 0.1, c, emissive=True))
        B += [bx(0, 0, -6.2, 6.0, 2.8, 2.0, "#111111"), bx(-1.5, 2.8, -6.2, 1.2, 0.3, 1.2, "#3a86ff", emissive=True),
              bx(1.5, 2.8, -6.2, 1.2, 0.3, 1.2, "#ff006e", emissive=True)]
        for x in (-11, 11):
            B.append(bx(x, 0, -6, 1.8, 4.5, 1.8, "#2b2d42"))
        for _ in range(8):
            x, z = r.uniform(-11, 11), r.uniform(-7, -2)
            B.append(bx(x, r.uniform(6.5, 9.0), z, 0.9, 1.1, 0.9, r.choice(["#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#6a4c93"])))
        sky = ("#0b0b1a", "#1b1b2f")
    return dict(name=name, sky=sky, quads=Q, boxes=B, lines=L)
