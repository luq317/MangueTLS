"""Revisao das arvores (Tarefa 6): remedir, adicionar, remover, desfazer, reabrir, duas abas, zero fustes,
recorte que muda depois da deteccao e indicadores de qualidade. Nuvem sintetica (verifica o codigo, nao a ciencia)."""
import json
import re
import shutil
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from tls_mangue.synthetic import make_plot
from mangue_app.servidor import criar_app
from mangue_app.projeto import _grava_json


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


def abre(cli, **corpo):
    j = espera(cli, cli.post("/api/projeto/abrir", json=dict(voxel=0.02, **corpo)))
    assert j["estado"] == "concluida", j
    return j


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    """Projeto sintetico ja com recorte, solo e arvores detectadas (feito uma vez). Cada teste trabalha numa copia."""
    d = tmp_path_factory.mktemp("base")
    make_plot(seed=1, out_las=d / "sint.laz")
    app = criar_app(projetos=d / "projetos")
    cli = TestClient(app)
    abre(cli, nuvem=str(d / "sint.laz"), pasta=str(d / "proj"))
    sug = cli.get("/api/recorte/sugestao", params=dict(area_m2=225)).json()
    assert cli.post("/api/recorte", json=sug).status_code == 200
    assert espera(cli, cli.post("/api/solo", json={}))["estado"] == "concluida"
    assert espera(cli, cli.post("/api/detectar", json={}))["estado"] == "concluida"
    app.state.estado.fechar()
    (d / "proj" / ".bloqueio").unlink(missing_ok=True)
    return d / "proj"


@pytest.fixture
def cli(base, tmp_path):
    pasta = tmp_path / "proj"
    shutil.copytree(base, pasta)
    (pasta / ".bloqueio").unlink(missing_ok=True)
    app = criar_app(projetos=tmp_path / "projetos")
    c = TestClient(app)
    abre(c, pasta=str(pasta))
    c.pasta = pasta
    yield c
    app.state.estado.fechar()


def arvores(cli, **params):
    j = cli.get("/api/arvores", params=params).json()
    return j["arvores"]


def correcoes(cli):
    return json.loads((cli.pasta / "correcoes.json").read_text(encoding="utf-8"))


def test_remedir_altura_escolhida(cli):
    antes = {a["stem_id"]: a for a in arvores(cli)}
    # escolhe uma arvore com tronco medivel nas duas alturas
    ok = []
    for sid in list(antes)[:12]:
        r = cli.post(f"/api/arvores/{sid}/remedir", json=dict(h=1.0))
        if r.status_code == 200:
            ok.append((sid, r.json()))
    assert ok, "nenhuma arvore pode ser remedida a 1,0 m"
    for sid, r in ok:
        assert r["arvore"]["dbh_height_m"] == pytest.approx(1.0)
        assert r["arvore"]["origem"].endswith("remedido")
        assert r["medida"]["dbh"] == pytest.approx(r["arvore"]["dbh_cm"])
    # a medida nova e do mesmo tronco: na maioria das arvores, mesma ordem de grandeza do DAP original
    # (as sinteticas com raiz-escora alargam ate 2x a 1,0 m, e por isso o DAP e medido mais alto no motor)
    razoes = [r["arvore"]["dbh_cm"] / antes[sid]["dbh_cm"] for sid, r in ok]
    assert any(0.6 < q < 1.6 for q in razoes), razoes
    sid, r = next((sid, r) for sid, r in ok if 0.6 < r["arvore"]["dbh_cm"] / antes[sid]["dbh_cm"] < 1.6)
    # o historico guarda a altura escolhida
    reg = [c for c in correcoes(cli)["correcoes"] if c["acao"] == "remedir" and c["id"] == sid]
    assert reg and reg[-1]["h"] == pytest.approx(1.0)
    # altura sem tronco: mensagem clara em portugues
    r = cli.post(f"/api/arvores/{sid}/remedir", json=dict(h=9.5))
    assert r.status_code == 422
    assert "altura" in r.json()["erro"].lower() and "Traceback" not in r.json()["erro"]


def test_adicionar_remover_arvore(cli):
    ant = arvores(cli)
    n0 = len(ant)
    a = ant[0]
    # clicar na base de um tronco: o servidor mede o DAP ali
    r = cli.post("/api/arvores", json=dict(x=a["x"] + 0.03, y=a["y"] - 0.02, h=1.3))
    assert r.status_code == 201, r.text
    novo = r.json()
    assert novo["origem"] == "manual" and novo["stem_id"] == n0 + 1 and novo["dbh_cm"] > 0
    assert len(arvores(cli)) == n0 + 1
    # clique num lugar vazio sem DAP manual: recusa com mensagem; com DAP manual: aceita
    r = cli.post("/api/arvores", json=dict(x=a["x"] + 50, y=a["y"] + 50, h=1.3))
    assert r.status_code == 422 and "DAP" in r.json()["erro"]
    r = cli.post("/api/arvores", json=dict(x=a["x"] + 50, y=a["y"] + 50, h=1.3, dbh_manual=12.0))
    assert r.status_code == 201 and r.json()["dbh_cm"] == pytest.approx(12.0)
    # remover e restaurar
    sid = a["stem_id"]
    base_n = cli.get("/api/resumo").json()["todos (nao removidos)"]["n"]
    assert cli.patch(f"/api/arvores/{sid}", json=dict(deleted=True)).json()["deleted"] is True
    assert cli.get("/api/resumo").json()["todos (nao removidos)"]["n"] == base_n - 1
    assert cli.patch(f"/api/arvores/{sid}", json=dict(deleted=False)).json()["deleted"] is False
    assert cli.get("/api/resumo").json()["todos (nao removidos)"]["n"] == base_n


def test_marcar_varias_de_uma_vez(cli):
    ids = [a["stem_id"] for a in arvores(cli)[:5]]
    r = cli.patch("/api/arvores", json=dict(ids=ids, sp="Rh", cond="v"))
    assert r.status_code == 200 and r.json()["n"] == 5
    por_id = {a["stem_id"]: a for a in arvores(cli)}
    assert all(por_id[i]["sp"] == "Rh" and por_id[i]["cond"] == "v" for i in ids)
    # um passo de desfazer desfaz o lote inteiro
    assert cli.post("/api/desfazer").status_code == 200
    por_id = {a["stem_id"]: a for a in arvores(cli)}
    assert all(por_id[i]["sp"] == "?" and por_id[i]["cond"] == "?" for i in ids)
    assert cli.patch("/api/arvores", json=dict(ids=[999999], sp="Rh")).status_code == 404
    assert cli.patch("/api/arvores", json=dict(ids=[], sp="Rh")).status_code == 422


def test_desfazer_volta_um_passo(cli):
    a0 = arvores(cli)
    n0 = len(a0)
    crop0 = cli.get("/api/recorte/sugestao", params=dict(area_m2=225)).json()  # so para ter um recorte diferente adiante
    sid = a0[1]["stem_id"]
    cli.patch(f"/api/arvores/{sid}", json=dict(sp="Rh"))                                         # 1
    dbh0 = arvores(cli)[1]["dbh_cm"]
    rm = None
    for h in (1.0, 1.1, 1.5, 1.8):                                                              # 2
        rm = cli.post(f"/api/arvores/{sid}/remedir", json=dict(h=h))
        if rm.status_code == 200:
            break
    assert rm.status_code == 200
    cli.post("/api/arvores", json=dict(x=a0[2]["x"], y=a0[2]["y"], h=1.3))                      # 3
    cli.patch(f"/api/arvores/{a0[3]['stem_id']}", json=dict(deleted=True))                       # 4
    c_ant = cli.post("/api/recorte", json=dict(cx=crop0["cx"] + 1, cy=crop0["cy"], w=10, h=10, ang=0)).json()  # 5 (recorte)
    assert c_ant["w"] == 10
    # desfaz um passo por vez, em ordem inversa, ate nao ter mais nada (ilimitado)
    r = cli.post("/api/desfazer").json()
    assert r["recorte"]["w"] == pytest.approx(crop0["w"], abs=0.01) or r["recorte"]["w"] != 10   # recorte voltou
    assert r["desfeita"]["acao"] == "recorte"
    r = cli.post("/api/desfazer").json(); assert r["desfeita"]["acao"] == "deleted"
    assert arvores(cli)[3]["deleted"] is False
    r = cli.post("/api/desfazer").json(); assert r["desfeita"]["acao"] == "adicionar"
    assert len(arvores(cli)) == n0
    r = cli.post("/api/desfazer").json(); assert r["desfeita"]["acao"] == "remedir"
    assert arvores(cli)[1]["dbh_cm"] == pytest.approx(dbh0)
    r = cli.post("/api/desfazer").json(); assert r["desfeita"]["acao"] == "sp"
    assert arvores(cli)[1]["sp"] == "?"
    # a pilha continua: depois de tudo desfeito, a deteccao (passo anterior) tambem volta
    r = cli.post("/api/desfazer")
    assert r.status_code in (200, 409)
    # sem passos: 409 em portugues
    for _ in range(5):
        r = cli.post("/api/desfazer")
        if r.status_code == 409:
            break
    assert r.status_code == 409 and "desfazer" in r.json()["erro"].lower()
    # nao ha limite: 30 correcoes seguidas, 30 desfazeres
    ids = [a["stem_id"] for a in arvores(cli)]
    estado0 = {a["stem_id"]: (a["sp"], a["cond"]) for a in arvores(cli)}
    for k in range(30):
        cli.patch(f"/api/arvores/{ids[k % len(ids)]}", json=dict(sp=["Rh", "Av", "Lg"][k % 3], cond=["v", "m"][k % 2]))
    for _ in range(30):
        assert cli.post("/api/desfazer").status_code == 200
    assert {a["stem_id"]: (a["sp"], a["cond"]) for a in arvores(cli)} == estado0


def test_reabrir_mantem_correcoes(cli):
    a0 = arvores(cli)
    s1, s2, s3 = a0[0]["stem_id"], a0[1]["stem_id"], a0[2]["stem_id"]
    cli.patch(f"/api/arvores/{s1}", json=dict(sp="Rh", cond="v"), headers={"X-Usuario": "Ana"})
    cli.patch(f"/api/arvores/{s2}", json=dict(deleted=True))
    r = cli.post("/api/arvores", json=dict(x=a0[2]["x"], y=a0[2]["y"], h=1.3))
    assert r.status_code == 201
    crop = cli.post("/api/recorte", json=dict(cx=a0[2]["x"], cy=a0[2]["y"], w=12, h=11, ang=0)).json()
    antes = arvores(cli)
    # fecha (o navegador fechou) e reabre numa sessao nova do servidor
    cli.app.state.estado.fechar()
    cli2 = TestClient(criar_app())
    abre(cli2, pasta=str(cli.pasta))
    depois = arvores(cli2)
    assert len(depois) == len(antes)
    for a, b in zip(antes, depois):
        for k in ("stem_id", "sp", "cond", "deleted", "origem"):
            assert a[k] == b[k]
        assert a["dbh_cm"] == pytest.approx(b["dbh_cm"])
    rc = cli2.post("/api/recorte", json=dict(cx=crop["cx"], cy=crop["cy"], w=crop["w"], h=crop["h"], ang=0)).json()
    assert rc["area_m2"] == pytest.approx(12 * 11)
    est = correcoes(cli)
    assert est["recorte"]["w"] == pytest.approx(12)
    acoes = [c["acao"] for c in est["correcoes"]]
    assert {"sp", "cond", "deleted", "adicionar", "recorte"} <= set(acoes)
    # cada correcao tem data (ISO) e usuario (opcional)
    marcada = [c for c in est["correcoes"] if c["acao"] == "sp"][0]
    assert marcada["usuario"] == "Ana" and re.match(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}", marcada["data"])
    sem_nome = [c for c in est["correcoes"] if c["acao"] == "deleted"][0]
    assert not sem_nome.get("usuario") and sem_nome["data"]
    # a pilha de desfazer e da sessao: depois de reabrir, desfazer nao inventa passos antigos
    # (mas ainda da para corrigir e desfazer a correcao nova)
    cli2.patch(f"/api/arvores/{s3}", json=dict(sp="Lg"))
    assert cli2.post("/api/desfazer").status_code == 200
    cli2.app.state.estado.fechar()


def test_usuario_com_acento(cli):
    sid = arvores(cli)[0]["stem_id"]
    cli.patch(f"/api/arvores/{sid}", json=dict(sp="Av"), headers={"X-Usuario": "Jos%C3%A9 da Silva"})
    reg = [c for c in correcoes(cli)["correcoes"] if c["acao"] == "sp"][-1]
    assert reg["usuario"] == "José da Silva"


def test_duas_abas_nao_corrompe(cli, base, tmp_path):
    # 1) outro processo ou janela do servidor no mesmo projeto: recusado, sem tocar o arquivo
    antes = (cli.pasta / "correcoes.json").read_bytes()
    outro = TestClient(criar_app())
    r = outro.post("/api/projeto/abrir", json=dict(pasta=str(cli.pasta)))
    assert r.status_code == 409 and "outra sessao" in r.json()["erro"]
    assert (cli.pasta / "correcoes.json").read_bytes() == antes

    # 2) duas abas no mesmo servidor: a segunda, com a lista velha, e recusada com aviso; o arquivo continua valido
    ids = [a["stem_id"] for a in arvores(cli)]
    rev_a = cli.get("/api/arvores").json()["rev"]
    rev_b = rev_a                                                       # a aba B carregou a mesma lista
    r = cli.patch(f"/api/arvores/{ids[0]}", json=dict(sp="Rh"), headers={"X-Revisao": str(rev_a)})
    assert r.status_code == 200
    depois_a = (cli.pasta / "correcoes.json").read_bytes()
    r = cli.patch(f"/api/arvores/{ids[1]}", json=dict(sp="Av"), headers={"X-Revisao": str(rev_b)})
    assert r.status_code == 409 and "outra aba" in r.json()["erro"]
    assert (cli.pasta / "correcoes.json").read_bytes() == depois_a
    json.loads(depois_a.decode("utf-8"))
    por_id = {a["stem_id"]: a for a in arvores(cli)}
    assert por_id[ids[1]]["sp"] == "?"                                  # a escrita velha nao entrou
    # a aba B recarrega e consegue escrever
    rev_novo = cli.get("/api/arvores").json()["rev"]
    assert rev_novo != rev_b
    r = cli.patch(f"/api/arvores/{ids[1]}", json=dict(sp="Av"), headers={"X-Revisao": str(rev_novo)})
    assert r.status_code == 200
    # toda resposta informa a revisao atual no cabecalho
    assert cli.get("/api/arvores").headers["X-Revisao"]

    # 3) escritas simultaneas (varios fios): o JSON nunca fica invalido e todas entram
    erros = []

    def escreve(i):
        try:
            r = cli.patch(f"/api/arvores/{ids[i]}", json=dict(cond="v"))
            assert r.status_code == 200, r.text
        except Exception as e:  # noqa
            erros.append(e)

    fios = [threading.Thread(target=escreve, args=(i,)) for i in range(2, 10)]
    leitor_ok = []

    def le():
        for _ in range(200):
            try:
                json.loads((cli.pasta / "correcoes.json").read_text(encoding="utf-8"))
            except FileNotFoundError:
                pass
            except ValueError as e:  # JSON pela metade
                leitor_ok.append(e)

    fl = threading.Thread(target=le)
    fl.start()
    [f.start() for f in fios]; [f.join() for f in fios]; fl.join()
    assert not erros and not leitor_ok
    por_id = {a["stem_id"]: a for a in correcoes(cli)["arvores"]}
    assert all(por_id[ids[i]]["cond"] == "v" for i in range(2, 10))
    assert not list(cli.pasta.glob("*.tmp"))


def test_gravacao_atomica_com_fios(tmp_path):
    """_grava_json por varios fios ao mesmo tempo: arquivo sempre valido, sem restos temporarios."""
    alvo = tmp_path / "correcoes.json"
    _grava_json(alvo, dict(v=0))
    parar = threading.Event()
    ruins = []

    def le():
        while not parar.is_set():
            try:
                json.loads(alvo.read_text(encoding="utf-8"))
            except ValueError as e:
                ruins.append(e)

    def escreve(k):
        for i in range(60):
            _grava_json(alvo, dict(v=k * 1000 + i, lixo="x" * 20000))

    fl = threading.Thread(target=le); fl.start()
    fios = [threading.Thread(target=escreve, args=(k,)) for k in range(6)]
    [f.start() for f in fios]; [f.join() for f in fios]
    parar.set(); fl.join()
    assert not ruins
    assert "v" in json.loads(alvo.read_text(encoding="utf-8"))
    assert not list(tmp_path.glob("*.tmp"))


def test_zero_fustes_mensagem(tmp_path):
    """Nuvem sem nenhum tronco (chao plano): a deteccao devolve mensagem em portugues, nao erro de codigo."""
    rng = np.random.default_rng(0)
    n = 300_000
    xyz = np.column_stack([rng.uniform(0, 20, n), rng.uniform(0, 20, n), rng.normal(0, 0.004, n)])
    f = tmp_path / "plano.xyz"
    np.savetxt(f, xyz, fmt="%.3f")
    cli = TestClient(criar_app(projetos=tmp_path / "pr"))
    abre(cli, nuvem=str(f), pasta=str(tmp_path / "p"))
    assert cli.post("/api/recorte", json=dict(cx=10, cy=10, w=18, h=18, ang=0)).status_code == 200
    s = espera(cli, cli.post("/api/solo", json={}))
    assert s["estado"] == "concluida", s
    t = espera(cli, cli.post("/api/detectar", json={}))
    assert t["estado"] == "erro", t
    msg = t["mensagem"]
    assert "fuste" in msg.lower() and "recorte" in msg.lower()
    for ruim in ("Traceback", "RuntimeError", "Error", "File \""):
        assert ruim not in msg
    assert t["codigo"] == 422
    assert arvores(cli) == []
    # o projeto continua utilizavel e a tela pode desfazer a deteccao vazia sem erro
    assert cli.get("/api/resumo").status_code == 200


def test_trocar_recorte_avisa_arvores(cli):
    j = cli.get("/api/arvores").json()
    assert j["desatualizadas"] is False and j["n"] > 0
    a = j["arvores"][0]
    # trocar o recorte depois de detectar: o aviso vem na propria resposta e fica registrado
    r = cli.post("/api/recorte", json=dict(cx=a["x"], cy=a["y"], w=8, h=8, ang=0))
    assert r.status_code == 200
    rj = r.json()
    assert rj["arvores_desatualizadas"] is True
    assert "arvores" in rj["aviso_arvores"].lower().replace("á", "a").replace("ó", "o") or "árvores" in rj["aviso_arvores"]
    assert "reprocess" in rj["aviso_arvores"].lower() or "detect" in rj["aviso_arvores"].lower()
    j2 = cli.get("/api/arvores").json()
    assert j2["desatualizadas"] is True and j2["n"] == j["n"]            # as arvores antigas continuam visiveis
    assert correcoes(cli)["arvores_desatualizadas"] is True               # e o aviso sobrevive a reabrir
    # reprocessar (solo + deteccao) limpa o aviso
    assert espera(cli, cli.post("/api/solo", json={}))["estado"] == "concluida"
    assert espera(cli, cli.post("/api/detectar", json={}))["estado"] == "concluida"
    assert cli.get("/api/arvores").json()["desatualizadas"] is False
    # desfazer a deteccao e o recorte volta ao estado anterior (aviso incluido)
    assert cli.post("/api/desfazer").status_code == 200
    assert cli.get("/api/arvores").json()["desatualizadas"] is True
    assert cli.post("/api/desfazer").status_code == 200
    assert cli.get("/api/arvores").json()["desatualizadas"] is False
    # sem arvores ainda, trocar o recorte nao avisa nada


def test_indicadores_qualidade(cli):
    arv = arvores(cli)
    for a in arv:
        assert {"arc_deg", "circle_rmse_cm", "raiz"} <= set(a)
        assert a["arc_deg"] is None or 0 <= a["arc_deg"] <= 360
        assert isinstance(a["raiz"], bool)
    com_medida = [a for a in arv if a["arc_deg"] is not None and a["circle_rmse_cm"] is not None]
    assert len(com_medida) >= 10
    for chave, rev in (("arc_deg", False), ("circle_rmse_cm", True), ("quality", False)):
        ordem = "desc" if rev else "asc"
        v = [a[chave] for a in arvores(cli, ordenar=chave, ordem=ordem) if a[chave] is not None]
        assert v == sorted(v, reverse=rev), chave
    # colunas de rizoforo (clicaveis na tela) tambem ordenam, sem erro
    for chave in ("n_rizoforos", "rizoforo_vol_m3", "sugestao_especie"):
        for ordem in ("asc", "desc"):
            r = cli.get("/api/arvores", params=dict(ordenar=chave, ordem=ordem))
            assert r.status_code == 200, (chave, r.text)
            assert len(r.json()["arvores"]) == len(arv)
    # raiz: sinalizador primeiro quando se ordena por ele
    r = arvores(cli, ordenar="raiz", ordem="desc")
    flags = [a["raiz"] for a in r]
    assert flags == sorted(flags, reverse=True)
    # coluna desconhecida: mensagem clara
    bad = cli.get("/api/arvores", params=dict(ordenar="foo"))
    assert bad.status_code == 422 and "ordenar" in bad.json()["erro"].lower()
    # remedir muda os indicadores da arvore
    sid = com_medida[0]["stem_id"]
    for h in (1.0, 1.5, 1.8):
        r = cli.post(f"/api/arvores/{sid}/remedir", json=dict(h=h))
        if r.status_code == 200:
            nova = r.json()["arvore"]
            assert nova["arc_deg"] >= 90 and nova["circle_rmse_cm"] >= 0 and nova["raiz"] is False
            break


# ---------- tronco inclinado (pacote 2) ----------
def _sessao_inclinada(lean=30, **kw):
    from mangue_app.sessao import Sessao
    from tls_mangue.stems import detect_stems
    from tests.test_inclinado import _tronco
    s = Sessao()
    for k, v in kw.items():
        setattr(s.p, k, v)
    s.xyz_n = _tronco(lean)
    st, _ = detect_stems(s.xyz_n, s.p)
    assert len(st) == 1
    d = dict(st[0]); d.update(stem_id=1, sp="?", cond="?", deleted=False, origem="auto")
    s.stems = [d]
    return s


def test_remedir_inclinado():
    s = _sessao_inclinada(30)
    assert s.stems[0]["lean_deg"] >= 10
    r = s.remedir(1, 1.3)
    assert r is not None
    assert abs(r["dbh"] - 30.0) <= 1.5, r
    assert abs(s.stems[0]["dbh_cm"] - 30.0) <= 1.5
    assert "TILT_CORRECTED" in s.stems[0]["flags"].split(";")
    # o motor horizontal daria ~34,6 cm (30/cos 30): a correcao tem de ser claramente menor
    assert s.stems[0]["dbh_cm"] < 32.5
    r2 = s.remedir(1, 1.6)
    assert r2 is not None and abs(r2["dbh"] - 30.0) <= 1.5


def test_tabela_traz_eixo():
    s = _sessao_inclinada(30)
    t = s.tabela()
    for c in ("lean_deg", "lean_az_deg", "axis_dx", "axis_dy", "axis_dz"):
        assert c in t.columns
    assert t["axis_dz"].iloc[0] > 0


def test_restaura_sem_campos_novos():
    s = _sessao_inclinada(0)
    est = s.estado()
    for a in est["arvores"]:
        for k in ("axis_dx", "axis_dy", "axis_dz", "lean_az_deg", "lean_deg"):
            a.pop(k, None)
    from mangue_app.sessao import Sessao
    s2 = Sessao()
    s2.restaurar(json.loads(json.dumps(est)))
    t = s2.tabela()
    assert len(t) == 1
    assert pd.isna(t["axis_dz"].iloc[0])  # ausente: o desenho trata como vertical
    s2.xyz_n = s.xyz_n
    assert s2.remedir(1, 1.3) is not None


def test_remedir_inclinado_50_duas_vezes():
    s = _sessao_inclinada(50, max_lean_deg=60.0, tilt_link_max_deg=60.0)
    assert s.stems[0]["lean_deg"] >= 45
    r1 = s.remedir(1, 1.3)
    assert r1 is not None and abs(r1["dbh"] - 30.0) <= 1.5
    r2 = s.remedir(1, 1.3)
    assert r2 is not None and abs(r2["dbh"] - r1["dbh"]) <= 0.5


# ---------------------------------------------------------------- varios fustes por arvore

def test_fustes_tem_arvore_id_apos_detectar(cli):
    a = arvores(cli)
    assert all(isinstance(x["arvore_id"], int) and x["arvore_id"] >= 1 for x in a)
    r = cli.get("/api/resumo").json()
    assert r["n_fustes"] == len(a) and 1 <= r["n_arvores_ids"] <= len(a)
    assert r["texto_arvores"] == f'{r["n_arvores_ids"]} árvores ({len(a)} fustes)'


def test_juntar_e_separar_com_desfazer(cli):
    a = arvores(cli)
    por = {x["stem_id"]: x["arvore_id"] for x in a}
    s1, s2, s3 = [x["stem_id"] for x in a[:3]]
    menor = min(por[s1], por[s2])
    r = cli.post("/api/juntar", json=dict(ids=[s1, s2]))
    assert r.status_code == 200, r.text
    novo = {x["stem_id"]: x["arvore_id"] for x in r.json()["arvores"]}
    assert novo[s1] == novo[s2] == menor
    assert cli.post("/api/desfazer").status_code == 200
    assert {x["stem_id"]: x["arvore_id"] for x in arvores(cli)} == por
    # separar: id novo = max+1
    r = cli.post("/api/separar", json=dict(id=s3))
    assert r.status_code == 200, r.text
    novo = {x["stem_id"]: x["arvore_id"] for x in r.json()["arvores"]}
    assert novo[s3] == max(por.values()) + 1
    assert cli.post("/api/desfazer").status_code == 200
    assert {x["stem_id"]: x["arvore_id"] for x in arvores(cli)} == por
    assert [c["acao"] for c in correcoes(cli)["correcoes"]].count("juntar") == 0  # desfeito sai do historico


def test_juntar_separar_erros(cli):
    s1 = arvores(cli)[0]["stem_id"]
    assert cli.post("/api/juntar", json=dict(ids=[s1])).status_code == 422
    assert cli.post("/api/juntar", json=dict(ids=[s1, 999999])).status_code == 404
    assert cli.post("/api/separar", json=dict(id=999999)).status_code == 404


def test_restaurar_sem_arvore_id_recalcula(cli):
    s = cli.app.state.estado.exige_projeto().sessao
    est = s.estado()
    for a in est["arvores"]:
        a.pop("arvore_id", None)
    s.restaurar(est)
    assert all(isinstance(x.get("arvore_id"), int) for x in s.stems)
    # arvore adicionada na mao (sem id) ganha id novo em vez de quebrar
    s.stems[0]["arvore_id"] = None
    t = s.tabela()
    assert t["arvore_id"].notna().all()
    assert len(s.tabela_arvores()) == t["arvore_id"].nunique()


def test_marcas_de_confianca_na_revisao(cli):
    """Colunas confianca, chao_medido e altura_estimada saem das marcas (flags) de cada fuste."""
    s = cli.app.state.estado.projeto.sessao
    assert len(s.stems) >= 3
    s.stems[0]["flags"] = ""
    s.stems[1]["flags"] = "LOW_DENSITY;REVIEW"
    s.stems[2]["flags"] = "GROUND_UNMEASURED;REVIEW;HEIGHT_ESTIMATED"
    for st in s.stems[3:]:
        st["flags"] = "TILT_CORRECTED"
    a = {x["stem_id"]: x for x in arvores(cli)}
    i0, i1, i2 = (s.stems[k]["stem_id"] for k in range(3))
    assert (a[i0]["confianca"], a[i0]["chao_medido"], a[i0]["altura_estimada"]) == ("normal", "sim", "nao")
    assert a[i1]["confianca"] == "baixa" and a[i1]["chao_medido"] == "sim"
    assert (a[i2]["confianca"], a[i2]["chao_medido"], a[i2]["altura_estimada"]) == ("baixa", "nao", "sim")
    for st in s.stems[3:]:
        assert a[st["stem_id"]]["confianca"] == "normal"  # inclinacao corrigida sozinha nao baixa a confianca


def _sessao_cilindro(x0=3.0, y0=2.0, alt=6.0, r=0.05):
    """Sessao sem arquivo: so um tronco vertical (cilindro) sobre chao plano, para testar a adicao manual."""
    from mangue_app.sessao import Sessao
    rng = np.random.default_rng(0)
    n = 40000
    z = rng.uniform(0.0, alt, n)
    th = rng.uniform(0, 2 * np.pi, n)
    P = np.column_stack([x0 + r * np.cos(th), y0 + r * np.sin(th), z])
    s = Sessao()
    s.xyz_n = P
    s.dtm = lambda x, y: np.zeros(np.shape(x))
    s.chao = None
    return s


def test_adicionar_manual_arvore_vertical_mede_altura():
    """A arvore adicionada na mao nao herda inclinacao falsa do clique: altura de um tronco vertical de 6 m fecha em 0,3 m."""
    s = _sessao_cilindro()
    novo = s.adicionar(3.0, 2.0, h=1.3)
    assert novo is not None and novo["dbh_cm"] == pytest.approx(10.0, abs=1.0)
    assert novo["height_m"] == pytest.approx(6.0, abs=0.3)


def test_tabela_marcas_ascii():
    """Valores sim/nao sem acento nos CSVs (abrem certo no Excel do Windows)."""
    s = _sessao_cilindro()
    s.adicionar(3.0, 2.0, h=1.3)
    s.stems[0]["flags"] = "GROUND_UNMEASURED;REVIEW"
    t = s.tabela()
    assert t["chao_medido"].iloc[0] == "nao" and t["altura_estimada"].iloc[0] == "nao"
    for arq in (t, s.tabela_arvores()):
        for col in arq.columns:
            assert str(col).isascii()
        for v in arq.select_dtypes(include=["object", "str"]).to_numpy().ravel():
            assert str(v).isascii(), v


# ---------------------------------------------------------------- Pacote 4: raizes e classes na sessao

COLS_RAIZ = ["n_rizoforos", "n_rizoforos_05m", "rizoforo_diam_med_cm", "rizoforo_diam_max_cm", "rizoforo_alt_max_m", "rizoforo_vol_m3"]


def _sess(cli):
    return cli.app.state.estado.exige_projeto().sessao


def _com_raiz(s):
    return [x for x in s.stems if x.get("_rizoforos")]


def test_deteccao_grava_rizoforos_e_tabela_tem_colunas(cli):
    s = _sess(cli)
    assert all("_rizoforos" in x for x in s.stems)
    assert _com_raiz(s), "a parcela sintetica tem rizoforos"
    t = s.tabela()
    assert set(COLS_RAIZ) <= set(t.columns) and "sugestao_especie" in t.columns
    assert t["n_rizoforos"].sum() == sum(len(x["_rizoforos"]) for x in s.stems)
    assert (t["sugestao_especie"] == "").all() or set(t["sugestao_especie"]) <= {"", "Rh?"}
    r = cli.get("/api/arvores").json()["arvores"]
    assert set(COLS_RAIZ) <= set(r[0]) and "_rizoforos" not in r[0]


def test_sugestao_rh_so_com_especie_desconhecida_e_3_rizoforos(cli):
    s = _sess(cli)
    a, b = s.stems[0], s.stems[1]
    g = {"z": [0.5, 1.0], "x": [0.0, 0.0], "y": [0.0, 0.0], "r": [0.03, 0.03]}
    a["_rizoforos"] = [dict(diam_cm=6.0, compr_m=0.5, alt_max_m=1.0, vol_m3=0.001, no_nivel_05=True, geom=g)] * 3
    a["n_rizoforos"] = 3
    a["sp"] = "?"
    b["_rizoforos"] = a["_rizoforos"]; b["n_rizoforos"] = 3; b["sp"] = "Av"; b["arvore_id"] = 99999
    t = s.tabela().set_index("stem_id")
    assert t.loc[a["stem_id"], "sugestao_especie"] == "Rh?"
    assert t.loc[b["stem_id"], "sugestao_especie"] == ""


def test_sugestao_rh_desligada_com_limiar_zero(cli):
    s = _sess(cli)
    a = s.stems[0]
    g = {"z": [0.5, 1.0], "x": [0.0, 0.0], "y": [0.0, 0.0], "r": [0.03, 0.03]}
    a["_rizoforos"] = [dict(diam_cm=6.0, compr_m=0.5, alt_max_m=1.0, vol_m3=0.001, no_nivel_05=True, geom=g)] * 5
    a["n_rizoforos"] = 5; a["sp"] = "?"
    assert (s.tabela().set_index("stem_id").loc[a["stem_id"], "sugestao_especie"]) == "Rh?"
    s.p.root_suggest_min = 0
    assert (s.tabela()["sugestao_especie"] == "").all()


def test_raizes_para_tela_e_rota(cli):
    s = _sess(cli)
    lst = s.raizes_para_tela()
    assert len(lst) == sum(len(x["_rizoforos"]) for x in s.stems)
    assert set(lst[0]) >= {"stem_id", "arvore_id", "geom"} and set(lst[0]["geom"]) == {"z", "x", "y", "r"}
    j = cli.get("/api/raizes").json()
    assert len(j["raizes"]) == len(lst) and j["exploratorio"] is True


def test_estado_sem_rizoforos_reabre_e_rota_vazia(cli):
    s = _sess(cli)
    est = s.estado()
    for a in est["arvores"]:
        for k in ["_rizoforos"] + COLS_RAIZ:
            a.pop(k, None)
    s.restaurar(json.loads(json.dumps(est)))
    assert s.raizes_para_tela() == []
    t = s.tabela()
    assert (t[COLS_RAIZ] == 0).all().all() and (t["sugestao_especie"] == "").all()
    assert cli.get("/api/raizes").json()["raizes"] == []
    assert len(s.tabela_raizes()) == len(s.tabela_arvores())
    assert s.tabela_raizes()["n_rizoforos"].sum() == 0


def test_desloca_estado_move_geometria_dos_rizoforos(cli):
    from mangue_app.sessao import desloca_estado
    s = _sess(cli)
    est = json.loads(json.dumps(s.estado()))
    d = desloca_estado(est, 10.0, -5.0)
    for a0, a1 in zip(est["arvores"], d["arvores"]):
        for r0, r1 in zip(a0.get("_rizoforos") or [], a1.get("_rizoforos") or []):
            assert r1["geom"]["x"] == pytest.approx([v + 10.0 for v in r0["geom"]["x"]])
            assert r1["geom"]["y"] == pytest.approx([v - 5.0 for v in r0["geom"]["y"]])
            assert r1["geom"]["z"] == r0["geom"]["z"]
    assert any(a.get("_rizoforos") for a in est["arvores"])


def test_adicionada_a_mao_tem_zero_rizoforos(cli):
    ant = arvores(cli)
    a = ant[0]
    r = cli.post("/api/arvores", json=dict(x=a["x"] + 50, y=a["y"] + 50, h=1.3, dbh_manual=12.0))
    assert r.status_code == 201
    s = _sess(cli)
    t = s.tabela()
    novo = t[t.origem == "manual"].iloc[0]
    assert novo["n_rizoforos"] == 0 and novo["rizoforo_vol_m3"] == 0
    assert len(s.raizes_para_tela()) == sum(len(x.get("_rizoforos") or []) for x in s.stems)
    assert len(s.tabela_raizes()) == len(s.tabela_arvores())


def test_juntar_soma_rizoforos_na_arvore(cli):
    s = _sess(cli)
    a, b = (_com_raiz(s) + [x for x in s.stems if not x.get("_rizoforos")])[:2]
    assert a["stem_id"] != b["stem_id"]
    antes = s.tabela_raizes().set_index("arvore_id")["n_rizoforos"].sum()
    assert cli.post("/api/juntar", json=dict(ids=[a["stem_id"], b["stem_id"]])).status_code == 200
    t = s.tabela_raizes()
    linha = t[t.arvore_id == s.stems[a["stem_id"] - 1]["arvore_id"]].iloc[0]
    mesmos = [x for x in s.stems if x["arvore_id"] == s.stems[a["stem_id"] - 1]["arvore_id"]]
    assert linha["n_fustes"] == len(mesmos) >= 2
    assert linha["n_rizoforos"] == sum(len(x["_rizoforos"]) for x in mesmos) >= len(a["_rizoforos"]) + len(b["_rizoforos"])
    assert t["n_rizoforos"].sum() == antes
    assert (t["exploratorio"] == "sim").all()
    for col in t.columns:
        assert str(col).isascii()
    for v in t.select_dtypes(include=["object", "str"]).to_numpy().ravel():
        assert str(v).isascii(), v


def test_classificar_contagem_soma_total_e_invalida(cli):
    s = _sess(cli)
    assert s.classe is None and s.xyz_n is None  # projeto reaberto: o solo e refeito dentro da tarefa
    j = espera(cli, cli.post("/api/classificar", json={}))
    assert j["estado"] == "concluida", j
    c = j["resultado"]["contagem"]
    assert set(c) == {"solo", "tronco", "raiz", "outro"}
    assert sum(c.values()) == len(s.xyz_n) == j["resultado"]["total"]
    assert c["tronco"] > 0 and c["solo"] > 0
    assert s.classe is not None and s.classe.dtype == np.uint8 and len(s.classe) == len(s.xyz_n)
    # remedir muda as arvores: classe invalidada
    sid = next(a["stem_id"] for a in arvores(cli) if cli.post(f"/api/arvores/{a['stem_id']}/remedir", json=dict(h=1.0)).status_code == 200)
    assert s.classe is None
    s.classificar()
    assert s.classe is not None
    cli.post("/api/desfazer", json={})
    assert s.classe is None
    s.classificar()
    a = arvores(cli)[0]
    assert cli.post("/api/recorte", json=dict(cx=a["x"], cy=a["y"], w=10.0, h=10.0, ang=0.0)).status_code == 200
    assert s.classe is None


def test_classificar_sem_solo_recusa(cli):
    s = _sess(cli)
    s.solo_pendente = False
    s.xyz_n = None
    r = cli.post("/api/classificar", json={})
    assert r.status_code == 409


def test_classes_amostra_binario(cli):
    espera(cli, cli.post("/api/classificar", json={}))
    r = cli.get("/api/classes_amostra", params=dict(n=5000))
    assert r.status_code == 200
    i = r.content.index(b"\n")
    cab = json.loads(r.content[:i])
    assert cab["modo"] == "classe" and cab["n"] <= 5000
    valor = np.frombuffer(r.content[i + 1 + cab["n"] * 12:], np.uint8)
    assert len(valor) == cab["n"] and set(np.unique(valor)) <= {1, 2, 3, 4}


# ---------------------------------------------------------------- fix round 1

def test_sugestao_ignora_fusto_removido(cli):
    s = _sess(cli)
    a, b = s.stems[0], s.stems[1]
    g = {"z": [0.5, 1.0], "x": [0.0, 0.0], "y": [0.0, 0.0], "r": [0.03, 0.03]}
    um = dict(diam_cm=6.0, compr_m=0.5, alt_max_m=1.0, vol_m3=0.001, no_nivel_05=True, geom=g)
    for x in (a, b):
        x["_rizoforos"] = [um, um]; x["n_rizoforos"] = 2; x["sp"] = "?"; x["deleted"] = False
    b["arvore_id"] = a["arvore_id"]
    t = s.tabela().set_index("stem_id")
    assert t.loc[a["stem_id"], "sugestao_especie"] == "Rh?"
    b["deleted"] = True
    t = s.tabela().set_index("stem_id")
    assert t.loc[a["stem_id"], "sugestao_especie"] == ""
    assert s.tabela_raizes().set_index("arvore_id").loc[a["arvore_id"], "sugestao_especie"] == ""


def test_classe_sobrevive_a_especie_e_cai_em_geometria(cli):
    s = _sess(cli)
    s.classificar()
    assert s.classe is not None
    sid = arvores(cli)[0]["stem_id"]
    assert cli.patch(f"/api/arvores/{sid}", json=dict(sp="Av")).status_code == 200
    assert s.classe is not None
    assert cli.patch(f"/api/arvores/{sid}", json=dict(deleted=True)).status_code == 200
    assert s.classe is None
    s.classificar()
    assert cli.patch(f"/api/arvores/{sid}", json=dict(deleted=False)).status_code == 200
    assert s.classe is None
    s.classificar()
    ok = next(a["stem_id"] for a in arvores(cli) if cli.post(f"/api/arvores/{a['stem_id']}/remedir", json=dict(h=1.0)).status_code == 200)
    assert s.classe is None
