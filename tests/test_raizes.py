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
    assert 6.0 - 1.0 <= mx <= 200 * p.root_r_max + 0.5  # gerador: raio 0,03-0,06 m; circulo em tubo inclinado infla


# ---------------------------------------------------------------- detector proprio (raizes em arco)
from tls_mangue import raizes as rz


def _tubo(curva, raio, rng, esp=0.01):
    """Pontos na superficie de um tubo ao redor de uma polilinha densa (n,3)."""
    pts = []
    for a, b in zip(curva[:-1], curva[1:]):
        t = b - a; L = np.linalg.norm(t)
        if L == 0:
            continue
        t = t / L
        u = np.cross(t, [0, 0, 1.0]); u = u / np.linalg.norm(u) if np.linalg.norm(u) > 1e-6 else np.array([1.0, 0, 0])
        v = np.cross(t, u)
        n = max(2, int(L / esp)); m = max(8, int(2 * math.pi * raio / esp))
        s = rng.random((n * m, 1)) * L; th = rng.random(n * m) * 2 * math.pi
        pts.append(a + s * t + raio * (np.cos(th)[:, None] * u + np.sin(th)[:, None] * v))
    return np.vstack(pts)


def _nuvem_arcos(rng, galho=True, raizes=True):
    th = np.linspace(0, 2 * math.pi, 400, endpoint=False)
    partes = []
    # tronco r = 0,12 em (0,0)
    for z in np.arange(0, 5.0, 0.01):
        partes.append(np.c_[0.12 * np.cos(th), 0.12 * np.sin(th), np.full(len(th), z)][::8])
    if raizes:
        for ang in (0, 90, 180, 270):
            a = math.radians(ang)
            t = np.linspace(0, 1, 200)
            d = 0.12 + 1.08 * t; z = 1.8 * (1 - t ** 2)
            partes.append(_tubo(np.c_[d * math.cos(a), d * math.sin(a), z], 0.03, rng))
    if galho:
        partes.append(_tubo(np.c_[np.full(120, 0.6), np.zeros(120), np.linspace(0.75, 3.5, 120)], 0.02, rng))
    xyz = np.vstack(partes)
    return xyz + rng.normal(0, 0.002, xyz.shape)


def _sem_detector(monkeypatch):
    monkeypatch.setattr(rz, "detectar_rizoforos", lambda *a, **k: [])


def test_arcos_sinteticos_detectados_sem_mudar_fustes(monkeypatch):
    rng = np.random.default_rng(3); p = Params()
    xyz = _nuvem_arcos(rng)
    com, info = st.detect_stems(xyz, p)
    _sem_detector(monkeypatch)
    sem, _ = st.detect_stems(xyz, p)
    novas = {"_rizoforos", "n_rizoforos", "n_rizoforos_05m", "rizoforo_diam_med_cm", "rizoforo_diam_max_cm",
             "rizoforo_alt_max_m", "rizoforo_vol_m3"}
    assert len(com) == len(sem) >= 1
    for a, b in zip(com, sem):
        assert list(a.keys()) == list(b.keys())
        for k, v in b.items():
            if k in novas:
                continue
            if isinstance(v, np.ndarray):
                assert np.array_equal(a[k], v), k
            else:
                assert a[k] == v or (v != v and a[k] != a[k]), k
    tronco = min(com, key=lambda s: math.hypot(s["x"], s["y"]))
    assert tronco["n_rizoforos"] >= 3
    # nenhum rizoforo e o galho vertical (x ~ 0,6, quase constante)
    for m in tronco["_rizoforos"]:
        g = m["geom"]
        assert not (max(g["z"]) > 2.5 and np.ptp(g["x"]) < 0.1)


def test_sem_raizes_lista_vazia():
    rng = np.random.default_rng(4); p = Params()
    xyz = _nuvem_arcos(rng, galho=True, raizes=False)
    stems, _ = st.detect_stems(xyz, p)
    assert rz.detectar_rizoforos(xyz, stems, p) == []
    assert rz.detectar_rizoforos(xyz, [], p) == []


def test_raizes_que_se_cruzam_nao_viram_uma_so():
    rng = np.random.default_rng(5); p = Params()
    partes = []
    th = np.linspace(0, 2 * math.pi, 400, endpoint=False)
    for z in np.arange(0, 5.0, 0.01):
        partes.append(np.c_[0.12 * np.cos(th), 0.12 * np.sin(th), np.full(len(th), z)][::8])
    # duas raizes retas em X (descem do tronco em direcoes diferentes e se cruzam na mesma altura)
    for a0, a1 in ((0.0, 40.0), (40.0, 0.0)):
        t = np.linspace(0, 1, 150); a = np.radians(a0 + (a1 - a0) * t)
        d = 0.12 + 1.0 * t; z = 1.8 * (1 - t ** 2)
        partes.append(_tubo(np.c_[d * np.cos(a), d * np.sin(a), z], 0.03, rng))
    xyz = np.vstack(partes); xyz = xyz + rng.normal(0, 0.002, xyz.shape)
    stems, _ = st.detect_stems(xyz, p)
    assert sum(s["n_rizoforos"] for s in stems) >= 2


def test_desempenho_2M_pontos_200_fustes():
    import time
    rng = np.random.default_rng(6); p = Params()
    N = 2_000_000
    xyz = np.c_[rng.uniform(0, 100, N), rng.uniform(0, 100, N), rng.uniform(0, 4, N)]
    stems = [{"x": float(x), "y": float(y), "_bx": np.array([0.0, x]), "_by": np.array([0.0, y]), "_r": 0.1}
             for x, y in rng.uniform(5, 95, (200, 2))]
    t0 = time.time()
    rz.detectar_rizoforos(xyz, stems, p)
    assert time.time() - t0 < 90


def test_dedup_contra_roots_out_com_grades_de_z_diferentes():
    p = Params()
    # mesma raiz (reta inclinada) amostrada em z = 0,5; 0,75; ... (antiga) e em z = 0,3; 0,55; ... (nova)
    def raiz(zs):
        return {"z": list(zs), "x": [0.5 + 0.4 * (1.3 - z) for z in zs], "y": [0.0] * len(zs), "r": [0.03] * len(zs),
                "rmse": [0.0] * len(zs), "arc": [90.0] * len(zs), "sparse": [False] * len(zs), "miss": 0}
    velha = raiz([0.5, 0.75, 1.0, 1.25]); nova = raiz([0.3, 0.55, 0.8, 1.05, 1.3])
    assert rz._mesma_raiz(nova, velha, p)
    outra = raiz([0.3, 0.55, 0.8, 1.05]); outra["y"] = [0.6] * 4
    assert not rz._mesma_raiz(outra, velha, p)
    # ponta a ponta: nuvem com uma raiz; o detector nao devolve a que ja existe em `existentes`
    rng = np.random.default_rng(3)
    xyz = _nuvem_arcos(rng, galho=False)
    stems, _ = st.detect_stems(xyz, p)
    novas = rz.detectar_rizoforos(xyz, stems, p)
    assert novas
    info = {}
    de_novo = rz.detectar_rizoforos(xyz, stems, p, existentes=novas, info=info)
    assert de_novo == [] and info["duplicadas_com_existentes"] >= len(novas)
