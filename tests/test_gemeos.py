"""Gemeos paralelos (twin_radius): duas cadeias quase iguais a poucos cm uma da outra sao um tronco so."""
import math
import numpy as np

from tls_mangue.config import Params
from tls_mangue.stems import detect_stems, filter_chains
from tls_mangue.synthetic import _cyl


def _cadeia(x0, y0, r, lean=0.0, az=0.0, n=10, rmse=0.004):
    zs = [0.5 + 0.3 * k for k in range(n)]
    t = math.tan(math.radians(lean))
    return {"z": zs, "x": [x0 + z * t * math.cos(math.radians(az)) for z in zs],
            "y": [y0 + z * t * math.sin(math.radians(az)) for z in zs], "r": [r] * n,
            "rmse": [rmse] * n, "arc": [300.0] * n, "sparse": [False] * n, "miss": 0}


def _filtra(chains, **kw):
    p = Params()
    for k, v in kw.items():
        setattr(p, k, v)
    return filter_chains(chains, p)


def test_gemeos_paralelos_ficam_um_so_o_menos_inclinado():
    a = _cadeia(0, 0, 0.10, lean=3, az=50)
    b = _cadeia(0.22, 0, 0.10, lean=5, az=60)
    out = _filtra([a, b])
    assert len(out) == 1 and out[0] is a
    assert len(_filtra([_cadeia(0, 0, 0.10, 3, 50), _cadeia(0.22, 0, 0.10, 5, 60)], twin_radius=0.0)) == 2


def test_gemeos_empate_fica_o_de_melhor_ajuste():
    a = _cadeia(0, 0, 0.10, lean=4, az=50, rmse=0.006)
    b = _cadeia(0.22, 0, 0.10, lean=4, az=50, rmse=0.003)
    out = _filtra([a, b])
    assert len(out) == 1 and out[0] is b


def test_vizinhos_reais_a_045m_sobrevivem():
    out = _filtra([_cadeia(0, 0, 0.10, 3, 50), _cadeia(0.45, 0, 0.10, 3, 50)])
    assert len(out) == 2


def test_gemeos_nao_paralelos_ou_dap_diferente_sobrevivem():
    # inclinados (15 graus) para lados opostos (180 graus de diferenca)
    assert len(_filtra([_cadeia(0, 0, 0.10, 15, 180), _cadeia(0.25, 0, 0.10, 15, 0)])) == 2
    # 50 graus de diferenca de direcao
    assert len(_filtra([_cadeia(0, 0, 0.10, 15, 180), _cadeia(0.25, 0, 0.10, 15, 130)])) == 2
    # razao de raios < 0,75
    assert len(_filtra([_cadeia(0, 0, 0.10, 3, 50), _cadeia(0.25, 0, 0.05, 3, 50)])) == 2


def _v(sep0, lean):
    """Dois fustes de mesmo DAP saindo de uma base e se abrindo (lean graus para lados opostos), sep0 m entre os eixos a 0,5 m."""
    k = math.tan(math.radians(lean))
    return [_cadeia(-(sep0 / 2 - 0.5 * k), 0, 0.10, lean=lean, az=180), _cadeia(sep0 / 2 - 0.5 * k, 0, 0.10, lean=lean, az=0)]


def test_garfo_em_v_sobrevive():
    # 12 graus para lados opostos: 0,25 m a 0,5 m de altura e ~0,9 m a 2 m
    assert len(_filtra(_v(0.25, 12))) == 2
    # garfo suave: a mediana da distancia fica dentro de 0,30 m, mas ela varia mais de 0,10 m (3 graus de cada lado)
    assert len(_filtra(_v(0.14, 3.5))) == 2
    # e dois fustes de mesma inclinacao e direcao (distancia constante) continuam gemeos
    assert len(_filtra([_cadeia(0, 0, 0.10, 12, 90), _cadeia(0.22, 0, 0.10, 12, 90)])) == 1


def test_gemeos_em_nuvem_sintetica():
    rng = np.random.default_rng(1)
    pts = []
    for x in (0.0, 0.22):
        p, n = _cyl(rng, [x, 0, 0], [x, 0, 5.0], 0.10, 2500)
        pts.append(p + n * rng.normal(0, 0.003, len(p))[:, None])
    pts = np.vstack(pts)
    pts = pts[pts[:, 2] > 0]
    p = Params()
    p0 = Params(); p0.twin_radius = 0.0
    n_off = len(detect_stems(pts, p0)[0])
    n_on = len(detect_stems(pts, p)[0])
    assert n_off == 2 and n_on == 1
