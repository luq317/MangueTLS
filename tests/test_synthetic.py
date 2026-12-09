"""Roda o pipeline na nuvem sintetica e compara com a verdade conhecida (semente 1).
Os numeros verificam o CODIGO, nao a ciencia. Valores observados em 2026-12-09 (adaptativo):
completude 1,00; corretude 0,952; vies de DAP +0,02 cm; RMSE 1,17 cm."""
import numpy as np
import pytest
from scipy.optimize import linear_sum_assignment

from tls_mangue.synthetic import make_plot
from tls_mangue.config import Params
from tls_mangue.pipeline import run


def _pareia(df, truth, tol=0.35):
    c = np.hypot(df.x.values[:, None] - truth.x.values[None], df.y.values[:, None] - truth.y.values[None])
    c[c > tol] = 1e6
    r, k = linear_sum_assignment(c)
    ok = c[r, k] < 1e5
    return df.iloc[r[ok]].reset_index(drop=True), truth.iloc[k[ok]].reset_index(drop=True)


@pytest.fixture(scope="module")
def sintetica(tmp_path_factory):
    d = tmp_path_factory.mktemp("sint")
    cloud, truth, area = make_plot(seed=1, out_las=d / "sint.laz")
    return d, truth, area


def _roda(sintetica, adaptive):
    d, truth, area = sintetica
    p = Params()
    p.adaptive_dbh = adaptive
    df, summ = run(d / "sint.laz", d / f"out_{adaptive}", "SINT", plot_area=area, params=p,
                   verbose=False, write_cloud=False, relatorio=False)
    m, t = _pareia(df, truth)
    return df, summ, m, t, truth


def test_sintetica_dap_adaptativo(sintetica):
    df, summ, m, t, truth = _roda(sintetica, True)
    completude = len(m) / len(truth)
    corretude = len(m) / len(df)
    vies = float((m.dbh_cm - t.dbh_cm).mean())
    assert completude >= 0.9, completude          # observado 1,00
    assert corretude >= 0.8, corretude            # observado 0,952
    assert abs(vies) <= 1.0, vies                 # observado +0,02 cm
    assert list(summ["subset"]) == ["all", "quality>=0.5"]
    he = (m.height_m - t.height_m).dropna()
    assert abs(he.mean()) < 0.5                   # observado +0,05 m


def test_sintetica_dap_fixo(sintetica):
    df, summ, m, t, truth = _roda(sintetica, False)
    assert len(m) / len(truth) >= 0.9             # observado 1,00 (vies +0,71 cm: raiz alta infla o DAP fixo)
