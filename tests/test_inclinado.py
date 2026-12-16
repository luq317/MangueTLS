"""DAP perpendicular ao tronco inclinado (cilindro sintetico de raio 0,15 m, ruido de 3 mm, solo plano em z=0)."""
import math
import numpy as np

from tls_mangue.config import Params
from tls_mangue.stems import detect_stems
from tls_mangue.synthetic import _cyl


def _tronco(lean_deg, r=0.15, altura=5.0, seed=3, dens=2500):
    rng = np.random.default_rng(seed)
    t = math.radians(lean_deg)
    L = altura / math.cos(t)
    p1 = [L * math.sin(t) * math.cos(0.7), L * math.sin(t) * math.sin(0.7), altura]
    pts, nrm = _cyl(rng, [0, 0, 0], p1, r, dens)
    pts = pts + nrm * rng.normal(0, 0.003, len(pts))[:, None]
    return pts[pts[:, 2] > 0]


def _mede(lean, **kw):
    p = Params()
    for k, v in kw.items():
        setattr(p, k, v)
    stems, _ = detect_stems(_tronco(lean), p)
    return stems


def test_dbh_tronco_inclinado_30():
    st = _mede(30)
    assert len(st) == 1
    s = st[0]
    assert abs(s["dbh_cm"] - 30.0) <= 1.0
    assert "TILT_CORRECTED" in s["flags"].split(";")
    assert abs(s["lean_deg"] - 30) < 3
    assert abs(math.degrees(math.atan2(s["axis_dy"], s["axis_dx"])) - 0.7 * 180 / math.pi) < 5
    assert abs(s["lean_az_deg"] - math.degrees(0.7)) < 5
    assert s["axis_dz"] > 0
    assert abs(s["axis_dx"] ** 2 + s["axis_dy"] ** 2 + s["axis_dz"] ** 2 - 1) < 1e-9


def test_tronco_vertical_igual():
    a = _mede(0)
    b = _mede(0, tilt_min_deg=90.0)
    assert len(a) == len(b) == 1
    assert "TILT_CORRECTED" not in a[0]["flags"].split(";")
    assert abs(a[0]["dbh_cm"] - b[0]["dbh_cm"]) < 1e-9


def test_aceita_ate_limite_de_inclinacao():
    assert len(_mede(35)) == 1
    assert len(_mede(50)) == 0
    assert len(_mede(50, max_lean_deg=60.0, tilt_link_max_deg=60.0)) == 1
    assert len(_mede(70, max_lean_deg=60.0, tilt_link_max_deg=60.0)) == 0


def test_root_margin_030():
    assert Params().root_margin == 0.30


def test_segunda_passada_nao_altera_verticais():
    rng = np.random.default_rng(5)
    a = _tronco(0, seed=1)
    b = _tronco(0, seed=2) + np.array([0.3, 0.0, 0.0])
    orfao, _ = _cyl(rng, [2.0, 2.0, 1.0], [2.0, 2.0, 1.6], 0.05, 2500)
    nuvem = np.vstack([a, b, orfao])
    on, _ = detect_stems(nuvem, Params())
    off, _ = detect_stems(nuvem, Params(tilt_min_deg=90.0))
    assert len(on) == len(off)
    assert sorted(round(s["dbh_cm"], 9) for s in on) == sorted(round(s["dbh_cm"], 9) for s in off)


def test_vertical_campos_do_eixo_e_altura_igual():
    a = _mede(0)[0]
    b = _mede(0, tilt_min_deg=90.0)[0]
    for k in ("lean_az_deg", "axis_dx", "axis_dy", "axis_dz"):
        assert k in a
    assert a["dbh_height_m"] == b["dbh_height_m"]


def test_altura_de_medicao_ao_longo_do_eixo_30():
    s = _mede(30)[0]
    assert abs(s["dbh_height_m"] - 1.3) < 1e-6


def _cadeias_curtas(lean_deg, n=6, step=0.25):
    d = step * math.tan(math.radians(lean_deg))
    return [{"z": [0.5 + i * step], "x": [i * d], "y": [0.0], "r": [0.15], "rmse": [0.005], "arc": [200.0], "miss": 0}
            for i in range(n)]


def test_segunda_passada_usa_limite_do_elo():
    from tls_mangue.stems import _tilted_chains
    cad = _cadeias_curtas(50)
    # elo de 50 graus: so liga se o limite do elo (min(max_lean_deg, tilt_link_max_deg)) for >= 50
    assert len(_tilted_chains(cad, Params(max_lean_deg=60.0, tilt_link_max_deg=40.0))) == 0
    assert len(_tilted_chains(cad, Params(max_lean_deg=60.0, tilt_link_max_deg=60.0))) == 1
    assert len(_tilted_chains(cad, Params(max_lean_deg=40.0, tilt_link_max_deg=60.0))) == 0
