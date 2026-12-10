"""Recorte (retangulo, poligono, cantos de CSV), sugestao automatica, solo (MDT, aviso) e desfazer do recorte.
Nuvem sintetica (so verifica o codigo, nao a ciencia). Os cantos do CSV da Etapa 2 vem da bancada (MANGUE_BANCADA)."""
import math
import os
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from matplotlib.path import Path as MplPath

from tls_mangue.synthetic import make_plot
from mangue_app.servidor import criar_app
from mangue_app.sessao import Sessao, rect_corners

DESLOC = np.array([500000.0, 7460000.0, 2.0])  # make_plot soma isto ao gravar o LAZ


def espera(cli, resp, limite=240):
    assert resp.status_code == 202, resp.text
    tid = resp.json()["tarefa"]
    t0 = time.time()
    while time.time() - t0 < limite:
        j = cli.get(f"/api/tarefa/{tid}").json()
        if j["estado"] in ("concluida", "erro"):
            return j
        time.sleep(0.05)
    raise AssertionError("tarefa nao terminou")


def area_poligono(p):
    p = np.asarray(p, float)
    x, y = p[:, 0], p[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


@pytest.fixture(scope="module")
def sintetico(tmp_path_factory):
    d = tmp_path_factory.mktemp("rec")
    cloud, truth, area = make_plot(seed=1, out_las=d / "sint.laz")
    return dict(nuvem=d / "sint.laz", cloud=cloud, truth=truth, pasta=d)


@pytest.fixture()
def cli(sintetico, tmp_path):
    c = TestClient(criar_app(projetos=tmp_path / "proj"))
    r = c.post("/api/projeto/abrir", json=dict(nuvem=str(sintetico["nuvem"]), pasta=str(tmp_path / "p"), voxel=0.02))
    j = espera(c, r)
    assert j["estado"] == "concluida", j
    c.origem = np.array(j["resultado"]["origin"])
    c.n_total = j["resultado"]["n"]
    c.sint = sintetico
    return c


def local(xy_nuvem, origem):
    """Coordenadas da nuvem sintetica (0..15) para o sistema local do projeto."""
    return np.asarray(xy_nuvem, float) + DESLOC[:2] - origem[:2]


# ---------------------------------------------------------------- retangulo

def test_recorte_retangulo(cli):
    r = cli.post("/api/recorte", json=dict(cx=7.5, cy=8.0, w=10.0, h=6.0, ang=30.0))
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["area_m2"] == pytest.approx(60.0)
    esperado = rect_corners(7.5, 8.0, 10.0, 6.0, 30.0)
    assert np.allclose(np.array(j["cantos"]), esperado, atol=1e-6)
    assert j["poligono"] is None
    assert j["pontos_dentro"] > 1000
    # os pontos dentro batem com a conta feita a mao (retangulo girado)
    s = cli.app.state.estado.projeto.sessao
    caminho = MplPath(esperado)
    assert j["pontos_dentro"] == int(caminho.contains_points(s.raw[:, :2]).sum())
    # recorte invalido: largura zero, quatro cantos errados, falta de campos
    assert cli.post("/api/recorte", json=dict(cx=1, cy=1, w=0, h=5)).status_code == 422
    assert cli.post("/api/recorte", json=dict(cx=1, cy=1)).status_code == 422
    assert "erro" in cli.post("/api/recorte", json=dict(cantos=[[0, 0], [1, 1]])).json()


def test_recorte_em_coordenadas_utm(cli):
    o = cli.origem
    r = cli.post("/api/recorte", json=dict(cx=o[0] + 7.5, cy=o[1] + 8.0, w=10, h=10, ang=0, coordenadas="utm"))
    assert r.status_code == 200
    assert r.json()["cx"] == pytest.approx(7.5) and r.json()["cy"] == pytest.approx(8.0)


# ---------------------------------------------------------------- poligono desenhado

def test_recorte_poligono_desenhado(cli):
    pent = [[2, 2], [12, 3], [14, 9], [8, 14], [1, 10]]  # pentagono convexo
    r = cli.post("/api/recorte", json=dict(poligono=pent))
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["area_m2"] == pytest.approx(area_poligono(pent))
    assert j["poligono"] == pent
    s = cli.app.state.estado.projeto.sessao
    dentro = MplPath(np.array(pent, float)).contains_points(s.raw[:, :2])
    assert j["pontos_dentro"] == int(dentro.sum()) and 0 < j["pontos_dentro"] < cli.n_total
    assert np.array_equal(s.mask(s.raw), dentro)
    # margem: a mascara com margem inclui a faixa em volta do poligono
    assert s.mask(s.raw, margin=1.0).sum() > dentro.sum()

    # poligono em L (concavo): a area e a do L, nao a da caixa
    ele = [[0, 0], [10, 0], [10, 4], [4, 4], [4, 10], [0, 10]]
    j = cli.post("/api/recorte", json=dict(poligono=ele)).json()
    assert j["area_m2"] == pytest.approx(64.0)
    pts = np.array([[2.0, 8.0], [8.0, 8.0], [8.0, 2.0]])
    assert list(s.mask(np.column_stack([pts, np.zeros(3)]))) == [True, False, True]

    # solo e deteccao funcionam sobre o poligono
    t = espera(cli, cli.post("/api/solo", json={}))
    assert t["estado"] == "concluida", t

    # invalidos: poucos vertices, autointersecao, area nula, coordenada nao numerica
    for ruim in ([[0, 0], [1, 1]], [[0, 0], [4, 4], [4, 0], [0, 4]], [[0, 0], [1, 1], [2, 2]]):
        r = cli.post("/api/recorte", json=dict(poligono=ruim))
        assert r.status_code == 422 and "erro" in r.json(), ruim
    assert cli.post("/api/recorte", json=dict(poligono=[[0, 0], [1, "a"], [2, 3]])).status_code == 422


# ---------------------------------------------------------------- cantos de CSV (Etapa 2)

BANCADA = os.environ.get("MANGUE_BANCADA")


@pytest.mark.skipif(not BANCADA, reason="MANGUE_BANCADA nao definida (referencias da Etapa 2 ficam fora do repositorio)")
def test_recorte_cantos_csv(cli):
    import pandas as pd
    csv = Path(BANCADA) / "referencias" / "H2" / "poligono.csv"
    if not csv.exists():
        pytest.skip(f"{csv} nao existe")
    cantos = pd.read_csv(csv)[["x", "y"]].to_numpy(float)
    assert len(cantos) == 4
    # leva os cantos para o meio da nuvem sintetica (so o formato e a area importam aqui)
    centro = np.array([7.5, 8.0])
    cantos_loc = local(cantos - cantos.mean(0) + centro, cli.origem)
    r = cli.post("/api/recorte", json=dict(cantos=cantos_loc.tolist()))
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["area_m2"] == pytest.approx(82.53, abs=0.02)  # area do poligono de referencia (meta.json: 82,5 m2)
    assert j["pontos_dentro"] > 1000
    assert np.allclose(np.array(j["cantos"]), cantos_loc, atol=1e-6)  # o quadrilatero exato, nao um retangulo aproximado
    # em coordenadas UTM da nuvem (o sistema em que o CSV foi feito) da o mesmo recorte
    utm = cantos - cantos.mean(0) + centro + DESLOC[:2]
    j2 = cli.post("/api/recorte", json=dict(cantos=utm.tolist(), coordenadas="utm")).json()
    assert j2["area_m2"] == pytest.approx(j["area_m2"], abs=1e-6)
    assert j2["pontos_dentro"] == j["pontos_dentro"]


def test_cantos_quadrilatero_generico(cli):
    quad = [[1, 1], [11, 2], [10, 10], [0, 9]]
    j = cli.post("/api/recorte", json=dict(cantos=quad)).json()
    assert j["area_m2"] == pytest.approx(area_poligono(quad))


# ---------------------------------------------------------------- sugestao

def test_sugestao_area(cli):
    r = cli.get("/api/recorte/sugestao", params=dict(area_m2=300))
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["area_m2"] == pytest.approx(300, rel=0.01)
    caminho = MplPath(np.array(j["cantos"]))
    fustes = local(cli.sint["truth"][["x", "y"]].to_numpy(), cli.origem)
    assert caminho.contains_points(fustes).all(), "a area sugerida deixou fustes de fora"
    assert j["pontos_dentro"] >= 0.8 * cli.n_total
    # so propoe: o recorte da sessao nao muda ate o POST
    s = cli.app.state.estado.projeto.sessao
    antes = dict(s.crop)
    cli.get("/api/recorte/sugestao", params=dict(area_m2=200))
    assert s.crop == antes
    # area maior que a nuvem inteira ou invalida: mensagem em portugues
    assert cli.get("/api/recorte/sugestao", params=dict(area_m2=-1)).status_code == 422


def test_sugestao_usa_distancia_da_estacao():
    """Duas manchas de pontos acima do solo com a mesma densidade: a sugestao vai para a que fica perto da estacao."""
    rng = np.random.default_rng(3)
    s = Sessao()
    perto = np.column_stack([rng.uniform(0, 8, 20000), rng.uniform(0, 8, 20000), rng.uniform(0.0, 4.0, 20000)])
    longe = np.column_stack([rng.uniform(40, 48, 21000), rng.uniform(0, 8, 21000), rng.uniform(0.0, 4.0, 21000)])  # um pouco mais densa
    s.raw = s.disp = np.vstack([perto, longe]).astype(np.float32)
    s.estacoes = None
    s.sugerir_recorte(64.0)
    assert s.crop["cx"] > 30  # so densidade: vence a mancha mais densa (longe)
    s.estacoes = np.array([[4.0, 4.0]])
    s.sugerir_recorte(64.0)
    assert s.crop["cx"] < 15  # com a estacao: a mancha que ela enxerga bem


def test_estacoes_do_e57(tmp_path):
    """As posicoes das estacoes vem de e57_stream.listar_scans (pose = posicao do scanner, menos a origem local)."""
    from e57_sintetico import escreve_e57
    rng = np.random.default_rng(0)
    a = rng.uniform(0, 5, (300, 3)); b = rng.uniform(0, 5, (300, 3))
    f = tmp_path / "duas.e57"
    escreve_e57(f, [dict(nome="a", xyz=a, pose=(1, 0, 0, 0, 10.0, 20.0, 1.5)), dict(nome="b", xyz=b, pose=(1, 0, 0, 0, 30.0, 25.0, 1.5))], extras=("estado2bits",))
    est = Sessao.estacoes_do_arquivo(f)
    assert est is not None and est.shape == (2, 2)
    assert np.allclose(sorted(est[:, 0]), [10.0, 30.0]) and np.allclose(sorted(est[:, 1]), [20.0, 25.0])
    # fonte sem estacoes (LAS, XYZ): so densidade
    assert Sessao.estacoes_do_arquivo(tmp_path / "x.laz") is None


# ---------------------------------------------------------------- solo

def test_solo_devolve_mdt(cli):
    cli.post("/api/recorte", json=dict(cx=7.5, cy=8.0, w=14, h=14, ang=20))
    t = espera(cli, cli.post("/api/solo", json={}))
    assert t["estado"] == "concluida", t
    res = t["resultado"]
    m = res["mdt"]
    assert m["nx"] * m["ny"] <= 20000 and len(m["z"]) == m["nx"] * m["ny"]  # malha de baixa resolucao
    z = [v for v in m["z"] if v is not None]
    assert len(z) > 0 and max(z) - min(z) < 1.0  # solo quase plano no sintetico
    assert any(v is None for v in m["z"])  # fora do recorte girado nao se desenha solo
    assert res["aviso"] is None and res["lacuna_solo"] < 0.3
    assert 0 < res["altura"]["p95_m"] < 15
    # altura normalizada para a tela
    r = cli.get("/api/nuvem/amostra", params=dict(n=50000, modo="altura_norm"))
    assert r.status_code == 200


def test_sem_solo_mensagem_clara(tmp_path):
    """Nuvem sem chao suficiente (pontos esparsos): erro em portugues, 422, sem stack trace."""
    rng = np.random.default_rng(0)
    n = 1500
    xyz = np.column_stack([rng.uniform(0, 40, n), rng.uniform(0, 40, n), rng.uniform(0, 8, n)])
    f = tmp_path / "esparsa.xyz"
    np.savetxt(f, xyz, fmt="%.3f")
    c = TestClient(criar_app(projetos=tmp_path / "proj"))
    j = espera(c, c.post("/api/projeto/abrir", json=dict(nuvem=str(f), pasta=str(tmp_path / "p"), voxel=0.02)))
    assert j["estado"] == "concluida", j
    c.post("/api/recorte", json=dict(cx=20, cy=20, w=40, h=40, ang=0))
    t = espera(c, c.post("/api/solo", json={}))
    assert t["estado"] == "erro" and t["codigo"] == 422
    msg = t["mensagem"]
    assert "solo" in msg.lower() and "Traceback" not in msg and "RuntimeError" not in msg
    # e o recorte fora da nuvem tambem
    c.post("/api/recorte", json=dict(cx=900, cy=900, w=10, h=10, ang=0))
    t = espera(c, c.post("/api/solo", json={}))
    assert t["estado"] == "erro" and "recorte" in t["mensagem"].lower()


def test_aviso_solo_vazio(sintetico, tmp_path):
    """Mais de 30% das celulas do MDT sem ponto do chao gera aviso na resposta de POST /api/solo."""
    cloud = sintetico["cloud"].copy()
    ok = ~((cloud[:, 0] > 9.0) & (cloud[:, 2] < 0.4))  # sem retorno do chao em 40% da parcela
    f = tmp_path / "sem_chao.xyz"
    np.savetxt(f, cloud[ok] + DESLOC, fmt="%.4f")
    c = TestClient(criar_app(projetos=tmp_path / "proj"))
    j = espera(c, c.post("/api/projeto/abrir", json=dict(nuvem=str(f), pasta=str(tmp_path / "p"), voxel=0.02)))
    assert j["estado"] == "concluida", j
    c.post("/api/recorte", json=dict(cx=7.5, cy=8.0, w=15, h=16, ang=0))
    t = espera(c, c.post("/api/solo", json={}))
    assert t["estado"] == "concluida", t
    res = t["resultado"]
    assert res["lacuna_solo"] > 0.30
    assert res["aviso"] and "30%" in res["aviso"] and "chao" in res["aviso"]
    # o mesmo recorte sobre a metade que tem chao: sem aviso
    c.post("/api/recorte", json=dict(cx=4.0, cy=8.0, w=7, h=15, ang=0))
    t = espera(c, c.post("/api/solo", json={}))
    assert t["estado"] == "concluida" and t["resultado"]["aviso"] is None, t


# ---------------------------------------------------------------- desfazer

def test_desfazer_recorte(cli):
    c0 = cli.post("/api/recorte", json=dict(cx=7.5, cy=8.0, w=12, h=12, ang=0)).json()
    espera(cli, cli.post("/api/solo", json={}))
    cli.post("/api/recorte", json=dict(poligono=[[2, 2], [12, 3], [14, 9], [8, 14]]))
    cli.post("/api/recorte", json=dict(cx=7.5, cy=8.0, w=5, h=5, ang=45))
    s = cli.app.state.estado.projeto.sessao
    assert s.crop["w"] == 5
    r = cli.post("/api/desfazer", json={})
    assert r.status_code == 200 and r.json()["desfeita"]["acao"] == "recorte"
    assert s.crop["poligono"] is not None and s.area() == pytest.approx(area_poligono([[2, 2], [12, 3], [14, 9], [8, 14]]))
    cli.post("/api/desfazer", json={})
    assert s.crop["w"] == 12 and s.crop.get("poligono") is None
    assert s.area() == pytest.approx(c0["area_m2"])
    # o solo era de outro recorte: e refeito sob demanda
    assert s.xyz_n is None
    t = espera(cli, cli.post("/api/solo", json={}))
    assert t["estado"] == "concluida"
    # o primeiro recorte tambem se desfaz (volta ao inicial); depois nao ha mais o que desfazer
    assert cli.post("/api/desfazer", json={}).status_code == 200
    assert cli.post("/api/desfazer", json={}).status_code == 409


def test_recorte_poligono_persiste_no_projeto(sintetico, tmp_path):
    pasta = tmp_path / "p"
    c = TestClient(criar_app(projetos=tmp_path / "proj"))
    j = espera(c, c.post("/api/projeto/abrir", json=dict(nuvem=str(sintetico["nuvem"]), pasta=str(pasta), voxel=0.02)))
    assert j["estado"] == "concluida"
    pent = [[2, 2], [12, 3], [14, 9], [8, 14], [1, 10]]
    c.post("/api/recorte", json=dict(poligono=pent))
    c.app.state.estado.fechar()
    c2 = TestClient(criar_app(projetos=tmp_path / "proj"))
    j = espera(c2, c2.post("/api/projeto/abrir", json=dict(pasta=str(pasta))))
    assert j["estado"] == "concluida", j
    s = c2.app.state.estado.projeto.sessao
    assert s.crop["poligono"] == pent
    assert s.area() == pytest.approx(area_poligono(pent))
