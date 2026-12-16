"""Agrupamento de fustes em arvores (varios fustes por arvore)."""
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from .config import Params


def _bases(d, z_base):
    n = len(d)
    bx = d["x"].to_numpy(float).copy()
    by = d["y"].to_numpy(float).copy()
    if "_bx" in d.columns and "_by" in d.columns:
        for i, (cx, cy) in enumerate(zip(d["_bx"], d["_by"])):
            if cx is None or cy is None or np.ndim(cx) == 0 or np.ndim(cy) == 0:
                continue
            bx[i] = np.polyval(cx, z_base)
            by[i] = np.polyval(cy, z_base)
    return np.column_stack([bx, by])


def agrupar_fustes(stems_df, dist=0.5, z_base=None):
    """Id de arvore (int, a partir de 1) por fuste. Fustes cujas bases (eixo avaliado em
    slice_min) distam menos que `dist` formam uma arvore (ligacao simples). Se a tabela ja
    tem `arvore_id` (corrigida pelo usuario), ele e respeitado."""
    d = stems_df
    if "arvore_id" in d.columns:
        a = pd.to_numeric(d["arvore_id"], errors="coerce")
        falta = a.isna().to_numpy()
        if falta.any():  # fuste sem id (adicionado ou restaurado): id novo, max+1 para cada
            ini = int(a.max()) if (~falta).any() else 0
            a = a.copy()
            a[falta] = np.arange(ini + 1, ini + 1 + int(falta.sum()))
        return a.astype(int).rename("arvore_id")
    n = len(d)
    if n == 0:
        return pd.Series([], dtype=int, name="arvore_id", index=d.index)
    if z_base is None:
        z_base = Params().slice_min
    b = _bases(d, z_base)
    pares = cKDTree(b).query_pairs(dist, output_type="ndarray")
    if len(pares):
        g = csr_matrix((np.ones(len(pares)), (pares[:, 0], pares[:, 1])), shape=(n, n))
    else:
        g = csr_matrix((n, n))
    _, lab = connected_components(g, directed=False)
    xy = d[["x", "y"]].to_numpy(float)
    cent = [(xy[lab == k, 0].mean(), xy[lab == k, 1].mean()) for k in range(lab.max() + 1)]
    ordem = sorted(range(len(cent)), key=lambda k: cent[k])
    novo = {k: i + 1 for i, k in enumerate(ordem)}
    return pd.Series([novo[k] for k in lab], index=d.index, name="arvore_id", dtype=int)


def tabela_arvores(stems_df, dist=0.5):
    """Uma linha por arvore: x,y medios, DAPs dos fustes, DAP equivalente, area basal somada,
    altura maxima e uniao das marcas."""
    cols = ["arvore_id", "x", "y", "n_fustes", "dbhs_cm", "dbh_eq_cm",
            "basal_area_m2", "height_m", "flags"]
    d = stems_df
    utm = "x_utm" in d.columns and "y_utm" in d.columns
    if utm:  # coordenadas UTM do fuste: a arvore leva a media delas, como x e y
        cols = cols[:3] + ["x_utm", "y_utm"] + cols[3:]
    if len(d) == 0:
        return pd.DataFrame(columns=cols)
    ids = agrupar_fustes(d, dist)
    linhas = []
    for aid, g in d.groupby(ids.to_numpy(), sort=True):
        flags = list(dict.fromkeys(f for s in g["flags"].fillna("").astype(str) for f in s.split(";") if f))
        linhas.append({
            "arvore_id": int(aid), "x": float(g["x"].mean()), "y": float(g["y"].mean()),
            **({"x_utm": float(g["x_utm"].mean()), "y_utm": float(g["y_utm"].mean())} if utm else {}),
            "n_fustes": int(len(g)),
            "dbhs_cm": ";".join(f"{v:.1f}" for v in g["dbh_cm"]),
            "dbh_eq_cm": float(np.sqrt((g["dbh_cm"] ** 2).sum())),
            "basal_area_m2": float(g["basal_area_m2"].sum()),
            "height_m": float(g["height_m"].max()),
            "flags": ";".join(flags),
        })
    return pd.DataFrame(linhas, columns=cols)
