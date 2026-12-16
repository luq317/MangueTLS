"""Validacao dos rizoforos (pacote 4) com dados reais da bancada: roda as 5 parcelas (mesmos params do
scripts/validar_pacotes.py), conta rizoforos por parcela e confronta a sugestao "Rh?" com a especie da planilha de campo.
Os dados do NEMA nao entram no repositorio: o script imprime so numeros agregados.

Uso: MANGUE_BANCADA=~/MangueTLS_bancada python scripts/validar_raizes.py [--parcelas H2 I2 ...]
Tambem exporta `detectar_parcela`, usada por scripts/ver_raizes.py.
"""
import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validar_pacotes import PARCELAS  # noqa: E402

LIMIARES = (1, 2, 3, 4, 5)
GRUPOS = {"rh": "Rhizophora", "av": "Avicennia", "lg": "Laguncularia"}


def detectar_parcela(parcela, bancada, sobrescritas=None, caminho=None, poligono=True):
    """Roda o motor ate detect_stems (igual ao pipeline.run). Devolve dict com stems (com _rizoforos),
    xyz_n, origin, poligono (UTM), params, rep_s, df (tabela por fuste dentro do poligono, com arvore_id)."""
    sys.path.insert(0, str(bancada / "scripts" / "etapa2"))
    try:
        from tls_mangue.config import Params
        from tls_mangue.ground import build_dtm, chao_medido, normalize_height
        from tls_mangue.io_clouds import read_cloud
        from tls_mangue.arvores import agrupar_fustes
        from tls_mangue.plot_metrics import inside
        from tls_mangue.preprocess import preprocess
        from tls_mangue.stems import detect_stems
        p = Params.from_json(bancada / "scripts" / "etapa2" / "config" / "params_v3.json")
        if sobrescritas:
            p = replace(p, **sobrescritas)
        caminho = caminho or bancada / "dados" / parcela / f"{parcela}.e57"
        xyz_raw = read_cloud(caminho, thin=p.voxel_size)
        origin = xyz_raw.min(axis=0)
        xyz, _ = preprocess(xyz_raw - origin, p)
        dtm, rep_full, grade = build_dtm(xyz, p)
        chao = lambda x, y: chao_medido(rep_full, grade, x, y, p.ground_base_radius)
        zn, keep = normalize_height(xyz, dtm, p)
        xyz, zn = xyz[keep], zn[keep]
        xyz_n = np.column_stack([xyz[:, 0], xyz[:, 1], zn])
        stems, rep_s = detect_stems(xyz_n, p, 0, dtm=dtm, chao=chao)
        df_full = pd.DataFrame(stems)
        df = df_full[[c for c in df_full.columns if not c.startswith("_")]].copy()
        df["arvore_id"] = agrupar_fustes(df_full, p.multi_stem_dist, p.slice_min).to_numpy()
        poly_utm = None
        if poligono:
            poly_utm = pd.read_csv(bancada / "referencias" / parcela / "poligono.csv")[["x", "y"]].to_numpy(float)
            dentro = inside(poly_utm - origin[:2], df["x"], df["y"])
            df = df[dentro].reset_index(drop=True)
        df["x_utm"] = df["x"] + origin[0]
        df["y_utm"] = df["y"] + origin[1]
        return dict(stems=stems, xyz_n=xyz_n, origin=origin, poligono=poly_utm, params=p, rep_s=rep_s, df=df)
    finally:
        sys.path.remove(str(bancada / "scripts" / "etapa2"))


def arvores_pareadas(df, ref, tol=0.4):
    """Por arvore (arvore_id) com algum fuste pareado a uma anotacao de campo: especie e total de rizoforos.
    Pareamento fuste-anotacao igual ao de validar_pacotes._extras (hungaro, tol 0,4 m)."""
    from scipy.optimize import linear_sum_assignment
    ann = ref.ann.reset_index(drop=True)
    pts = df[["x_utm", "y_utm"]].to_numpy()
    M = np.hypot(pts[:, 0:1] - ann.x.values[None], pts[:, 1:2] - ann.y.values[None])
    M[M > tol] = 1e6
    r, k = linear_sum_assignment(M)
    ok = M[r, k] < 1e5
    sp = {}
    for i, j in zip(r[ok], k[ok]):
        sp.setdefault(int(df["arvore_id"].iloc[i]), str(ann["sp"].iloc[j]).strip().lower())
    tot = df.groupby("arvore_id")["n_rizoforos"].sum()
    return pd.DataFrame({"arvore_id": list(sp), "sp": list(sp.values()),
                         "n_riz": [int(tot[a]) for a in sp]})


def _tabela(av, limiar):
    rh = av[av.sp == "rh"]; ou = av[av.sp.isin(["av", "lg"])]
    return (int((rh.n_riz >= limiar).sum()), len(rh), int((ou.n_riz >= limiar).sum()), len(ou))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parcelas", nargs="*", default=PARCELAS)
    a = ap.parse_args()
    bancada = Path(os.environ["MANGUE_BANCADA"]).expanduser()
    sys.path.insert(0, str(bancada / "scripts" / "etapa2"))
    from referencias import carrega_referencia
    sobre = dict(root_margin=0.30, max_lean_deg=40, tilt_min_deg=10)  # os mesmos da regressao do motor
    print("parcela  fustes arvores  rizof_capt  riz_em_arvores_poligono  sem_arvore  arv>=3riz  pareadas  Rh_campo Rh?acerto  AvLg_campo AvLg_Rh?(falso alarme)")
    todas = []; capt = sem = riz_pol = a3 = dup = 0
    for pc in a.parcelas:
        d = detectar_parcela(pc, bancada, sobre)
        ref = carrega_referencia(bancada / "referencias" / pc)
        av = arvores_pareadas(d["df"], ref)
        av["parcela"] = pc
        todas.append(av)
        tot = d["df"].groupby("arvore_id")["n_rizoforos"].sum()
        r, nrh, f, nou = _tabela(av, d["params"].root_suggest_min)
        print(f"{pc:8s} {len(d['df']):5d} {len(tot):6d} {d['rep_s']['rizoforos']:10d} {int(tot.sum()):12d} "
              f"{d['rep_s']['raizes_sem_arvore']:12d} {int((tot >= 3).sum()):9d} {len(av):9d} {nrh:8d} {r:9d} {nou:11d} {f:9d}")
        dup += d["rep_s"].get("rizoforos_duplicados", 0)
        capt += d["rep_s"]["rizoforos"]; sem += d["rep_s"]["raizes_sem_arvore"]
        riz_pol += int(tot.sum()); a3 += int((tot >= 3).sum())
    av = pd.concat(todas, ignore_index=True)
    print(f"TOTAL    rizoforos capturados {capt}, sem arvore {sem}, em arvores do poligono {riz_pol}, arvores com >=3: {a3}, pareadas {len(av)}, duplicadas removidas (novas = ja em roots_out) {dup}")
    print("\nLimiar  Rh_campo  Rh?_acerto (taxa)   AvLg_campo  AvLg_Rh?_falso (taxa)")
    for L in LIMIARES:
        r, nrh, f, nou = _tabela(av, L)
        print(f"{L:5d}  {nrh:8d}  {r:8d} ({r/max(nrh,1):.3f})   {nou:10d}  {f:8d} ({f/max(nou,1):.3f})")
    print("\nn_rizoforos por arvore pareada (mediana, p90, media):")
    for nome, m in (("Rhizophora", av.sp == "rh"), ("Avicennia/Laguncularia", av.sp.isin(["av", "lg"]))):
        v = av.loc[m, "n_riz"].to_numpy()
        if len(v):
            print(f"  {nome:24s} n={len(v):3d} mediana {np.median(v):.1f}  p90 {np.percentile(v, 90):.1f}  media {v.mean():.2f}  max {v.max()}")
    print("\nPor parcela, acerto/falso alarme com limiar 3 acima. Distribuicao por especie por parcela:")
    for pc, g in av.groupby("parcela"):
        print(" ", pc, {k: int(((g.sp == k)).sum()) for k in GRUPOS})


if __name__ == "__main__":
    main()
