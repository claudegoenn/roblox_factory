"""Tiny software 3D renderer for blocky (Roblox-style) worlds, drawn with cairo.

World units are "studs". Y is up, +Z points toward the default camera.
Everything is a box (with optional flat decals on its faces) or a big flat quad.
Painter's algorithm per box + near-plane clipping is enough for this art style.
"""
import math
import numpy as np

from .gfx import cairo, normalize, hex_rgb, shade

NEAR = 0.15
LIGHT = normalize([-0.45, 0.85, 0.55])

# local corner layout of a unit box centred on the origin
_CORNERS = np.array([[x, y, z, 1.0] for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)])
# faces as corner indices (counter-clockwise seen from outside) + local normal + name
_FACES = [
    ((1, 3, 7, 5), (0, 0, 1), "front"),   # +z
    ((4, 6, 2, 0), (0, 0, -1), "back"),   # -z
    ((5, 7, 6, 4), (1, 0, 0), "right"),   # +x
    ((0, 2, 3, 1), (-1, 0, 0), "left"),   # -x
    ((2, 6, 7, 3), (0, 1, 0), "top"),     # +y
    ((0, 1, 5, 4), (0, -1, 0), "bottom"),  # -y
]
# axes (u to the right, v up) for drawing decals on a face, in box-local unit coords
_FACE_AXES = {
    "front": ((1, 0, 0), (0, 1, 0), (0, 0, 0.5)),
    "back": ((-1, 0, 0), (0, 1, 0), (0, 0, -0.5)),
    "right": ((0, 0, -1), (0, 1, 0), (0.5, 0, 0)),
    "left": ((0, 0, 1), (0, 1, 0), (-0.5, 0, 0)),
    "top": ((1, 0, 0), (0, 0, -1), (0, 0.5, 0)),
}


class Camera:
    def __init__(self, eye, target, fov=50.0, width=1080, height=1920, roll=0.0):
        self.W, self.H = width, height
        self.set(eye, target, fov, roll)

    def set(self, eye, target, fov=50.0, roll=0.0):
        self.eye = np.asarray(eye, float)
        f = normalize(np.asarray(target, float) - self.eye)
        r = normalize(np.cross(f, [0, 1, 0]))
        u = np.cross(r, f)
        if roll:
            c, s = math.cos(roll), math.sin(roll)
            r, u = r * c + u * s, -r * s + u * c
        self.f, self.r, self.u = f, r, u
        self.focal = (self.H / 2) / math.tan(math.radians(fov) / 2)

    def to_view(self, pts):
        d = pts[:, :3] - self.eye
        return np.stack([d @ self.r, d @ self.u, d @ self.f], axis=1)

    def project_view(self, v):
        z = np.maximum(v[:, 2], 1e-6)
        sx = self.W / 2 + v[:, 0] / z * self.focal
        sy = self.H / 2 - v[:, 1] / z * self.focal
        return np.stack([sx, sy], axis=1)


def _clip_near(poly):
    """Sutherland-Hodgman clip of a view-space polygon against z = NEAR."""
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ina, inb = a[2] >= NEAR, b[2] >= NEAR
        if ina:
            out.append(a)
        if ina != inb:
            t = (NEAR - a[2]) / (b[2] - a[2])
            out.append(a + (b - a) * t)
    return out


class Box:
    __slots__ = ("M", "size", "color", "decals", "emissive", "corners", "radius", "round")

    def __init__(self, M, size, color, decals=None, emissive=False, static=False, round=0.0):
        self.round = round  # corner radius (same units as size); 0 = sharp box
        self.M = M
        self.size = size
        self.color = hex_rgb(color)
        self.decals = decals  # {face_name: [decal, ...]}
        self.emissive = emissive
        self.corners = None
        sc = max(np.linalg.norm(M[:3, 0]), np.linalg.norm(M[:3, 1]), np.linalg.norm(M[:3, 2]))
        self.radius = 0.5 * float(np.linalg.norm(size)) * sc
        if static:
            self.corners = self.world_corners()

    def world_corners(self):
        if self.corners is not None:
            return self.corners
        sc = np.diag([self.size[0], self.size[1], self.size[2], 1.0])
        return (_CORNERS @ (self.M @ sc).T)[:, :3]



_RB_CACHE = {}


def _rounded_grid(size, r, seg=3):
    """Vertices + normals of a rounded box as 6 faces of (n x n) grids, in box-local scaled units."""
    key = (tuple(round(float(x), 4) for x in size), round(float(r), 4), seg)
    if key in _RB_CACHE:
        return _RB_CACHE[key]
    h = np.array(size, float) / 2
    r = min(r, float(h.min()) * 0.98)
    ih = h - r

    def samples(a):
        # fine near the edges (arc), one wide cell across the flat middle
        e = [i / seg for i in range(seg + 1)]
        lo = [-h[a] + r * t for t in e]
        hi = [h[a] - r + r * t for t in e]
        return np.array(lo + hi)

    faces = []
    for ax in range(3):
        u_ax, v_ax = [a for a in range(3) if a != ax]
        us, vs = samples(u_ax), samples(v_ax)
        for sign in (1, -1):
            P = np.zeros((len(us), len(vs), 3))
            for i, u in enumerate(us):
                for j, v in enumerate(vs):
                    p = np.zeros(3)
                    p[ax] = sign * h[ax]; p[u_ax] = u; p[v_ax] = v
                    q = np.clip(p, -ih, ih)
                    d = p - q
                    n = d / (np.linalg.norm(d) + 1e-9)
                    P[i, j] = q + n * r
            faces.append(P)
    _RB_CACHE[key] = faces
    return faces


class Quad:
    """Big flat polygon (floor, wall, sky panel, landmark face) given in world coords."""

    def __init__(self, pts, color, emissive=False, alpha=1.0, layer=0):
        self.pts = np.asarray(pts, float)
        self.color = hex_rgb(color)
        self.emissive = emissive
        self.alpha = alpha
        self.layer = layer  # lower layers draw first (0 = ground, 1 = shadows, 2 = walls/landmarks)


class Renderer:
    def __init__(self, ctx, cam, light=None):
        """light: dict(color=(r,g,b) tint, ambient=float, diffuse=float, fog=(r,g,b), fog_start, fog_end, dir=vec)."""
        self.ctx = ctx
        self.cam = cam
        L = light or {}
        self.tint = np.array(L.get("color", (1.0, 1.0, 1.0)))
        self.ambient = L.get("ambient", 0.62)
        self.diffuse = L.get("diffuse", 0.48)
        self.fog = np.array(L["fog"]) if L.get("fog") is not None else None
        self.fog_start = L.get("fog_start", 40.0)
        self.fog_end = L.get("fog_end", 160.0)
        self.light_dir = normalize(L["dir"]) if L.get("dir") is not None else LIGHT
        self.emissive_boost = L.get("emissive_boost", 1.0)
        self._depth = 0.0

    # ---------- primitive drawing ----------
    def _fill_poly(self, pts2d, rgb, alpha=1.0, stroke=None):
        ctx = self.ctx
        ctx.move_to(*pts2d[0])
        for p in pts2d[1:]:
            ctx.line_to(*p)
        ctx.close_path()
        if alpha >= 1.0:
            ctx.set_source_rgb(*rgb)
        else:
            ctx.set_source_rgba(*rgb, alpha)
        if stroke:
            ctx.fill_preserve()
            ctx.set_source_rgba(*stroke[0])
            ctx.set_line_width(stroke[1])
            ctx.stroke()
        else:
            ctx.fill_preserve()
            # hairline of the same colour hides AA seams between faces
            ctx.set_line_width(1.0)
            ctx.stroke()

    def _lit(self, rgb, normal, emissive=False):
        if emissive:
            c = np.minimum(1.0, np.array(rgb) * self.emissive_boost)
        else:
            d = max(0.0, float(np.dot(normal, self.light_dir)))
            k = self.ambient + self.diffuse * d
            c = np.minimum(1.0, np.array(rgb) * k * self.tint)
        if self.fog is not None and self._depth > self.fog_start:
            f = min(1.0, (self._depth - self.fog_start) / max(1e-3, self.fog_end - self.fog_start)) ** 1.2
            f *= 0.7
            c = c * (1 - f) + self.fog * f
        return tuple(float(x) for x in c)

    def draw_quad(self, q):
        v = self.cam.to_view(q.pts)
        poly = _clip_near(list(v))
        if len(poly) < 3:
            return
        n = normalize(np.cross(q.pts[1] - q.pts[0], q.pts[2] - q.pts[0]))
        if np.dot(n, self.cam.eye - q.pts[0]) < 0:
            n = -n
        p2 = self.cam.project_view(np.array(poly))
        self._depth = float(np.mean([p[2] for p in poly]))
        if q.alpha < 1.0:
            ctx = self.ctx
            ctx.move_to(*p2[0])
            for pt in p2[1:]:
                ctx.line_to(*pt)
            ctx.close_path()
            ctx.set_source_rgba(*self._lit(q.color, n, True), q.alpha)
            ctx.fill()
            return
        self._fill_poly(p2, self._lit(q.color, n, q.emissive))

    def draw_line3d(self, a, b, rgb, width=2.0, alpha=1.0):
        v = self.cam.to_view(np.array([a, b], float))
        if v[0, 2] < NEAR and v[1, 2] < NEAR:
            return
        if v[0, 2] < NEAR:
            t = (NEAR - v[0, 2]) / (v[1, 2] - v[0, 2]); v[0] = v[0] + (v[1] - v[0]) * t
        if v[1, 2] < NEAR:
            t = (NEAR - v[1, 2]) / (v[0, 2] - v[1, 2]); v[1] = v[1] + (v[0] - v[1]) * t
        p = self.cam.project_view(v)
        ctx = self.ctx
        ctx.set_source_rgba(*rgb, alpha)
        ctx.set_line_width(width)
        ctx.move_to(*p[0]); ctx.line_to(*p[1]); ctx.stroke()

    def draw_round_box(self, b):
        cam = self.cam
        faces = _rounded_grid(b.size, b.round)
        M = b.M
        R = M[:3, :3]
        sc = max(float(np.linalg.norm(R[:, 0])), 1e-6)
        eye = cam.eye
        for P in faces:
            n_u, n_v, _ = P.shape
            W = (M @ np.concatenate([P.reshape(-1, 3), np.ones((n_u * n_v, 1))], axis=1).T).T[:, :3].reshape(n_u, n_v, 3)
            V = cam.to_view(W.reshape(-1, 3)).reshape(n_u, n_v, 3)
            for i in range(n_u - 1):
                for j in range(n_v - 1):
                    quad = (W[i, j], W[i + 1, j], W[i + 1, j + 1], W[i, j + 1])
                    nrm = np.cross(quad[1] - quad[0], quad[2] - quad[0])
                    ln = np.linalg.norm(nrm)
                    if ln < 1e-9:
                        continue
                    nrm = nrm / ln
                    c = (quad[0] + quad[2]) / 2
                    # orient the normal outward from the box centre
                    if np.dot(nrm, c - M[:3, 3]) < 0:
                        nrm = -nrm
                    if np.dot(nrm, eye - c) <= 1e-6:
                        continue
                    poly = [V[i, j], V[i + 1, j], V[i + 1, j + 1], V[i, j + 1]]
                    if min(p[2] for p in poly) < NEAR:
                        poly = _clip_near(poly)
                        if len(poly) < 3:
                            continue
                    p2 = cam.project_view(np.array(poly))
                    self._depth = float(np.mean([p[2] for p in poly]))
                    self._fill_poly(p2, self._lit(b.color, nrm, b.emissive))
        if b.decals:
            for name in b.decals:
                ln = dict((n, l) for _, l, n in _FACES)[name]
                nw = normalize(R @ np.array(ln, float))
                fc = (M @ np.array([ln[0] * 0.5 * b.size[0], ln[1] * 0.5 * b.size[1], ln[2] * 0.5 * b.size[2], 1.0]))[:3]
                if np.dot(nw, eye - fc) <= 1e-6:
                    continue
                self._depth = float(np.dot(fc - eye, cam.f))
                self._draw_decals(b, name, nw)

    def draw_box(self, b):
        if b.round > 0:
            return self.draw_round_box(b)
        wc = b.world_corners()
        v = self.cam.to_view(wc)
        R = b.M[:3, :3]
        center = wc.mean(axis=0)
        for idx, ln, name in _FACES:
            nw = normalize(R @ np.array(ln, float))
            fc = wc[list(idx)].mean(axis=0)
            if np.dot(nw, self.cam.eye - fc) <= 1e-6:
                continue  # back face
            poly = [v[i] for i in idx]
            if min(p[2] for p in poly) < NEAR:
                poly = _clip_near(poly)
                if len(poly) < 3:
                    continue
            p2 = self.cam.project_view(np.array(poly))
            self._depth = float(np.mean([p[2] for p in poly]))
            self._fill_poly(p2, self._lit(b.color, nw, b.emissive))
            if b.decals and name in b.decals:
                # skip decals on faces that are only a few pixels big
                span = float(np.max(p2[:, 0]) - np.min(p2[:, 0])) + float(np.max(p2[:, 1]) - np.min(p2[:, 1]))
                if span > 14:
                    self._draw_decals(b, name, nw)

    def _face_point(self, b, face, u, v, lift=0.002):
        ua, va, c = _FACE_AXES[face]
        local = np.array([c[0] + ua[0] * u + va[0] * v, c[1] + ua[1] * u + va[1] * v,
                          c[2] + ua[2] * u + va[2] * v])
        # lift slightly off the surface along the face normal
        local = local + np.array(c) * 2 * lift
        sc = local * np.array(b.size)
        return (b.M @ np.array([sc[0], sc[1], sc[2], 1.0]))[:3]

    def _draw_decals(self, b, face, nw):
        cam = self.cam
        pts_cache = {}

        def proj(uvs):
            w = np.array([self._face_point(b, face, u, v) for (u, v) in uvs])
            vv = cam.to_view(w)
            if (vv[:, 2] < NEAR).any():
                return None
            return cam.project_view(vv)

        # pixels per face-unit (for line widths)
        pp = proj([(0, 0), (0.5, 0)])
        if pp is None:
            return
        px_per_unit = max(0.5, float(np.linalg.norm(pp[1] - pp[0])) * 2)
        ctx = self.ctx
        for d in b.decals[face]:
            kind = d[0]
            if kind == "ellipse":  # ("ellipse", u, v, ru, rv, color[, alpha])
                _, u, v, ru, rv, col = d[:6]
                if rv <= 0.002:
                    continue
                n = 18
                uvs = [(u + ru * math.cos(2 * math.pi * i / n), v + rv * math.sin(2 * math.pi * i / n)) for i in range(n)]
                p = proj(uvs)
                if p is None:
                    continue
                ctx.move_to(*p[0])
                for q in p[1:]:
                    ctx.line_to(*q)
                ctx.close_path()
                ctx.set_source_rgba(*hex_rgb(col), d[6] if len(d) > 6 else 1.0)
                ctx.fill()
            elif kind == "poly":  # ("poly", [(u,v)...], color[, alpha])
                p = proj(d[1])
                if p is None:
                    continue
                ctx.move_to(*p[0])
                for q in p[1:]:
                    ctx.line_to(*q)
                ctx.close_path()
                ctx.set_source_rgba(*self._lit(hex_rgb(d[2]), nw), d[3] if len(d) > 3 else 1.0)
                ctx.fill()
            elif kind == "flat":  # unlit poly, e.g. screens, glowing signs
                p = proj(d[1])
                if p is None:
                    continue
                ctx.move_to(*p[0])
                for q in p[1:]:
                    ctx.line_to(*q)
                ctx.close_path()
                ctx.set_source_rgba(*hex_rgb(d[2]), d[3] if len(d) > 3 else 1.0)
                ctx.fill()
            elif kind == "line":  # ("line", [(u,v)...], color, width_in_face_units)
                p = proj(d[1])
                if p is None:
                    continue
                ctx.set_line_cap(cairo.LINE_CAP_ROUND)
                ctx.set_line_join(cairo.LINE_JOIN_ROUND)
                ctx.move_to(*p[0])
                for q in p[1:]:
                    ctx.line_to(*q)
                ctx.set_source_rgb(*hex_rgb(d[2]))
                ctx.set_line_width(max(1.5, d[3] * px_per_unit))
                ctx.stroke()

    # ---------- full scene ----------
    def render(self, background_quads, boxes, lines=()):
        cam = self.cam
        # background quads: by layer, then farthest first
        bq = sorted(background_quads, key=lambda q: (getattr(q, "layer", 0), -float(np.dot(q.pts.mean(axis=0) - cam.eye, cam.f))))
        for q in bq:
            self.draw_quad(q)
        for (a, b, rgb, w, al) in lines:
            self.draw_line3d(a, b, rgb, w, al)
        # boxes: frustum-cull, then farthest first by centre depth
        tan_v = (cam.H / 2) / cam.focal
        tan_h = (cam.W / 2) / cam.focal
        keyed = []
        for b in boxes:
            c = b.M[:3, 3]
            d = c - cam.eye
            z = float(np.dot(d, cam.f))
            r = b.radius
            if z + r < NEAR:
                continue
            x = float(np.dot(d, cam.r)); y = float(np.dot(d, cam.u))
            zz = max(z, 0.01)
            if abs(x) - r > zz * tan_h * 1.05 + r * 0.2 or abs(y) - r > zz * tan_v * 1.05 + r * 0.2:
                continue
            if z > 1.0 and r / z * cam.focal < 0.6:  # sub-pixel
                continue
            keyed.append((z, id(b), b))
        keyed.sort(key=lambda k: -k[0])
        for depth, _, b in keyed:
            self.draw_box(b)
