"""Deteccao na borda do recorte e filtros proporcionais a densidade."""
import math
import numpy as np
import pytest

from mangue_app.sessao import Sessao, ErroSessao
from tls_mangue.config import Params
from tls_mangue.stems import detect_stems


def _tronco_arco(arco_deg, por_fatia, r=0.10, cx=0.0, cy=0.0, seed=1):
    """Tronco vertical visto so de um lado: `por_fatia` pontos por fatia de 0,12 m, num arco de `arco_deg`."""
    rng = np.random.default_rng(seed)
    p = Params()
    pts = []
    for h in np.arange(p.slice_min, p.slice_max + 1e-9, p.slice_step):
        z = h + rng.uniform(-0.05, 0.05, por_fatia)
        a = np.radians(np.linspace(0, arco_deg, por_fatia))
        rr = r + rng.normal(0, 0.002, por_fatia)
        pts.append(np.c_[cx + rr * np.cos(a), cy + rr * np.sin(a), z])
    return np.vstack(pts)


def test_arco_80_esparso_detectado_com_low_density():
    st, _ = detect_stems(_tronco_arco(80, 25), Params())
    assert len(st) == 1
    fl = st[0]["flags"].split(";")
    assert "LOW_DENSITY" in fl and "REVIEW" in fl


def test_arco_80_denso_exige_min_arc():
    st, _ = detect_stems(_tronco_arco(80, 200), Params())
    assert st == []


def test_params_novos():
    p = Params()
    assert (p.edge_buffer, p.sparse_min_points, p.min_arc_sparse_deg, p.min_chain_slices_sparse) == (2.0, 40, 60.0, 4)


def _sessao_com_tronco(cx, cy):
    rng = np.random.default_rng(5)
    s = Sessao()
    s.p = Params()
    s.crop = dict(cx=0.0, cy=0.0, w=10.0, h=10.0, ang=0.0)
    pts = []
    for h in np.arange(0.5, 4.01, 0.25):
        a = rng.uniform(0, 2 * math.pi, 150)
        z = h + rng.uniform(-0.05, 0.05, 150)
        pts.append(np.c_[cx + 0.1 * np.cos(a), cy + 0.1 * np.sin(a), z])
    s.xyz_n = np.vstack(pts)
    return s


def test_borda_centro_dentro_entra():
    s = _sessao_com_tronco(4.8, 0.0)  # recorte vai ate 5,0; o tronco cruza a borda
    s.detectar()
    assert len(s.stems) == 1


def test_borda_centro_fora_nao_entra():
    s = _sessao_com_tronco(5.2, 0.0)
    s.detectar()
    assert len(s.stems) == 0


def test_solo_usa_margem_edge_buffer_mais_1():
    s = Sessao()
    s.p = Params()
    s.raw = np.zeros((10, 3))
    s.origin = np.zeros(3)
    margens = []
    orig = s.mask
    s.mask = lambda xyz, margin=0.0: margens.append(margin) or orig(xyz, margin)
    with pytest.raises(ErroSessao):
        s.solo()
    assert margens[0] == pytest.approx(s.p.edge_buffer + 1.0)
