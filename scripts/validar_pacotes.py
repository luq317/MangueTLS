"""Validacao com dados reais (bancada): roda as 5 parcelas com params_v3.json + sobrescritas e imprime
recall, precisao, RMSE e vies do DAP por parcela e no total. Os dados do NEMA nao entram no repositorio.

Uso: MANGUE_BANCADA=~/MangueTLS_bancada python scripts/validar_pacotes.py [--set campo=valor ...] [--rotulo txt]
Ex.:  --set root_margin=0.30 --set max_lean_deg=60 --set tilt_min_deg=10
Campos inexistentes no Params (p.ex. tilt_min_deg em `main`) nao devem ser passados.
Reusa o carregamento/avaliacao de tests/test_regressao_dados_reais.py (avalia_unico da Etapa 2, semente 0).
"""
import argparse
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

# F3 fora desde 18/12/2026: tem copias fantasma a ~20 cm (erro de registro). Para incluir de novo, acrescente "F3" a esta lista.
PARCELAS = ["H2", "I2", "F2_2023", "F2_2024"]


def rodar(parcela, bancada, sobrescritas, tmp):
    sys.path.insert(0, str(bancada / "scripts" / "etapa2"))
    try:
        import avalia_unico
        from referencias import carrega_referencia
        from tls_mangue import pipeline
        from tls_mangue.config import Params
        params = Params.from_json(bancada / "scripts" / "etapa2" / "config" / "params_v3.json")
        if sobrescritas:
            params = replace(params, **sobrescritas)
        pipeline.run(bancada / "dados" / parcela / f"{parcela}.e57", tmp, plot_id=parcela,
                     polygon=bancada / "referencias" / parcela / "poligono.csv", params=params, seed=0,
                     write_cloud=False, verbose=False, relatorio=False)
        stems = pd.read_csv(tmp / "stems.csv")
        res = avalia_unico.avalia(stems, carrega_referencia(bancada / "referencias" / parcela))
        flags = stems["flags"].fillna("") if "flags" in stems else pd.Series([], dtype=str)
        ref = carrega_referencia(bancada / "referencias" / parcela)
        res.update(_extras(stems, ref, flags))
        res["n_tilt"] = int(flags.str.contains("TILT_CORRECTED").sum())
        arv = tmp / "arvores.csv"
        res["n_multi"] = int(pd.read_csv(arv)["dbhs_cm"].astype(str).str.contains(";").sum()) \
            if arv.exists() and "dbhs_cm" in pd.read_csv(arv, nrows=0).columns else 0
        return res
    finally:
        sys.path.remove(str(bancada / "scripts" / "etapa2"))


def _extras(stems, ref, flags, borda=2.0, tol=0.4):
    """Arvores perto da borda do poligono (centro a < borda m), quantas pareiam com o campo, e fracoes de marcas."""
    from matplotlib.path import Path as MPath
    from scipy.optimize import linear_sum_assignment
    poly = np.asarray(ref.poly, float)
    s = stems[MPath(poly).contains_points(stems[["x_utm", "y_utm"]].to_numpy())].reset_index(drop=True)
    fl = s["flags"].fillna("") if "flags" in s else pd.Series([""] * len(s))
    pts = s[["x_utm", "y_utm"]].to_numpy()
    a, b = poly, np.roll(poly, -1, axis=0)
    ab = b - a
    d = np.full(len(pts), np.inf)
    for i in range(len(a)):
        t = np.clip(((pts - a[i]) @ ab[i]) / max(ab[i] @ ab[i], 1e-12), 0, 1)
        d = np.minimum(d, np.hypot(*(pts - (a[i] + t[:, None] * ab[i])).T))
    ann = ref.ann.reset_index(drop=True)
    M = np.hypot(pts[:, 0:1] - ann.x.values[None], pts[:, 1:2] - ann.y.values[None])
    M[M > tol] = 1e6
    r, k = linear_sum_assignment(M)
    par = np.zeros(len(pts), bool)
    par[r[M[r, k] < 1e5]] = True
    borda_m = d < borda
    h = pd.to_numeric(s["height_m"], errors="coerce") if "height_m" in s else pd.Series(np.nan, index=s.index)
    return dict(n_in=len(s), n_borda=int(borda_m.sum()), n_borda_par=int((borda_m & par).sum()),
                n_low=int(fl.str.contains("LOW_DENSITY").sum()), n_hest=int(fl.str.contains("HEIGHT_ESTIMATED").sum()),
                n_gunm=int(fl.str.contains("GROUND_UNMEASURED").sum()), alturas=h.dropna().tolist())


def _val(v):
    try:
        return int(v)
    except ValueError:
        return float(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", action="append", default=[], metavar="campo=valor")
    ap.add_argument("--rotulo", default="")
    a = ap.parse_args()
    bancada = Path(os.environ["MANGUE_BANCADA"]).expanduser()
    sobre = {k: _val(v) for k, v in (s.split("=") for s in a.set)}
    print(f"# {a.rotulo} sobrescritas={sobre}")
    print("parcela  vivas pareadas recall  fustes  FP precisao  n_dap  rmse   vies  tilt multi  borda b_par  low hest gunm  h_n h_rmse h_vies")
    tot = dict(v=0, p=0, f=0, par=0, n=0, ss=0.0, sv=0.0, t=0, m=0, fu=0, nin=0, nb=0, nbp=0, nl=0, nh=0, ng=0, hn=0, hss=0.0, hsv=0.0, al=[])
    for p in PARCELAS:
        with tempfile.TemporaryDirectory() as t:
            r = rodar(p, bancada, sobre, Path(t))
        d = r["dap"]; hh = r.get("altura") or {}
        print(f"{p:8s} {r['n_anot_vivas_poligono']:5d} {r['n_vivas_pareadas']:8d} {r['recall_vivas']:.4f} {r['n_fustes']:6d} "
              f"{r['fp']:3d} {r['precisao']:.4f} {d['n']:6d} {d['rmse']:.3f} {d['vies']:+.3f} {r['n_tilt']:4d} {r['n_multi']:5d}  {r['n_borda']:5d} {r['n_borda_par']:5d}  {r['n_low']:3d} {r['n_hest']:4d} {r['n_gunm']:4d}  "
              f"{hh.get('n', 0):3d} {hh.get('rmse', float('nan')):.3f} {hh.get('vies', float('nan')):+.3f}")
        tot["nin"] += r["n_in"]; tot["nb"] += r["n_borda"]; tot["nbp"] += r["n_borda_par"]; tot["nl"] += r["n_low"]
        tot["nh"] += r["n_hest"]; tot["ng"] += r["n_gunm"]; tot["al"] += r["alturas"]
        if hh.get("n"):
            tot["hn"] += hh["n"]; tot["hss"] += hh["rmse"] ** 2 * hh["n"]; tot["hsv"] += hh["vies"] * hh["n"]
        tot["v"] += r["n_anot_vivas_poligono"]; tot["p"] += r["n_vivas_pareadas"]; tot["fu"] += r["n_fustes"]
        tot["f"] += r["fp"]; tot["par"] += r["n_pareados_total"]; tot["n"] += d["n"]
        tot["ss"] += d["rmse"] ** 2 * d["n"]; tot["sv"] += d["vies"] * d["n"]; tot["t"] += r["n_tilt"]; tot["m"] += r["n_multi"]
    print(f"{'TOTAL':8s} {tot['v']:5d} {tot['p']:8d} {tot['p']/tot['v']:.4f} {tot['fu']:6d} {tot['f']:3d} "
          f"{tot['par']/tot['fu']:.4f} {tot['n']:6d} {(tot['ss']/tot['n'])**0.5:.3f} {tot['sv']/tot['n']:+.3f} {tot['t']:4d} {tot['m']:5d}  {tot['nb']:5d} {tot['nbp']:5d}  {tot['nl']:3d} {tot['nh']:4d} {tot['ng']:4d}  "
          f"{tot['hn']:3d} {(tot['hss']/tot['hn'])**0.5 if tot['hn'] else float('nan'):.3f} {tot['hsv']/tot['hn'] if tot['hn'] else float('nan'):+.3f}")
    n = max(tot["nin"], 1); al = np.array(tot["al"])
    print(f"fracoes sobre {tot['nin']} fustes no poligono: LOW_DENSITY {tot['nl']/n:.3f}  HEIGHT_ESTIMATED {tot['nh']/n:.3f}  "
          f"GROUND_UNMEASURED {tot['ng']/n:.3f}")
    if len(al):
        print(f"alturas (m), n={len(al)}: media {al.mean():.2f} mediana {np.median(al):.2f} p10 {np.percentile(al,10):.2f} p90 {np.percentile(al,90):.2f} max {al.max():.2f}")


if __name__ == "__main__":
    main()
