"""Gera tests/data/dbscan_ref.json com rotulos do sklearn DBSCAN (rodar num venv TEMPORARIO com scikit-learn;
o venv do app nao tem sklearn). Uso: python tests/data/gerar_dbscan_ref.py"""
import json
from pathlib import Path
import numpy as np
from sklearn.cluster import DBSCAN
import sklearn

rng = np.random.default_rng(12345)
casos = []
def add(nome, xy, eps, ms):
    xy = np.round(np.asarray(xy, float), 6)
    lab = DBSCAN(eps=eps, min_samples=ms).fit_predict(xy)
    casos.append(dict(nome=nome, eps=eps, min_samples=ms, xy=xy.tolist(), labels=lab.tolist()))

# nuvens uniformes de varias densidades e parametros
for i, (n, side, eps, ms) in enumerate([(200, 1.0, .08, 4), (400, 1.0, .05, 8), (600, 2.0, .10, 5), (300, 0.5, .03, 3),
                                        (500, 3.0, .05, 8), (150, 1.0, .12, 2), (800, 1.5, .04, 10), (50, 1.0, .2, 8)]):
    add(f"uniforme_{i}", rng.uniform(0, side, (n, 2)), eps, ms)
# fatias de fuste: aneis ruidosos + ruido (o uso real)
for i in range(6):
    pts = []
    for _ in range(rng.integers(2, 5)):
        c = rng.uniform(0, 3, 2); r = rng.uniform(.03, .25); k = int(rng.integers(30, 120))
        a = rng.uniform(0, 2 * np.pi, k) if i % 2 else np.linspace(0, 2 * np.pi * rng.uniform(.4, 1), k)
        pts.append(c + np.c_[r * np.cos(a), r * np.sin(a)] + rng.normal(0, .004, (k, 2)))
    pts.append(rng.uniform(0, 3, (60, 2)))
    add(f"aneis_{i}", np.vstack(pts), .05, 8)
# casos degenerados
add("pontos_repetidos", np.repeat(rng.uniform(0, 1, (20, 2)), 3, axis=0), .05, 3)
add("so_ruido", rng.uniform(0, 100, (40, 2)), .05, 8)
add("grade_exata", np.array([[i * .05, j * .05] for i in range(12) for j in range(12)]), .05, 4)  # distancias exatamente iguais a eps
Path(__file__).with_name("dbscan_ref.json").write_text(json.dumps(dict(sklearn=sklearn.__version__, casos=casos)))
print("ok", len(casos), "casos; sklearn", sklearn.__version__)
