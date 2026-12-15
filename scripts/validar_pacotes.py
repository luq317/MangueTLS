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

import pandas as pd

PARCELAS = ["H2", "I2", "F3", "F2_2023", "F2_2024"]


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
        res["n_tilt"] = int(flags.str.contains("TILT_CORRECTED").sum())
        arv = tmp / "arvores.csv"
        res["n_multi"] = int(pd.read_csv(arv)["dbhs_cm"].astype(str).str.contains(";").sum()) \
            if arv.exists() and "dbhs_cm" in pd.read_csv(arv, nrows=0).columns else 0
        return res
    finally:
        sys.path.remove(str(bancada / "scripts" / "etapa2"))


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
    print("parcela  vivas pareadas recall  fustes  FP precisao  n_dap  rmse   vies  tilt multi")
    tot = dict(v=0, p=0, f=0, par=0, n=0, ss=0.0, sv=0.0, t=0, m=0, fu=0)
    for p in PARCELAS:
        with tempfile.TemporaryDirectory() as t:
            r = rodar(p, bancada, sobre, Path(t))
        d = r["dap"]
        print(f"{p:8s} {r['n_anot_vivas_poligono']:5d} {r['n_vivas_pareadas']:8d} {r['recall_vivas']:.4f} {r['n_fustes']:6d} "
              f"{r['fp']:3d} {r['precisao']:.4f} {d['n']:6d} {d['rmse']:.3f} {d['vies']:+.3f} {r['n_tilt']:4d} {r['n_multi']:5d}")
        tot["v"] += r["n_anot_vivas_poligono"]; tot["p"] += r["n_vivas_pareadas"]; tot["fu"] += r["n_fustes"]
        tot["f"] += r["fp"]; tot["par"] += r["n_pareados_total"]; tot["n"] += d["n"]
        tot["ss"] += d["rmse"] ** 2 * d["n"]; tot["sv"] += d["vies"] * d["n"]; tot["t"] += r["n_tilt"]; tot["m"] += r["n_multi"]
    print(f"{'TOTAL':8s} {tot['v']:5d} {tot['p']:8d} {tot['p']/tot['v']:.4f} {tot['fu']:6d} {tot['f']:3d} "
          f"{tot['par']/tot['fu']:.4f} {tot['n']:6d} {(tot['ss']/tot['n'])**0.5:.3f} {tot['sv']/tot['n']:+.3f} {tot['t']:4d} {tot['m']:5d}")


if __name__ == "__main__":
    main()
