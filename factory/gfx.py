"""Graphics backend shim + small 3D math helpers.

Works with either pycairo (`import cairo`, has Windows wheels) or cairocffi.
"""
import math
import numpy as np

try:  # pycairo first: pip wheels bundle cairo on Windows
    import cairo  # type: ignore
except ImportError:  # pragma: no cover
    import cairocffi as cairo  # type: ignore

__all__ = ["cairo", "T", "Rx", "Ry", "Rz", "S", "normalize", "hex_rgb", "shade", "lerp", "ease", "clamp"]


def T(x, y, z):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def S(x, y, z):
    return np.diag([x, y, z, 1.0])


def Rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1.0]])


def Ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1.0]])


def Rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])


def normalize(v):
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else v


def hex_rgb(h):
    if isinstance(h, (tuple, list)):
        return tuple(float(c) for c in h[:3])
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def shade(rgb, k):
    return tuple(max(0.0, min(1.0, c * k)) for c in rgb)


def lerp(a, b, t):
    return a + (b - a) * t


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(t):
    """Smoothstep-ish ease in/out on [0,1]."""
    t = clamp(t)
    return t * t * (3 - 2 * t)
