"""Small test meshes as (n, 3, 3) triangle arrays, in millimetres."""
import numpy as np


def grid_surface(fn, x0, x1, y0, y1, n=60):
    xs = np.linspace(x0, x1, n)
    ys = np.linspace(y0, y1, n)
    X, Y = np.meshgrid(xs, ys)
    Z = fn(X, Y)
    P = np.stack([X, Y, Z], axis=-1)
    a, b, c, d = P[:-1, :-1], P[:-1, 1:], P[1:, 1:], P[1:, :-1]
    t1 = np.stack([a, b, c], axis=-2).reshape(-1, 3, 3)
    t2 = np.stack([a, c, d], axis=-2).reshape(-1, 3, 3)
    return np.concatenate([t1, t2])


def box(x0, y0, z0, x1, y1, z1):
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
         (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return v[np.array(f)]


def sphere(r, cx=0.0, cy=0.0, cz=0.0, seg=48, rings=24):
    th = np.linspace(0, np.pi, rings + 1)
    ph = np.linspace(0, 2 * np.pi, seg + 1)
    T, P = np.meshgrid(th, ph, indexing="ij")
    pts = np.stack([cx + r * np.sin(T) * np.cos(P), cy + r * np.sin(T) * np.sin(P), cz + r * np.cos(T)], -1)
    a, b, c, d = pts[:-1, :-1], pts[:-1, 1:], pts[1:, 1:], pts[1:, :-1]
    return np.concatenate([np.stack([a, b, c], -2).reshape(-1, 3, 3), np.stack([a, c, d], -2).reshape(-1, 3, 3)])


def car_panel(length=800.0, width=500.0, height=120.0, n=80):
    """A smooth, double-curved bonnet-like panel standing on its base (open mesh)."""
    def f(X, Y):
        u = X / length
        v = (Y - width / 2) / (width / 2)
        return height * (0.35 + 0.65 * np.sin(np.pi * np.clip(u, 0, 1)) ** 0.7) * (1 - 0.55 * v ** 2) + 10 * np.sin(6 * u)
    return grid_surface(f, 0.0, length, 0.0, width, n)
