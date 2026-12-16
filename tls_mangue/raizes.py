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


TABELA_COLS = ["arvore_id", "x", "y", "n_fustes", "n_rizoforos", "n_rizoforos_05m", "diam_med_cm",
               "diam_max_cm", "alt_max_m", "vol_0a4m_m3", "sugestao_especie", "exploratorio"]


def tabela_raizes(stems_df, p=None):
    """Uma linha por arvore com os totais dos rizoforos dos seus fustes. Exploratorio.
    `sugestao_especie` = "Rh?" quando a arvore tem root_suggest_min ou mais rizoforos (root_suggest_min = 0 desliga)
    e a especie de todos os fustes ainda e "?" (se a coluna `sp` existe)."""
    import pandas as pd
    from .arvores import agrupar_fustes
    from .config import Params
    p = p or Params()
    d = stems_df
    if len(d) == 0:
        return pd.DataFrame(columns=TABELA_COLS)
    d = d.copy()
    for c in COLUNAS:
        if c not in d.columns:
            d[c] = 0
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0)
    ids = agrupar_fustes(d).to_numpy()
    linhas = []
    for aid, g in d.groupby(ids, sort=True):
        n = int(g["n_rizoforos"].sum())
        dm = float((g["rizoforo_diam_med_cm"] * g["n_rizoforos"]).sum() / n) if n else 0.0
        sp_ok = "sp" not in g.columns or bool((g["sp"].astype(str) == "?").all())  # so sugere onde a especie ainda e "?"
        linhas.append({
            "arvore_id": int(aid), "x": float(g["x"].mean()), "y": float(g["y"].mean()),
            "n_fustes": int(len(g)), "n_rizoforos": n,
            "n_rizoforos_05m": int(g["n_rizoforos_05m"].sum()), "diam_med_cm": dm,
            "diam_max_cm": float(g["rizoforo_diam_max_cm"].max()),
            "alt_max_m": float(g["rizoforo_alt_max_m"].max()),
            "vol_0a4m_m3": float(g["rizoforo_vol_m3"].sum()),
            "sugestao_especie": "Rh?" if sp_ok and p.root_suggest_min > 0 and n >= p.root_suggest_min else "",
            "exploratorio": "sim"})
    return pd.DataFrame(linhas, columns=TABELA_COLS)


# ---------------------------------------------------------------- detector proprio (raizes em arco)
def _eixo_xy(s, z):
    return np.polyval(s["_bx"], z), np.polyval(s["_by"], z)


def _regioes(xyz_n, stems, p):
    """Para cada fuste, indices dos pontos na sua regiao (donut), cada ponto no fuste de eixo mais proximo.
    Usa cKDTree sobre os pontos filtrados por altura: custo proporcional aos pontos perto dos fustes."""
    from scipy.spatial import cKDTree
    zm = (xyz_n[:, 2] >= 0.3) & (xyz_n[:, 2] <= p.root_zmax)
    idx = np.where(zm)[0]
    if len(idx) == 0 or not stems:
        return [], idx
    tree = cKDTree(xyz_n[idx, :2])
    zr = 0.5 * (0.3 + p.root_zmax)
    melhor = np.full(len(idx), np.inf); dono = np.full(len(idx), -1, dtype=np.int64)
    for k, s in enumerate(stems):
        cx, cy = _eixo_xy(s, zr)
        # o eixo inclinado se afasta do centro (z medio) ate metade da faixa de z vezes a inclinacao horizontal
        alcance = math.hypot(s["_bx"][0], s["_by"][0]) * 0.5 * (p.root_zmax - 0.3) if len(s["_bx"]) > 1 else 0.0
        cand = np.asarray(tree.query_ball_point([cx, cy], p.root_search_radius + alcance + 0.05), dtype=np.int64)
        if len(cand) == 0:
            continue
        q = xyz_n[idx[cand]]
        ax, ay = _eixo_xy(s, q[:, 2])
        d = np.hypot(q[:, 0] - ax, q[:, 1] - ay)
        ok = (d <= p.root_search_radius) & (d < melhor[cand])
        melhor[cand[ok]] = d[ok]; dono[cand[ok]] = k
    # o ponto fica com o fuste de eixo mais proximo; so depois se tira o miolo (tronco) de cada fuste
    rmin = np.array([1.3 * s["_r"] + 0.03 for s in stems])
    dentro = (dono >= 0) & (melhor <= rmin[np.maximum(dono, 0)])
    dono[dentro] = -1
    return dono, idx


def _cadeias_do_fuste(pts, s, p, rng):
    from dataclasses import replace
    from .stems import circles_in_slice, _new_chain, _append, _predict
    from scipy.optimize import linear_sum_assignment
    pp = replace(p, r_max=p.root_r_max, r_min=p.rizo_r_min, min_inliers=p.rizo_min_inliers,
                 cluster_eps=p.rizo_cluster_eps, cluster_min_samples=p.rizo_cluster_min,
                 min_arc_deg=p.rizo_arc_deg, min_arc_sparse_deg=p.rizo_arc_deg)
    o = np.argsort(pts[:, 2]); pts = pts[o]; zs = pts[:, 2]
    chains = []
    for h in np.arange(p.rizo_slice_min, p.root_zmax + 1e-9, p.slice_step):
        a = np.searchsorted(zs, h - p.rizo_slice_thickness / 2); b = np.searchsorted(zs, h + p.rizo_slice_thickness / 2, "right")
        cands = circles_in_slice(pts[a:b, :2], pp, rng) if b - a >= p.rizo_cluster_min else []
        active = [c for c in chains if c["miss"] <= 1]
        used = set(); matched = set()
        if active and cands:
            cost = np.full((len(active), len(cands)), 1e6)
            for i, ch in enumerate(active):
                if len(ch["z"]) >= 2:
                    # extrapolacao do ultimo deslocamento
                    f = (h - ch["z"][-1]) / (ch["z"][-1] - ch["z"][-2])
                    px = ch["x"][-1] + (ch["x"][-1] - ch["x"][-2]) * f
                    py = ch["y"][-1] + (ch["y"][-1] - ch["y"][-2]) * f
                else:
                    px, py = ch["x"][-1], ch["y"][-1]
                rl = ch["r"][-1]
                # diferente de build_chains: o raio do elo e medido contra o ultimo circulo e o portao usa a posicao
                # extrapolada (raiz em arco muda rapido de posicao), alem do limite de deslocamento root_link_dist
                for j, cd in enumerate(cands):
                    dl = math.hypot(cd["x"] - ch["x"][-1], cd["y"] - ch["y"][-1])
                    dp = math.hypot(cd["x"] - px, cd["y"] - py)
                    if dl <= p.root_link_dist * (1 + ch["miss"]) and dp <= p.root_link_gate * (1 + 0.5 * ch["miss"]) \
                            and abs(cd["r"] - rl) <= max(0.04, 0.6 * rl):
                        cost[i, j] = dp + 0.1 * dl
            ri, ci = linear_sum_assignment(cost)
            for i, j in zip(ri, ci):
                if cost[i, j] < 1e5:
                    _append(active[i], h, cands[j]); used.add(j); matched.add(i)
        for i, ch in enumerate(active):
            if i not in matched:
                ch["miss"] += 1
        for j, cd in enumerate(cands):
            if j not in used:
                chains.append(_new_chain(h, cd))
    out = []
    for ch in chains:
        if len(ch["z"]) < p.rizo_min_slices:
            continue
        if min(ch["z"]) > p.rizo_zmin_max:
            continue
        z = np.array(ch["z"]); x = np.array(ch["x"]); y = np.array(ch["y"])
        ax, ay = _eixo_xy(s, z)
        d = np.hypot(x - ax, y - ay)
        k0, k1 = int(np.argmin(z)), int(np.argmax(z))
        if d[k1] > d[k0] - p.rizo_min_converge:
            continue
        out.append(ch)
    return out


def _mesma_raiz(a, b, p):
    """Mesma raiz = as duas cadeias se sobrepoem em altura (>= 0,2 m ou metade da menor) e, na faixa comum, a posicao
    horizontal interpolada difere pouco (mediana < 0,6 x o maior raio mediano, minimo 0,05 m). A interpolacao permite
    comparar cadeias em grades de z diferentes (as de roots_out comecam em slice_min, as novas em rizo_slice_min)."""
    za, zb = np.asarray(a["z"], float), np.asarray(b["z"], float)
    oa, ob = np.argsort(za), np.argsort(zb)
    za, xa, ya = za[oa], np.asarray(a["x"], float)[oa], np.asarray(a["y"], float)[oa]
    zb, xb, yb = zb[ob], np.asarray(b["x"], float)[ob], np.asarray(b["y"], float)[ob]
    lo, hi = max(za[0], zb[0]), min(za[-1], zb[-1])
    menor = min(za[-1] - za[0], zb[-1] - zb[0])
    if hi - lo < min(0.2, 0.5 * menor) - 1e-9 or (hi < lo):
        return False
    zz = np.linspace(lo, hi, max(2, int((hi - lo) / 0.05) + 1))
    d = np.hypot(np.interp(zz, za, xa) - np.interp(zz, zb, xb), np.interp(zz, za, ya) - np.interp(zz, zb, yb))
    lim = max(0.6 * max(float(np.median(a["r"])), float(np.median(b["r"]))), 0.05)
    return bool(np.median(d) < lim)


def detectar_rizoforos(xyz_n, stems, p, seed=0, existentes=(), info=None):
    """Detector proprio de rizoforos em arco (nao altera os fustes). Devolve cadeias (formato de build_chains)
    sem duplicatas entre si nem contra `existentes`. Exploratorio."""
    if not stems:
        return []
    rng = np.random.default_rng(seed + 7919)
    dono, idx = _regioes(xyz_n, stems, p)
    if len(idx) == 0:
        return []
    novas = []
    for k, s in enumerate(stems):
        sel = idx[dono == k]
        if len(sel) < p.min_inliers:
            continue
        novas += _cadeias_do_fuste(xyz_n[sel], s, p, rng)
    novas.sort(key=lambda c: -len(c["z"]))
    final = []
    n_dup = 0
    for c in novas:
        if any(_mesma_raiz(c, f, p) for f in final):
            continue
        if any(_mesma_raiz(c, e, p) for e in existentes):
            n_dup += 1
            continue
        final.append(c)
    if info is not None:
        info["duplicadas_com_existentes"] = n_dup
    return final
