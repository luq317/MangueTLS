import math
import numpy as np
import pytest
from tls_mangue import stems as st
from tls_mangue.config import Params
from tls_mangue.raizes import medidas_rizoforo, atribuir
from tls_mangue.synthetic import make_plot


def _cadeia(x, y, zs, r):
    return {"z": list(zs), "x": [x] * len(zs), "y": [y] * len(zs), "r": [r] * len(zs),
            "rmse": [0.0] * len(zs), "arc": [3.0] * len(zs), "sparse": [False] * len(zs), "miss": 0}


def _fuste(x, y):
    return {"x": x, "y": y, "_bx": np.array([0.0, x]), "_by": np.array([0.0, y]), "_r": 0.1}


def test_volume_cilindros_a_mao():
    p = Params()
    m = medidas_rizoforo(_cadeia(0, 0, [0.5, 0.75, 1.0], 0.03), p)
    assert m["vol_m3"] == pytest.approx(2 * math.pi * 0.03 ** 2 * 0.25, abs=1e-9)
    assert m["compr_m"] == pytest.approx(0.5)
    assert m["diam_cm"] == pytest.approx(6.0)
    assert m["alt_max_m"] == 1.0 and m["no_nivel_05"] is True
    assert set(m["geom"]) == {"z", "x", "y", "r"}


def test_sem_raizes_colunas_zero():
    s = [_fuste(0, 0)]
    assert atribuir([], s, Params()) == 0
    assert s[0]["_rizoforos"] == [] and s[0]["n_rizoforos"] == 0
    assert s[0]["rizoforo_diam_max_cm"] == 0.0 and s[0]["rizoforo_vol_m3"] == 0.0


def test_raiz_longe_nao_atribuida():
    p = Params(); s = [_fuste(0, 0)]
    n = atribuir([_cadeia(3.0, 0, [0.5, 0.75, 1.0], 0.03), _cadeia(0.4, 0, [0.5, 0.75, 1.0], 0.04)], s, p)
    assert n == 1 and s[0]["n_rizoforos"] == 1 and s[0]["rizoforo_diam_max_cm"] == pytest.approx(8.0)


@pytest.fixture(scope="module")
def sint():
    cloud, truth, area = make_plot(seed=1)
    return cloud


def _xyz(c):
    return np.asarray(getattr(c, "xyz", c))[:, :3] if not isinstance(c, tuple) else c[0]


def test_deteccao_identica_com_e_sem_captura(sint, monkeypatch):
    p = Params(); xyz = _xyz(sint)
    com, info = st.detect_stems(xyz, p)
    orig = st.filter_chains
    monkeypatch.setattr(st, "filter_chains", lambda ch, pp, roots_out=None: orig(ch, pp))
    sem, _ = st.detect_stems(xyz, p)
    novas = {"_rizoforos", "n_rizoforos", "n_rizoforos_05m", "rizoforo_diam_med_cm", "rizoforo_diam_max_cm",
             "rizoforo_alt_max_m", "rizoforo_vol_m3"}
    assert len(com) == len(sem)
    for a, b in zip(com, sem):
        for k, v in b.items():
            if k in novas:
                continue
            if isinstance(v, np.ndarray):
                assert np.array_equal(a[k], v), k
            else:
                assert a[k] == v or (v != v and a[k] != a[k]), k
    assert info["rizoforos"] >= 1
    assert any(s["n_rizoforos"] > 0 for s in com)
    mx = max(s["rizoforo_diam_max_cm"] for s in com)
    assert 6.0 - 1.0 <= mx <= 12.0 + 1.0  # gerador: raio 0,03-0,06 m
