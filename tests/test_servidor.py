"""Servidor local (FastAPI) e projeto. Usa a nuvem sintetica (so verifica o codigo, nao a ciencia)."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tls_mangue.synthetic import make_plot
from mangue_app import servidor
from mangue_app.servidor import criar_app, escolher_porta, LIMITE_AMOSTRA

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def nuvem(tmp_path_factory):
    d = tmp_path_factory.mktemp("nuvem")
    make_plot(seed=1, out_las=d / "sint.laz")
    return d / "sint.laz"


def espera(cli, resp, limite=240):
    """Espera a tarefa em segundo plano terminar e devolve o JSON final."""
    assert resp.status_code == 202, resp.text
    tid = resp.json()["tarefa"]
    t0 = time.time()
    while time.time() - t0 < limite:
        r = cli.get(f"/api/tarefa/{tid}")
        assert r.status_code == 200
        j = r.json()
        assert set(j) >= {"estado", "progresso", "mensagem"}
        if j["estado"] in ("concluida", "erro"):
            return j
        time.sleep(0.05)
    raise AssertionError("tarefa nao terminou")


def le_binario(conteudo):
    """Formato de FORMATO.md: cabecalho JSON de uma linha + Float32 xyz + UInt8 por ponto."""
    i = conteudo.index(b"\n")
    cab = json.loads(conteudo[:i].decode("utf-8"))
    corpo = conteudo[i + 1:]
    n = cab["n"]
    assert len(corpo) == n * 12 + n
    xyz = np.frombuffer(corpo[: n * 12], dtype="<f4").reshape(n, 3)
    v = np.frombuffer(corpo[n * 12:], dtype=np.uint8)
    return cab, xyz, v


def abre(cli, nuvem, pasta, **kw):
    r = cli.post("/api/projeto/abrir", json=dict(nuvem=str(nuvem), pasta=str(pasta), voxel=0.02, **kw))
    j = espera(cli, r)
    assert j["estado"] == "concluida", j
    return r.json()


# ---------------------------------------------------------------- escuta so em 127.0.0.1

def test_so_127():
    """O servidor iniciado por `python -m mangue_app` so escuta em 127.0.0.1 (teste com socket de verdade)."""
    env = dict(os.environ, PYTHONPATH=str(RAIZ), PYTHONUNBUFFERED="1")
    proc = subprocess.Popen([sys.executable, "-m", "mangue_app", "--sem-navegador", "--porta", "0"],
                            cwd=str(RAIZ), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        porta = None
        t0 = time.time()
        while time.time() - t0 < 60 and porta is None:
            linha = proc.stdout.readline()
            if not linha and proc.poll() is not None:
                break
            m = re.search(r"http://127\.0\.0\.1:(\d+)", linha)
            if m:
                porta = int(m.group(1))
        assert porta, "o servidor nao informou a porta"
        # 1) responde em 127.0.0.1
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", porta), timeout=1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("nao conectou em 127.0.0.1")
        # 2) nao responde por outro endereco da maquina (o endereco de rede local)
        outro = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("10.255.255.255", 1))  # nao envia pacote; so descobre a interface de saida
            outro = s.getsockname()[0]
            s.close()
        except OSError:
            pass
        if outro and not outro.startswith("127."):
            with pytest.raises(OSError):
                socket.create_connection((outro, porta), timeout=2).close()
        # 3) o socket em escuta esta ligado so a 127.0.0.1 (lsof, onde existir)
        if shutil.which("lsof"):
            r = subprocess.run(["lsof", "-nP", f"-iTCP:{porta}", "-sTCP:LISTEN"], capture_output=True, text=True)
            escuta = [l for l in r.stdout.splitlines() if "LISTEN" in l]
            assert escuta, r.stdout
            assert all("127.0.0.1:" in l for l in escuta), escuta
            assert not any("*:" in l or "0.0.0.0" in l for l in escuta), escuta
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_porta_ocupada_escolhe_outra():
    ocupado = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    ocupado.bind(("127.0.0.1", 0))
    ocupado.listen(1)
    porta_ocupada = ocupado.getsockname()[1]
    try:
        s = escolher_porta(porta_ocupada)
        try:
            host, porta = s.getsockname()
            assert host == "127.0.0.1"
            assert porta != porta_ocupada and porta > 0
        finally:
            s.close()
    finally:
        ocupado.close()


# ---------------------------------------------------------------- projeto sintetico

def test_abrir_projeto_sintetico(nuvem, tmp_path):
    cli = TestClient(criar_app())
    pasta = tmp_path / "proj"
    j = abre(cli, nuvem, pasta)
    assert j["id"] and (pasta / "parametros.json").exists() and (pasta / "nuvem_reduzida.npz").exists()
    # recorte sugerido, solo, deteccao
    sug = cli.get("/api/recorte/sugestao", params=dict(area_m2=225)).json()
    assert sug["w"] == pytest.approx(15.0)
    r = cli.post("/api/recorte", json=sug)
    assert r.status_code == 200 and r.json()["area_m2"] == pytest.approx(225.0)
    assert espera(cli, cli.post("/api/solo", json={}))["estado"] == "concluida"
    fim = espera(cli, cli.post("/api/detectar", json={}))
    assert fim["estado"] == "concluida", fim
    arv = cli.get("/api/arvores").json()["arvores"]
    assert len(arv) >= 20
    assert {"stem_id", "dbh_cm", "height_m", "sp", "cond", "deleted"} <= set(arv[0])
    res = cli.get("/api/resumo").json()
    assert res["todos (nao removidos)"]["n"] == len(arv)
    # edicao, desfazer
    sid = arv[0]["stem_id"]
    assert cli.patch(f"/api/arvores/{sid}", json=dict(sp="Rh", cond="v")).status_code == 200
    assert cli.get("/api/arvores").json()["arvores"][0]["sp"] == "Rh"
    assert cli.post("/api/desfazer").status_code == 200
    assert cli.get("/api/arvores").json()["arvores"][0]["sp"] == "?"
    # reabrir restaura (recorte e arvores); correcoes.json no projeto
    cli.patch(f"/api/arvores/{sid}", json=dict(sp="Av"))
    cli.app.state.estado.fechar()  # (o navegador fechou: o bloqueio e liberado)
    cli2 = TestClient(criar_app())
    r = cli2.post("/api/projeto/abrir", json=dict(pasta=str(pasta)))
    assert espera(cli2, r)["estado"] == "concluida"
    arv2 = cli2.get("/api/arvores").json()["arvores"]
    assert len(arv2) == len(arv) and arv2[0]["sp"] == "Av"
    assert json.loads((pasta / "correcoes.json").read_text(encoding="utf-8"))["arvores"]


def test_amostra_limita_pontos(nuvem, tmp_path):
    app = criar_app()
    cli = TestClient(app)
    abre(cli, nuvem, tmp_path / "p")
    sess = app.state.estado.projeto.sessao
    # nuvem de 4 milhoes de pontos (acima do limite) para provar o teto de verdade
    rng = np.random.default_rng(0)
    sess.raw = rng.random((4_000_000, 3), dtype=np.float32) * 10
    sess.disp = sess._subamostra(sess.raw, LIMITE_AMOSTRA)
    r = cli.get("/api/nuvem/amostra", params=dict(n=10_000_000, modo="altura"))
    assert r.status_code == 200
    cab, xyz, v = le_binario(r.content)
    assert cab["n"] <= 3_000_000 and cab["n"] == len(xyz) == len(v)
    assert set(cab) >= {"n", "campos", "extent", "origin"}
    # n menor e respeitado; regiao tambem respeita o teto
    cab2, xyz2, _ = le_binario(cli.get("/api/nuvem/amostra", params=dict(n=1000)).content)
    assert cab2["n"] == 1000
    r = cli.get("/api/nuvem/regiao", params=dict(x0=0, y0=0, x1=10, y1=10))
    cab3, xyz3, _ = le_binario(r.content)
    assert 0 < cab3["n"] <= 3_000_000
    assert xyz3.min() >= -1e-3 and xyz3[:, :2].max() <= 10.001


def test_amostra_sintetica_formato(nuvem, tmp_path):
    app = criar_app()
    cli = TestClient(app)
    abre(cli, nuvem, tmp_path / "p")
    app.state.estado.projeto.sessao.rgb = None
    r = cli.get("/api/nuvem/amostra", params=dict(n=5000, modo="altura"))
    cab, xyz, v = le_binario(r.content)
    assert cab["n"] == 5000 and len(cab["origin"]) == 3 and len(cab["extent"]) == 3
    assert cab["campos"][:3] == ["x", "y", "z"]
    assert v.max() <= 255 and v.min() >= 0
    r = cli.get("/api/nuvem/amostra", params=dict(modo="rgb"))
    assert r.status_code == 400 and "não tem cor" in r.json()["erro"]


def abre_com_atributos(nuvem, tmp_path):
    """Abre a nuvem sintetica e poe cor e intensidade conhecidas na sessao (alinhadas com raw)."""
    app = criar_app()
    cli = TestClient(app)
    abre(cli, nuvem, tmp_path / "p")
    s = app.state.estado.projeto.sessao
    rng = np.random.default_rng(3)
    s.rgb = rng.integers(0, 256, (len(s.raw), 3), dtype=np.uint8)
    s.inten = rng.integers(0, 65536, len(s.raw)).astype(np.uint16)
    return cli, s


def test_amostra_rgb_formato(nuvem, tmp_path):
    cli, s = abre_com_atributos(nuvem, tmp_path)
    r = cli.get("/api/nuvem/amostra", params=dict(n=2000, modo="rgb"))
    assert r.status_code == 200
    i = r.content.index(b"\n")
    cab = json.loads(r.content[:i])
    n = cab["n"]
    assert cab["campos"] == ["x", "y", "z", "r", "g", "b"] and cab["tipos"] == ["f4", "f4", "f4", "u1", "u1", "u1"]
    corpo = r.content[i + 1:]
    assert len(corpo) == n * 12 + n * 3
    xyz = np.frombuffer(corpo[: n * 12], dtype="<f4").reshape(n, 3)
    cor = np.frombuffer(corpo[n * 12:], dtype=np.uint8).reshape(n, 3)
    pos = {tuple(p): k for k, p in enumerate(s.raw[s.disp_idx])}
    for k in range(0, n, 97):
        assert (cor[k] == s.rgb[s.disp_idx[pos[tuple(xyz[k])]]]).all()


def test_amostra_intensidade(nuvem, tmp_path):
    cli, s = abre_com_atributos(nuvem, tmp_path)
    cab, xyz, v = le_binario(cli.get("/api/nuvem/amostra", params=dict(n=2000, modo="intensidade")).content)
    pos = {tuple(p): k for k, p in enumerate(s.raw[s.disp_idx])}
    for k in range(0, cab["n"], 97):
        assert v[k] == s.inten[s.disp_idx[pos[tuple(xyz[k])]]] >> 8
    cab2, xyz2, v2 = le_binario(cli.get("/api/nuvem/regiao", params=dict(x0=-50, y0=-50, x1=50, y1=50, n=500, modo="intensidade")).content)
    assert cab2["n"] == len(v2) > 0


def test_rgb_sem_cor_400(nuvem, tmp_path):
    app = criar_app()
    cli = TestClient(app)
    abre(cli, nuvem, tmp_path / "p")
    s = app.state.estado.projeto.sessao
    s.rgb = s.inten = None
    for modo, msg in (("rgb", "Este arquivo não tem cor."), ("intensidade", "Este arquivo não tem intensidade.")):
        for rota in ("amostra", "regiao"):
            r = cli.get(f"/api/nuvem/{rota}", params=dict(modo=modo, x0=-50, y0=-50, x1=50, y1=50))
            assert r.status_code == 400 and r.json()["erro"] == msg


def test_amostra_so_recorte(nuvem, tmp_path):
    cli, s = abre_com_atributos(nuvem, tmp_path)
    s.crop = dict(cx=float(s.raw[:, 0].mean()), cy=float(s.raw[:, 1].mean()), w=5.0, h=5.0, ang=0.0)
    r = cli.get("/api/nuvem/amostra", params=dict(n=200, modo="altura", recorte=1))
    cab, xyz, v = le_binario(r.content)
    dentro = int(s.mask(s.raw).sum())
    assert cab["so_recorte"] is True and cab["total"] == dentro and cab["n"] == min(200, dentro)
    assert np.abs(xyz[:, 0] - s.crop["cx"]).max() <= 2.5 + 1e-3 and np.abs(xyz[:, 1] - s.crop["cy"]).max() <= 2.5 + 1e-3
    assert "so_recorte" not in le_binario(cli.get("/api/nuvem/amostra", params=dict(n=10)).content)[0]


def test_caminho_com_espaco_e_acento(nuvem, tmp_path):
    pasta = tmp_path / "Outros computadores" / "Meu laptop çãõ é" / "Projeto parcela 1ª"
    pasta.mkdir(parents=True)
    nuv = pasta / "nuvem com espaço.laz"
    shutil.copy(nuvem, nuv)
    cli = TestClient(criar_app())
    j = abre(cli, nuv, pasta / "meu projeto")
    assert (pasta / "meu projeto" / "nuvem_reduzida.npz").exists()
    assert cli.get("/api/nuvem/amostra", params=dict(n=100)).status_code == 200
    p = json.loads((pasta / "meu projeto" / "parametros.json").read_text(encoding="utf-8"))
    assert p["nuvem"].endswith("nuvem com espaço.laz")
    assert j["id"]


# ---------------------------------------------------------------- erros e bloqueio

def test_erros_em_portugues(nuvem, tmp_path):
    cli = TestClient(criar_app())
    # sem projeto aberto
    r = cli.get("/api/arvores")
    assert r.status_code == 409 and "projeto" in r.json()["erro"].lower()
    # arquivo inexistente
    r = cli.post("/api/projeto/abrir", json=dict(nuvem=str(tmp_path / "nao_existe.laz"), pasta=str(tmp_path / "x")))
    assert r.status_code == 404 and "nao_existe.laz" in r.json()["erro"]
    # formato nao suportado
    ruim = tmp_path / "x.abc"
    ruim.write_text("1 2 3")
    assert cli.post("/api/projeto/abrir", json=dict(nuvem=str(ruim), pasta=str(tmp_path / "y"))).status_code == 400
    abre(cli, nuvem, tmp_path / "p")
    # detectar sem solo
    r = cli.post("/api/detectar", json={})
    assert r.status_code == 409 and "solo" in r.json()["erro"].lower()
    # arvore inexistente
    assert cli.patch("/api/arvores/999", json=dict(sp="Rh")).status_code == 404
    # valor invalido
    r = cli.get("/api/nuvem/amostra", params=dict(n="abc"))
    assert r.status_code == 422 and "erro" in r.json()
    # exportar sem arvores detectadas: mensagem clara (a exportacao em si esta em test_exportar.py)
    r = cli.post("/api/exportar", json={})
    assert r.status_code == 409 and "erro" in r.json()
    # nada de stack trace
    for r in [cli.get("/api/tarefa/inexistente")]:
        assert r.status_code == 404 and "Traceback" not in r.text


def test_zero_fustes_e_sem_solo(tmp_path):
    """Nuvem plana sem fustes: a deteccao termina com erro claro (422), nao com excecao."""
    rng = np.random.default_rng(0)
    xyz = np.column_stack([rng.random(60000) * 15, rng.random(60000) * 15, rng.normal(0, 0.01, 60000)]) + np.array([500000.0, 7e6, 0])
    arq = tmp_path / "plana.xyz"
    np.savetxt(arq, xyz, fmt="%.3f")
    cli = TestClient(criar_app())
    abre(cli, arq, tmp_path / "p")
    cli.post("/api/recorte", json=dict(cx=7.5, cy=7.5, w=10, h=10, ang=0))
    assert espera(cli, cli.post("/api/solo", json={}))["estado"] == "concluida"
    fim = espera(cli, cli.post("/api/detectar", json={}))
    assert fim["estado"] == "erro" and fim["codigo"] == 422 and "fuste" in fim["mensagem"].lower()
    assert "Traceback" not in json.dumps(fim)
    # recorte fora da nuvem: poucos pontos, solo falha com mensagem clara
    cli.post("/api/recorte", json=dict(cx=500, cy=500, w=10, h=10, ang=0))
    fim = espera(cli, cli.post("/api/solo", json={}))
    assert fim["estado"] == "erro" and fim["codigo"] == 422 and "pontos" in fim["mensagem"].lower()


def test_bloqueio_duas_sessoes(nuvem, tmp_path):
    pasta = tmp_path / "p"
    a = TestClient(criar_app())
    abre(a, nuvem, pasta)
    assert (pasta / ".bloqueio").exists()
    b = TestClient(criar_app())
    r = b.post("/api/projeto/abrir", json=dict(pasta=str(pasta)))
    assert r.status_code == 409 and "outra sess" in r.json()["erro"].lower()
    # bloqueio de processo que morreu e ignorado
    a.app.state.estado.projeto.fechar()
    pasta2 = tmp_path / "p2"
    pasta2.mkdir()
    (pasta2 / ".bloqueio").write_text(json.dumps(dict(pid=2 ** 22 + 12345, token="velho")))
    c = TestClient(criar_app())
    abre(c, nuvem, pasta2)
    # reabrir o mesmo projeto na mesma sessao e permitido
    abre(c, nuvem, pasta2)


def test_servidor_responde_pagina():
    cli = TestClient(criar_app())
    r = cli.get("/")
    assert r.status_code == 200 and "MangueTLS" in r.text


def test_remedir_adicionar_desfazer(nuvem, tmp_path):
    cli = TestClient(criar_app())
    abre(cli, nuvem, tmp_path / "p")
    cli.post("/api/recorte", json=dict(cx=7.5, cy=8.0, w=15, h=16, ang=0))
    assert espera(cli, cli.post("/api/solo", json={}))["estado"] == "concluida"
    assert espera(cli, cli.post("/api/detectar", json={}))["estado"] == "concluida"
    arv = cli.get("/api/arvores").json()["arvores"]
    n0 = len(arv)
    # remedir numa altura escolhida
    for a in arv:
        r = cli.post(f"/api/arvores/{a['stem_id']}/remedir", json=dict(h=1.6))
        if r.status_code == 200:
            assert r.json()["arvore"]["dbh_height_m"] == pytest.approx(1.6)
            sid = a["stem_id"]
            break
    else:
        pytest.fail("nenhuma arvore pode ser remedida")
    # adicionar na posicao de uma arvore e por DAP manual
    r = cli.post("/api/arvores", json=dict(x=1.0, y=1.0, dbh_manual=12.0))
    assert r.status_code == 201 and r.json()["stem_id"] == n0 + 1
    assert cli.patch(f"/api/arvores/{n0 + 1}", json=dict(deleted=True)).status_code == 200
    # desfazer volta passo a passo: remocao, adicao, remedicao
    for _ in range(3):
        assert cli.post("/api/desfazer").status_code == 200
    atual = cli.get("/api/arvores").json()["arvores"]
    assert len(atual) == n0
    assert atual[sid - 1]["dbh_height_m"] == pytest.approx(arv[sid - 1]["dbh_height_m"])
    # a propria deteccao e um passo: desfazer a esvazia; depois disso nao ha mais o que desfazer
    assert cli.post("/api/desfazer").status_code == 200
    assert cli.get("/api/arvores").json()["n"] == 0
    assert cli.post("/api/desfazer").status_code == 200  # o recorte tambem e um passo (Tarefa 5)
    r = cli.post("/api/desfazer")
    assert r.status_code == 409 and "nada" in r.json()["erro"].lower()


def test_arquivos_da_tela_revalidam_sempre():
    from tls_mangue import __version__
    cli = TestClient(criar_app())
    for caminho in (f"/tela/{__version__}/", f"/tela/{__version__}/vista.js", f"/tela/{__version__}/vendor/three.module.js"):
        r = cli.get(caminho)
        assert r.status_code == 200, caminho
        assert r.headers["cache-control"] == "no-cache"
    assert "cache-control" not in cli.get("/api/inicio").headers


def test_raiz_redireciona_para_a_tela_versionada_sem_guardar_no_cache():
    from tls_mangue import __version__
    cli = TestClient(criar_app())
    r = cli.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == f"/tela/{__version__}/"
    assert r.headers["cache-control"] == "no-store"
    final = cli.get("/")  # segue o redirecionamento
    assert final.status_code == 200 and "app.js" in final.text


def test_tela_de_outra_versao_redireciona_para_a_atual():
    from tls_mangue import __version__
    cli = TestClient(criar_app())
    for velho, destino in (("/tela/0.0.0/app.js", f"/tela/{__version__}/app.js"), ("/tela/0.3.0/", f"/tela/{__version__}/"),
                           ("/tela/0.3.0", f"/tela/{__version__}/"), ("/tela/0.3.0/vendor/three.module.js", f"/tela/{__version__}/vendor/three.module.js")):
        r = cli.get(velho, follow_redirects=False)
        assert r.status_code in (302, 307) and r.headers["location"] == destino, velho
        assert r.headers["cache-control"] == "no-store"
    assert cli.get("/tela/0.0.0/app.js").status_code == 200  # segue ate o arquivo da versao atual


def test_regiao_so_recorte_nao_vaza_pontos_de_fora(nuvem, tmp_path):
    """Com recorte=1 a regiao e o retangulo visivel E (AND) o recorte: nenhum ponto fora da faixa, mesmo numa regiao enorme."""
    cli = TestClient(criar_app(tmp_path / "projetos"))
    abre(cli, nuvem, tmp_path / "proj")
    j = cli.post("/api/recorte", json=dict(cx=5.0, cy=5.0, w=4.0, h=4.0, ang=0.0))
    assert j.status_code == 200, j.text
    grande = dict(x0=-500, y0=-500, x1=500, y1=500, n=100000)
    cab_s, xyz_s, _ = le_binario(cli.get("/api/nuvem/regiao", params=grande).content)
    cab_r, xyz_r, _ = le_binario(cli.get("/api/nuvem/regiao", params=dict(grande, recorte=1)).content)
    assert cab_r["n"] > 0
    assert cab_r["total"] < cab_s["total"] and cab_r.get("so_recorte") is True
    assert xyz_r[:, 0].min() >= 3.0 - 1e-3 and xyz_r[:, 0].max() <= 7.0 + 1e-3
    assert xyz_r[:, 1].min() >= 3.0 - 1e-3 and xyz_r[:, 1].max() <= 7.0 + 1e-3


def test_main_imprime_e_abre_a_tela_versionada():
    from tls_mangue import __version__
    env = dict(os.environ, PYTHONPATH=str(RAIZ), PYTHONUNBUFFERED="1")
    proc = subprocess.Popen([sys.executable, "-m", "mangue_app", "--sem-navegador", "--porta", "0"],
                            cwd=str(RAIZ), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        linha = proc.stdout.readline()
        assert re.search(rf"http://127\.0\.0\.1:\d+/tela/{re.escape(__version__)}/", linha), linha
    finally:
        proc.terminate()
        proc.wait(10)
