"""PNG de uma arvore e seus rizoforos (conferencia visual): vista lateral (x-z) e de cima (x-y).
Pontos cinza = vizinhanca (2,5 m) da arvore; azul = eixo e circulos do tronco; marrom = rizoforos (linha central e tubo).
A saida DEVE ficar fora do repositorio (os dados do NEMA nao entram nele).

Uso: MANGUE_BANCADA=~/MangueTLS_bancada python scripts/ver_raizes.py --parcela I2 --saida /caminho/fora/do/repo/I2.png
     MANGUE_BANCADA=... python scripts/ver_raizes.py --nuvem sco/SCO1 --saida .../SCO1.png   (recorte 15x15 m central, via Sessao do app)
"""
import argparse
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def _escolhe(stems, p, xyz_n):
    from tls_mangue.arvores import agrupar_fustes
    df = pd.DataFrame([{k: v for k, v in s.items() if not k.startswith("_")} for s in stems])
    ids = agrupar_fustes(df, p.multi_stem_dist, p.slice_min).to_numpy()
    tot = {}
    for s, a in zip(stems, ids):
        tot.setdefault(int(a), []).append(s)
    lo, hi = xyz_n[:, :2].min(0), xyz_n[:, :2].max(0)

    def chave(a):  # mais rizoforos; empate: a arvore mais longe da borda da nuvem (vizinhanca completa)
        n = sum(len(s.get("_rizoforos") or []) for s in tot[a])
        c = np.array([np.mean([s["x"] for s in tot[a]]), np.mean([s["y"] for s in tot[a]])])
        return n, float(min((c - lo).min(), (hi - c).min()))
    aid = max(tot, key=chave)
    return aid, tot[aid]


def desenha(stems, xyz_n, p, saida, titulo, raio=2.5):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    aid, fustes = _escolhe(stems, p, xyz_n)
    cx = float(np.mean([np.polyval(s["_bx"], p.dbh_height) for s in fustes]))
    cy = float(np.mean([np.polyval(s["_by"], p.dbh_height) for s in fustes]))
    rizs = [r for s in fustes for r in (s.get("_rizoforos") or [])]
    zmax = 4.5
    m = (np.hypot(xyz_n[:, 0] - cx, xyz_n[:, 1] - cy) <= raio) & (xyz_n[:, 2] <= zmax) & (xyz_n[:, 2] >= -0.2)
    P = xyz_n[m]
    if len(P) > 150000:
        P = P[np.random.default_rng(0).choice(len(P), 150000, replace=False)]
    fig, ax = plt.subplots(1, 2, figsize=(14, 7.5), gridspec_kw={"width_ratios": [1, 1]})
    th = np.linspace(0, 2 * np.pi, 60)
    for k, (ia, ib, la, lb) in enumerate([(0, 2, "x (m)", "z (m)"), (0, 1, "x (m)", "y (m)")]):
        a = ax[k]
        if k == 0:  # lateral: so uma fatia estreita em y para nao empilhar
            sel = np.abs(P[:, 1] - cy) <= 1.0
            a.scatter(P[sel, 0], P[sel, 2], s=0.4, c="0.6", alpha=0.5, linewidths=0, rasterized=True)
        else:
            sel = (P[:, 2] >= 0.0) & (P[:, 2] <= 2.0)
            a.scatter(P[sel, 0], P[sel, 1], s=0.4, c="0.6", alpha=0.5, linewidths=0, rasterized=True)
        for s in fustes:
            h = min(float(s.get("height_m") or zmax), zmax)
            zs = np.linspace(0, h, 40)
            ex, ey = np.polyval(s["_bx"], zs), np.polyval(s["_by"], zs)
            if k == 0:
                a.plot(ex, zs, color="tab:blue", lw=1.5)
                for z in np.arange(0.5, h, 0.5):
                    xe, r = np.polyval(s["_bx"], z), float(s["_r"])
                    a.plot([xe - r, xe + r], [z, z], color="tab:blue", lw=1)
            else:
                a.plot(ex, ey, color="tab:blue", lw=1.5)
                for z in (0.5, 1.3, 2.5):
                    if z <= h:
                        a.plot(np.polyval(s["_bx"], z) + s["_r"] * np.cos(th), np.polyval(s["_by"], z) + s["_r"] * np.sin(th),
                               color="tab:blue", lw=1)
        for rz in rizs:
            g = rz["geom"]
            gx, gy, gz, gr = (np.asarray(g[c], float) for c in ("x", "y", "z", "r"))
            v = gz if k == 0 else gy
            a.plot(gx, v, color="saddlebrown", lw=1.2, marker="o", ms=2.5)
            for i in range(len(gx)):  # tubo: segmento largo proporcional ao diametro
                if k == 0:
                    a.plot([gx[i] - gr[i], gx[i] + gr[i]], [gz[i], gz[i]], color="saddlebrown", lw=1.2, alpha=0.7)
                else:
                    a.plot(gx[i] + gr[i] * np.cos(th), gy[i] + gr[i] * np.sin(th), color="saddlebrown", lw=0.8, alpha=0.7)
        a.set_xlabel(la); a.set_ylabel(lb); a.set_aspect("equal")
        a.set_xlim(cx - raio, cx + raio)
        a.set_ylim((-0.2, zmax) if k == 0 else (cy - raio, cy + raio))
        a.set_title("Vista lateral (faixa de 2 m em y)" if k == 0 else "Vista de cima (z de 0 a 2 m)")
    fig.suptitle(f"{titulo} - arvore com mais rizoforos: {len(rizs)} rizoforo(s), {len(fustes)} fuste(s). "
                 f"Cinza = nuvem, azul = tronco, marrom = rizoforos. EXPLORATORIO", fontsize=10)
    fig.tight_layout()
    fig.savefig(saida, dpi=130)
    plt.close(fig)
    return len(rizs), len(fustes)


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--parcela")
    g.add_argument("--nuvem", help="caminho relativo a $MANGUE_BANCADA/dados sem .e57, ex.: sco/SCO1")
    ap.add_argument("--saida", required=True, help="PNG de saida, fora do repositorio")
    a = ap.parse_args()
    saida = Path(a.saida).expanduser().resolve()
    if RAIZ_REPO in saida.parents:
        sys.exit("A saida tem de ficar fora do repositorio.")
    bancada = Path(os.environ["MANGUE_BANCADA"]).expanduser()
    if a.parcela:
        from validar_raizes import detectar_parcela
        d = detectar_parcela(a.parcela, bancada, dict(root_margin=0.30, max_lean_deg=40, tilt_min_deg=10), poligono=False)
        n = desenha(d["stems"], d["xyz_n"], d["params"], saida, a.parcela)
    else:
        from mangue_app.sessao import Sessao
        s = Sessao()
        s.carregar(str(bancada / "dados" / f"{a.nuvem}.e57"))
        s.solo(); s.detectar()
        n = desenha(s.stems, s.xyz_n, s.p, saida, Path(a.nuvem).name + " (recorte 15x15 m)")
    print(f"{saida}: {n[0]} rizoforos, {n[1]} fustes")


if __name__ == "__main__":
    main()
