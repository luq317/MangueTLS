"""Rizoforos (raizes-escora): cadeias que o motor descarta como raiz sao guardadas, ligadas ao fuste mais
proximo e medidas. Exploratorio: nao altera os fustes detectados."""
import math
import numpy as np

COLUNAS = ("n_rizoforos", "n_rizoforos_05m", "rizoforo_diam_med_cm", "rizoforo_diam_max_cm",
           "rizoforo_alt_max_m", "rizoforo_vol_m3")


def medidas_rizoforo(ch, p):
    z = np.asarray(ch["z"], float); x = np.asarray(ch["x"], float)
    y = np.asarray(ch["y"], float); r = np.asarray(ch["r"], float)
    o = np.argsort(z, kind="stable")
    z, x, y, r = z[o], x[o], y[o], r[o]
    compr = 0.0; vol = 0.0
    for i in range(len(z) - 1):
        L = math.sqrt((x[i + 1] - x[i]) ** 2 + (y[i + 1] - y[i]) ** 2 + (z[i + 1] - z[i]) ** 2)
        compr += L
        if max(z[i], z[i + 1]) <= p.slice_max + 1e-9:
            rm = 0.5 * (r[i] + r[i + 1])
            vol += math.pi * rm * rm * L
    return {"diam_cm": float(200.0 * np.median(r)), "compr_m": float(compr),
            "alt_max_m": float(z.max()), "vol_m3": float(vol),
            "no_nivel_05": bool(z.min() <= p.slice_min + 1e-6),
            "geom": {"z": [float(v) for v in z], "x": [float(v) for v in x],
                     "y": [float(v) for v in y], "r": [float(v) for v in r]}}


def _zero(s):
    s["_rizoforos"] = []
    s["n_rizoforos"] = 0; s["n_rizoforos_05m"] = 0
    s["rizoforo_diam_med_cm"] = 0.0; s["rizoforo_diam_max_cm"] = 0.0
    s["rizoforo_alt_max_m"] = 0.0; s["rizoforo_vol_m3"] = 0.0


def atribuir(roots, stems, p):
    """Liga cada rizoforo ao fuste de eixo mais proximo (a ate root_assign_dist, na altura do topo da raiz).
    Preenche _rizoforos e as colunas escalares em cada fuste. Devolve quantos ficaram sem arvore."""
    for s in stems:
        _zero(s)
    n_sem = 0
    for ch in roots:
        m = medidas_rizoforo(ch, p)
        g = m["geom"]; k = int(np.argmax(g["z"]))
        zt, xt, yt = g["z"][k], g["x"][k], g["y"][k]
        best, bd = None, None
        for s in stems:
            d = math.hypot(xt - np.polyval(s["_bx"], zt), yt - np.polyval(s["_by"], zt))
            if bd is None or d < bd:
                best, bd = s, d
        if best is None or bd > p.root_assign_dist:
            n_sem += 1
            continue
        best["_rizoforos"].append(m)
    for s in stems:
        rs = s["_rizoforos"]
        if not rs:
            continue
        d = [m["diam_cm"] for m in rs]
        s["n_rizoforos"] = len(rs)
        s["n_rizoforos_05m"] = sum(1 for m in rs if m["no_nivel_05"])
        s["rizoforo_diam_med_cm"] = float(np.median(d))
        s["rizoforo_diam_max_cm"] = float(max(d))
        s["rizoforo_alt_max_m"] = float(max(m["alt_max_m"] for m in rs))
        s["rizoforo_vol_m3"] = float(sum(m["vol_m3"] for m in rs))
    return n_sem
