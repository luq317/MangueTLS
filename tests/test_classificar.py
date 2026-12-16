import time
import numpy as np
import pandas as pd
import pytest
from tls_mangue.config import Params
from tls_mangue.classificar import (classificar_pontos, CLASSE_OUTRO, CLASSE_SOLO,
                                    CLASSE_TRONCO, CLASSE_RAIZ)
from tls_mangue.raizes import tabela_raizes


def _fuste(x, y, r=0.1, h=5.0, rizoforos=()):
    return {"x": x, "y": y, "_bx": np.array([0.0, x]), "_by": np.array([0.0, y]), "_r": r,
            "height_m": h, "z_max": h, "_rizoforos": list(rizoforos)}


def _raiz():  # inclinada: sobe de (0.5,0) a z=0.2 ate (0.2,0) a z=1.0
    z = [0.2, 0.6, 1.0]
    return {"geom": {"z": z, "x": [0.5, 0.35, 0.2], "y": [0.0] * 3, "r": [0.03] * 3}}


def test_constantes():
    assert (CLASSE_OUTRO, CLASSE_SOLO, CLASSE_TRONCO, CLASSE_RAIZ) == (1, 2, 3, 4)


def test_cilindro_com_raiz():
    p = Params()
    s = [_fuste(0, 0, rizoforos=[_raiz()])]
    ang = np.linspace(0, 2 * np.pi, 8, endpoint=False)
    tronco = np.column_stack([0.1 * np.cos(ang), 0.1 * np.sin(ang), np.full(8, 2.0)])
    raiz = np.array([[0.35, 0.03, 0.6], [0.35, -0.03, 0.6]])
    solo = np.array([[2.0, 2.0, 0.05]])
    copa = np.array([[1.0, 1.0, 3.0], [0.0, 0.0, 6.0]])
    xyz = np.vstack([tronco, raiz, solo, copa])
    c = classificar_pontos(xyz, s, p)
    assert c.dtype == np.uint8
    assert (c[:8] == CLASSE_TRONCO).all()
    assert (c[8:10] == CLASSE_RAIZ).all()
    assert c[10] == CLASSE_SOLO
    assert (c[11:] == CLASSE_OUTRO).all()


def test_sem_fustes():
    xyz = np.array([[0, 0, 0.05], [0, 0, 3.0]])
    c = classificar_pontos(xyz, [], Params())
    assert list(c) == [CLASSE_SOLO, CLASSE_OUTRO]
    assert len(classificar_pontos(np.zeros((0, 3)), [], Params())) == 0


def test_altura_nan_usa_zmax():
    s = _fuste(0, 0, h=float("nan")); s["z_max"] = 3.0
    xyz = np.array([[0.1, 0, 2.0], [0.1, 0, 4.0]])
    c = classificar_pontos(xyz, [s], Params())
    assert list(c) == [CLASSE_TRONCO, CLASSE_OUTRO]


def test_desempenho_2M():
    rng = np.random.default_rng(0)
    n = 2_000_000
    xyz = np.column_stack([rng.uniform(0, 100, n), rng.uniform(0, 100, n), rng.uniform(0, 8, n)])
    stems = [_fuste(rng.uniform(0, 100), rng.uniform(0, 100), rizoforos=[_raiz()]) for _ in range(200)]
    for s in stems:  # raiz relativa ao fuste
        g = s["_rizoforos"][0]["geom"]; g["x"] = [s["x"] + v for v in g["x"]]; g["y"] = [s["y"]] * 3
    t = time.time()
    c = classificar_pontos(xyz, stems, Params())
    assert time.time() - t < 30
    assert (c == CLASSE_TRONCO).sum() > 0 and (c == CLASSE_SOLO).sum() > 0


def _df(linhas):
    cols = ["arvore_id", "x", "y", "n_rizoforos", "n_rizoforos_05m", "rizoforo_diam_med_cm",
            "rizoforo_diam_max_cm", "rizoforo_alt_max_m", "rizoforo_vol_m3"]
    return pd.DataFrame(linhas, columns=cols)


def test_sugestao_desligada_com_limiar_zero():
    from tls_mangue.config import Params
    d = _df([[1, 0, 0, 5, 1, 4.0, 6.0, 1.0, 0.01]])
    t = tabela_raizes(d, Params(root_suggest_min=0))
    assert (t["sugestao_especie"] == "").all()
    assert (tabela_raizes(d, Params(root_suggest_min=3))["sugestao_especie"] == "Rh?").all()


def test_tabela_raizes_soma_e_sugestao():
    d = _df([[1, 0, 0, 2, 1, 4.0, 6.0, 1.0, 0.01],
             [1, 0.2, 0, 1, 1, 10.0, 10.0, 1.5, 0.02],
             [2, 5, 5, 2, 0, 3.0, 3.0, 0.8, 0.005],
             [3, 9, 9, 0, 0, 0.0, 0.0, 0.0, 0.0]])
    t = tabela_raizes(d).set_index("arvore_id")
    assert t.loc[1, "n_rizoforos"] == 3 and t.loc[1, "n_fustes"] == 2
    assert t.loc[1, "n_rizoforos_05m"] == 2
    assert t.loc[1, "diam_med_cm"] == pytest.approx((2 * 4 + 10) / 3)
    assert t.loc[1, "diam_max_cm"] == 10.0 and t.loc[1, "alt_max_m"] == 1.5
    assert t.loc[1, "vol_0a4m_m3"] == pytest.approx(0.03)
    assert t.loc[1, "sugestao_especie"] == "Rh?"
    assert t.loc[2, "sugestao_especie"] == ""
    assert t.loc[3, "sugestao_especie"] == "" and t.loc[3, "diam_med_cm"] == 0.0
    assert (t["exploratorio"] == "sim").all()


def test_tabela_raizes_sem_arvore_id_e_vazia():
    d = _df([[1, 0, 0, 1, 1, 4.0, 4.0, 1.0, 0.01]]).drop(columns="arvore_id")
    assert len(tabela_raizes(d)) == 1
    assert len(tabela_raizes(_df([]))) == 0


def test_tabela_raizes_so_sugere_onde_especie_e_interrogacao():
    d = _df([[1, 0, 0, 5, 1, 4.0, 6.0, 1.0, 0.01], [2, 5, 5, 5, 1, 4.0, 6.0, 1.0, 0.01]])
    d["sp"] = ["Av", "?"]
    t = tabela_raizes(d).set_index("arvore_id")
    assert t.loc[1, "sugestao_especie"] == "" and t.loc[2, "sugestao_especie"] == "Rh?"
