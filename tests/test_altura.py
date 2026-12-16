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
    # opcional: height_gap maior que o padrao (0,75) atravessa o vao
    rng = np.random.default_rng(2)
    st = _mede(_solo(), np.vstack([_tronco(rng, 4.0, 4.0, 0.0, 6.0), _tronco(rng, 4.0, 4.0, 7.2, 12.0)]), p=Params(height_gap=1.5))
    assert len(st) == 1
    assert abs(st[0]["height_m"] - 12.0) < 0.3
    assert "HEIGHT_ESTIMATED" not in st[0]["flags"].split(";")


def test_copa_estimada():
    # opcional: height_crown_max > 0 liga a copa (padrao desligado)
    rng = np.random.default_rng(3)
    n = 80
    copa = np.column_stack([4.0 + rng.uniform(-0.4, 0.4, n), 4.0 + rng.uniform(-0.4, 0.4, n), 5.0 + rng.uniform(5.5, 8.5, n)])
    copa[0, 2] = 5.0 + 8.5
    st = _mede(_solo(), np.vstack([_tronco(rng, 4.0, 4.0, 0.0, 5.0), copa]), p=Params(height_gap=1.5, height_crown_max=4.0))
    assert len(st) == 1
    assert abs(st[0]["height_m"] - 8.5) < 0.5
    assert "HEIGHT_ESTIMATED" in st[0]["flags"].split(";")


def test_chao_nao_medido():
    rng = np.random.default_rng(4)
    st = _mede(_solo(x_max=5.0), _tronco(rng, 7.0, 4.0, 1.0, 8.0))
    assert len(st) == 1
    fl = st[0]["flags"].split(";")
    assert "GROUND_UNMEASURED" in fl and "REVIEW" in fl


def test_defaults_e_app_nao_sobrescreve():
    assert Params().ground_regional_tol == 0.6
    assert Params().height_gap == 0.75 and Params().height_crown_max == 0.0 and Params().height_from_base and Params().ground_base_radius == 0.5
    src = (pathlib.Path(__file__).parent.parent / "mangue_app" / "sessao.py").read_text(encoding="utf-8")
    assert "ground_regional_tol" not in src


def _tronco_inclinado(rng, x, y, altura, lean_deg, slope, r=0.12, dens=2500, az=0.0):
    import math
    t = math.radians(lean_deg)
    L = altura / math.cos(t)
    z0 = 5.0 + slope * x
    p1 = [x + L * math.sin(t) * math.cos(az), y + L * math.sin(t) * math.sin(az), z0 + altura]
    pts, nrm = _cyl(rng, [x, y, z0], p1, r, dens)
    return pts + nrm * rng.normal(0, 0.003, len(pts))[:, None]


def _copa(rng, x, y, z0, z1, n=120, raio=0.3):
    return np.column_stack([x + rng.uniform(-raio, raio, n), y + rng.uniform(-raio, raio, n), 5.0 + rng.uniform(z0, z1, n)])


def test_altura_tronco_inclinado_em_solo_inclinado():
    # topo e base em solos diferentes (inclinacao 25 graus, solo 10%): so o desvio do MDT acerta
    rng = np.random.default_rng(5)
    st = _mede(_solo(0.10), _tronco_inclinado(rng, 2.0, 4.0, 10.0, 25.0, 0.10))
    assert len(st) == 1
    assert abs(st[0]["height_m"] - 10.0) < 0.3


def test_stem_height_desvio_do_mdt():
    from tls_mangue.stems import _stem_height
    rng = np.random.default_rng(6)
    z = rng.uniform(0.0, 8.0, 3000)
    pts = np.column_stack([0.05 * rng.normal(size=3000) + 0.3 * z, 0.05 * rng.normal(size=3000), z])
    dtm = lambda x, y: 0.1 * np.asarray(x, float)
    h0, _ = _stem_height(pts, [0.3, 0.0], [0.0, 0.0], 1.3, 8.0, Params())
    h1, _ = _stem_height(pts, [0.3, 0.0], [0.0, 0.0], 1.3, 8.0, Params(), dtm=dtm)
    assert abs((h1 - h0) - 0.1 * 0.3 * 8.0) < 0.1


def test_copa_vizinha_separada_por_vao_nao_conta():
    rng = np.random.default_rng(7)
    vizinha = _copa(rng, 4.0, 4.0, 9.0, 12.0)
    st = _mede(_solo(), np.vstack([_tronco(rng, 4.0, 4.0, 0.0, 6.0), vizinha]))
    assert len(st) == 1
    assert abs(st[0]["height_m"] - 6.0) < 0.5
    assert "HEIGHT_ESTIMATED" not in st[0]["flags"].split(";")


def test_tronco_vizinho_ao_lado_de_inclinada_nao_vira_altura():
    rng = np.random.default_rng(8)
    inclinada = _tronco_inclinado(rng, 2.0, 4.0, 6.0, 30.0, 0.0, az=0.0)
    xt = 2.0 + 6.0 * np.tan(np.radians(30.0))
    vizinho = _tronco(rng, xt, 4.8, 0.0, 14.0)
    st = _mede(_solo(), np.vstack([inclinada, vizinho]))
    ref = [s for s in st if s["x"] < 3.0]
    assert len(ref) == 1 and ref[0]["height_m"] < 8.0
