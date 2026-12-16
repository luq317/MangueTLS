"""Classificacao de pontos em solo / tronco / raiz / outro (exploratorio).

Codigos proprios do MangueTLS (nao sao os codigos ASPRS, exceto que ficam no campo classification do LAS):
  1 = outro (copa, galhos, sub-bosque), 2 = solo, 3 = tronco, 4 = raiz (rizoforo).
Prioridade: tronco > raiz > solo > outro."""
import numpy as np
from scipy.spatial import cKDTree

CLASSE_OUTRO = 1
CLASSE_SOLO = 2
CLASSE_TRONCO = 3
CLASSE_RAIZ = 4


def _marca(tree, xyz, mask, cx, cy, z0, z1, raio_max, eixo, raio):
    """Marca em `mask` os pontos a ate raio(z) do eixo(z) com z em [z0, z1]. cx, cy, raio_max definem o
    pre-filtro horizontal (disco que contem o eixo inteiro)."""
    idx = np.asarray(tree.query_ball_point([cx, cy], raio_max, return_sorted=False), dtype=np.int64)
    if idx.size == 0:
        return
    z = xyz[idx, 2]
    k = (z >= z0) & (z <= z1)
    idx, z = idx[k], z[k]
    if idx.size == 0:
        return
    ax, ay = eixo(z)
    d = np.hypot(xyz[idx, 0] - ax, xyz[idx, 1] - ay)
    mask[idx[d <= raio(z)]] = True


def classificar_pontos(xyz_n, stems, p):
    xyz = np.asarray(xyz_n, float)
    n = len(xyz)
    cls = np.full(n, CLASSE_OUTRO, dtype=np.uint8)
    if n == 0:
        return cls
    tronco = np.zeros(n, bool)
    raiz = np.zeros(n, bool)
    if stems:
        tree = cKDTree(xyz[:, :2])
        f, m = p.class_radius_factor, p.class_margin
        meio = p.slice_step / 2.0
        for s in stems:
            h = s.get("height_m")
            if h is None or not np.isfinite(h):
                h = s.get("z_max", 0.0)
            r = f * float(s["_r"]) + m
            bx, by = s["_bx"], s["_by"]
            zs = np.linspace(0.0, max(float(h), 0.0), 8)
            axs, ays = np.polyval(bx, zs), np.polyval(by, zs)
            cx, cy = 0.5 * (axs.min() + axs.max()), 0.5 * (ays.min() + ays.max())
            R = float(np.hypot(axs - cx, ays - cy).max()) + r + 0.05
            _marca(tree, xyz, tronco, cx, cy, 0.0, float(h), R,
                   lambda z, bx=bx, by=by: (np.polyval(bx, z), np.polyval(by, z)),
                   lambda z, r=r: r)
            for rz in s.get("_rizoforos") or []:
                g = rz["geom"]
                gz, gx, gy, gr = (np.asarray(g[k], float) for k in ("z", "x", "y", "r"))
                o = np.argsort(gz, kind="stable")
                gz, gx, gy, gr = gz[o], gx[o], gy[o], gr[o]
                cx, cy = 0.5 * (gx.min() + gx.max()), 0.5 * (gy.min() + gy.max())
                rmax = f * float(gr.max()) + m
                R = float(np.hypot(gx - cx, gy - cy).max()) + rmax + 0.05
                _marca(tree, xyz, raiz, cx, cy, float(gz[0]) - meio, float(gz[-1]) + meio, R,
                       lambda z, gz=gz, gx=gx, gy=gy: (np.interp(z, gz, gx), np.interp(z, gz, gy)),
                       lambda z, gz=gz, gr=gr: f * np.interp(z, gz, gr) + m)
    cls[xyz[:, 2] <= p.class_ground_tol] = CLASSE_SOLO
    cls[raiz] = CLASSE_RAIZ
    cls[tronco] = CLASSE_TRONCO
    return cls
