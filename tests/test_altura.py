"""Altura a partir do chao sob a arvore, rastreio com vao de 1,5 m, copa estimada e chao nao medido."""
import pathlib
import numpy as np

from tls_mangue.config import Params
from tls_mangue.ground import build_dtm, normalize_height, chao_medido
from tls_mangue.stems import detect_stems
from tls_mangue.synthetic import _cyl


def _solo(slope=0.0, x_max=9.0, rng=None):
    g = np.arange(0.0, x_max, 0.1)
    gx, gy = np.meshgrid(g, np.arange(0.0, 9.0, 0.1), indexing="ij")
    gx, gy = gx.ravel(), gy.ravel()
    return np.column_stack([gx, gy, 5.0 + slope * gx])


def _tronco(rng, x, y, z0, z1, r=0.12, slope=0.0, dens=2500):
    gz = lambda xx: 5.0 + slope * xx
    pts, nrm = _cyl(rng, [x, y, z0 + gz(x)], [x, y, z1 + gz(x)], r, dens)
    return pts + nrm * rng.normal(0, 0.003, len(pts))[:, None]


def _mede(solo, tronco, p=None, com_chao=True):
    """O MDT sai so do solo (um tronco sintetico em coluna unica distorceria o percentil da celula)."""
    p = p or Params()
    nuvem = np.vstack([solo, tronco])
    dtm, rep, grade = build_dtm(solo, p)
    zn, keep = normalize_height(nuvem, dtm, p)
    xyz_n = np.column_stack([nuvem[keep][:, :2], zn[keep]])
    chao = (lambda x, y: chao_medido(rep, grade, x, y, p.ground_base_radius)) if com_chao else None
    stems, _ = detect_stems(xyz_n, p, dtm=dtm, chao=chao)
    return stems


def test_altura_com_solo_inclinado():
    rng = np.random.default_rng(1)
    st = _mede(_solo(0.10), _tronco(rng, 4.0, 4.0, 0.0, 12.0, slope=0.10))
    assert len(st) == 1
    assert abs(st[0]["height_m"] - 12.0) < 0.3
    assert "GROUND_UNMEASURED" not in st[0]["flags"].split(";")


def test_vao_de_1_2_m_no_tronco():
    rng = np.random.default_rng(2)
    st = _mede(_solo(), np.vstack([_tronco(rng, 4.0, 4.0, 0.0, 6.0), _tronco(rng, 4.0, 4.0, 7.2, 12.0)]))
    assert len(st) == 1
    assert abs(st[0]["height_m"] - 12.0) < 0.3
    assert "HEIGHT_ESTIMATED" not in st[0]["flags"].split(";")


def test_copa_estimada():
    rng = np.random.default_rng(3)
    n = 80
    copa = np.column_stack([4.0 + rng.uniform(-0.4, 0.4, n), 4.0 + rng.uniform(-0.4, 0.4, n), 5.0 + rng.uniform(5.5, 11.0, n)])
    copa[0, 2] = 5.0 + 11.0
    st = _mede(_solo(), np.vstack([_tronco(rng, 4.0, 4.0, 0.0, 5.0), copa]))
    assert len(st) == 1
    assert abs(st[0]["height_m"] - 11.0) < 0.5
    assert "HEIGHT_ESTIMATED" in st[0]["flags"].split(";")


def test_chao_nao_medido():
    rng = np.random.default_rng(4)
    st = _mede(_solo(x_max=5.0), _tronco(rng, 7.0, 4.0, 1.0, 8.0))
    assert len(st) == 1
    fl = st[0]["flags"].split(";")
    assert "GROUND_UNMEASURED" in fl and "REVIEW" in fl


def test_defaults_e_app_nao_sobrescreve():
    assert Params().ground_regional_tol == 0.6
    assert Params().height_gap == 1.5 and Params().ground_base_radius == 0.5
    src = (pathlib.Path(__file__).parent.parent / "mangue_app" / "sessao.py").read_text(encoding="utf-8")
    assert "ground_regional_tol" not in src
