"""Exportacao (relatorio PDF/HTML, CSV por arvore, resumo e LAZ com tree_id e classe), seletor de arquivos, projetos e mimetypes.
Nuvem sintetica (so verifica o codigo, nao a ciencia)."""
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from tls_mangue.synthetic import make_plot
from mangue_app.servidor import criar_app


def espera(cli, resp, limite=300):
    assert resp.status_code == 202, resp.text
    tid = resp.json()["tarefa"]
    t0 = time.time()
    while time.time() - t0 < limite:
        j = cli.get(f"/api/tarefa/{tid}").json()
        if j["estado"] in ("concluida", "erro"):
            return j
        time.sleep(0.05)
    raise AssertionError("tarefa nao terminou")


@pytest.fixture(scope="module")
def projeto(tmp_path_factory):
    """Projeto sintetico com solo e deteccao feitos, numa pasta com espaco e acento."""
    d = tmp_path_factory.mktemp("exp") / "Parcela são João"
    d.mkdir()
    make_plot(seed=1, out_las=d / "sint.laz")
    cli = TestClient(criar_app(projetos=d / "projetos"))
    pasta = d / "proj ação"
    j = espera(cli, cli.post("/api/projeto/abrir", json=dict(nuvem=str(d / "sint.laz"), pasta=str(pasta), voxel=0.02)))
    assert j["estado"] == "concluida", j
    assert espera(cli, cli.post("/api/solo", json={}))["estado"] == "concluida"
    j = espera(cli, cli.post("/api/detectar", json={}))
    assert j["estado"] == "concluida", j
    return cli, pasta, d


def test_exportar_gera_quatro_arquivos(projeto):
    import laspy
    cli, pasta, _ = projeto
    j = espera(cli, cli.post("/api/exportar", json={}))
    assert j["estado"] == "concluida", j
    res = j["resultado"]
    saida = Path(res["pasta"])
    assert saida.parent == pasta and saida.is_dir()
    arq = {k: Path(v) for k, v in res["arquivos"].items()}
    assert set(arq) >= {"relatorio_pdf", "relatorio_html", "arvores_csv", "resumo_csv", "laz"}
    for k in ("relatorio_pdf", "relatorio_html", "arvores_csv", "resumo_csv", "laz"):
        assert arq[k].exists() and arq[k].stat().st_size > 0, k
    assert arq["relatorio_pdf"].read_bytes()[:5] == b"%PDF-" and arq["relatorio_pdf"].stat().st_size > 50_000
    assert arq["arvores_csv"].name == "arvores_corrigidas.csv"
    csv = pd.read_csv(arq["arvores_csv"])
    assert len(csv) == res["n_arvores"] > 0 and {"stem_id", "dbh_cm", "height_m", "sp", "cond"} <= set(csv.columns)
    assert not csv.deleted.astype(bool).any()
    resumo = pd.read_csv(arq["resumo_csv"], index_col=0)
    assert resumo.shape[0] == 3
    html = arq["relatorio_html"].read_text(encoding="utf-8")
    assert "<html" in html and "DAP" in html
    las = laspy.read(str(arq["laz"]))
    assert len(las.points) > 1000
    ids = np.asarray(las.tree_id)
    assert (ids > 0).sum() > 100 and set(np.unique(ids[ids > 0])) <= set(csv.stem_id)
    assert hasattr(las, "classification") and set(np.unique(np.asarray(las.classification))) <= {1, 2, 3, 4}
    assert (np.asarray(las.classification) == 3).sum() > 100
    assert not res.get("aviso_comparacao")
    # a rota de arquivos servidos nao e necessaria: o caminho vai na resposta (pasta com espaco e acento)
    assert " " in str(saida) and "ç" in str(saida)


def test_exportar_exclui_removidas(projeto):
    cli, pasta, _ = projeto
    assert cli.patch("/api/arvores/1", json=dict(deleted=True)).status_code == 200
    try:
        j = espera(cli, cli.post("/api/exportar", json={}))
        assert j["estado"] == "concluida", j
        csv = pd.read_csv(Path(j["resultado"]["arquivos"]["arvores_csv"]))
        assert 1 not in set(csv.stem_id)
    finally:
        cli.patch("/api/arvores/1", json=dict(deleted=False))


def test_exportar_com_planilha_traz_comparacao(projeto, tmp_path):
    cli, pasta, _ = projeto
    arv = cli.get("/api/arvores").json()["arvores"]
    campo = pd.DataFrame(dict(dap=[a["dbh_cm"] * 1.05 for a in arv], altura=[a["height_m"] for a in arv], cond=["v"] * len(arv)))
    plan = tmp_path / "campo ação.csv"
    campo.to_csv(plan, index=False)
    j = espera(cli, cli.post("/api/exportar", json=dict(planilha=str(plan))))
    assert j["estado"] == "concluida", j
    saida = Path(j["resultado"]["pasta"])
    comp = pd.read_csv(saida / "comparacao_campo.csv")
    assert {"metrica", "campo", "app"} <= set(comp.columns) and len(comp) >= 4
    assert "Comparação" in Path(j["resultado"]["arquivos"]["relatorio_html"]).read_text(encoding="utf-8")
    assert j["resultado"]["comparacao"]


def test_exportar_planilha_inexistente_ou_ruim(projeto, tmp_path):
    cli, *_ = projeto
    j = espera(cli, cli.post("/api/exportar", json=dict(planilha=str(tmp_path / "nao_existe.xlsx"))))
    assert j["estado"] == "erro" and "planilha" in j["mensagem"].lower()
    ruim = tmp_path / "ruim.csv"
    ruim.write_text("a,b\n1,2\n", encoding="utf-8")
    j = espera(cli, cli.post("/api/exportar", json=dict(planilha=str(ruim))))
    assert j["estado"] == "erro" and "dap" in j["mensagem"].lower()


def test_exportar_zero_arvores(tmp_path):
    cli = TestClient(criar_app(projetos=tmp_path / "p"))
    r = cli.post("/api/exportar", json={})
    assert r.status_code == 409 and "projeto" in r.json()["erro"].lower()
    make_plot(seed=1, out_las=tmp_path / "s.laz")
    assert espera(cli, cli.post("/api/projeto/abrir", json=dict(nuvem=str(tmp_path / "s.laz"), pasta=str(tmp_path / "pj"))))["estado"] == "concluida"
    r = cli.post("/api/exportar", json={})
    assert r.status_code == 409
    msg = r.json()["erro"]
    assert "arvore" in msg.lower() and "passo 5" in msg and "Traceback" not in msg
    assert not (tmp_path / "pj" / "exportacao").exists()


# ---------------------------------------------------------------- seletor de arquivos e projetos

def test_arquivos_lista_pasta(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "Dados ação" / "sub").mkdir(parents=True)
    for n in ("a.e57", "b.LAZ", "c.las", "d.xyz", "e.pts", "f.csv", "g.txt", "h.pdf", "i.png"):
        (home / "Dados ação" / n).write_bytes(b"x")
    monkeypatch.setenv("MANGUE_RAIZ_ARQUIVOS", str(home))
    cli = TestClient(criar_app(projetos=home / "p"))
    j = cli.get("/api/arquivos", params=dict(pasta=str(home / "Dados ação"))).json()
    assert [p["nome"] for p in j["pastas"]] == ["sub"]
    assert sorted(a["nome"] for a in j["arquivos"]) == ["a.e57", "b.LAZ", "c.las", "d.xyz", "e.pts", "f.csv"]
    assert all(a["tamanho"] == 1 for a in j["arquivos"])
    assert Path(j["pasta"]) == (home / "Dados ação").resolve() and Path(j["acima"]) == home.resolve()
    # sem pasta: comeca na raiz do usuario
    assert Path(cli.get("/api/arquivos").json()["pasta"]) == home.resolve()


def test_arquivos_restrito_ao_usuario(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "dados").mkdir(parents=True)
    (tmp_path / "fora").mkdir()
    (tmp_path / "fora" / "x.e57").write_bytes(b"x")
    monkeypatch.setenv("MANGUE_RAIZ_ARQUIVOS", str(home))
    cli = TestClient(criar_app(projetos=home / "p"))
    for pedido in (str(tmp_path / "fora"), str(home / "dados" / ".." / ".." / "fora"), "/", "../fora"):
        r = cli.get("/api/arquivos", params=dict(pasta=pedido))
        assert r.status_code == 403, (pedido, r.text)
        assert "usuario" in r.json()["erro"].lower() or "pasta" in r.json()["erro"].lower()
    assert cli.get("/api/arquivos", params=dict(pasta=str(home / "nao_existe"))).status_code == 404
    # na raiz do usuario nao ha "acima"
    assert cli.get("/api/arquivos", params=dict(pasta=str(home))).json()["acima"] is None
    # link simbolico que aponta para fora nao e seguido
    try:
        (home / "dados" / "atalho").symlink_to(tmp_path / "fora", target_is_directory=True)
    except OSError:
        return
    assert cli.get("/api/arquivos", params=dict(pasta=str(home / "dados" / "atalho"))).status_code == 403
    nomes = [p["nome"] for p in cli.get("/api/arquivos", params=dict(pasta=str(home / "dados"))).json()["pastas"]]
    assert "atalho" not in nomes


def test_projetos_lista_recentes(projeto, tmp_path):
    cli, pasta, d = projeto
    cli2 = TestClient(criar_app(projetos=pasta.parent))
    j = cli2.get("/api/projetos").json()
    achado = [p for p in j["projetos"] if Path(p["pasta"]) == pasta]
    assert achado and achado[0]["nuvem"].endswith("sint.laz") and achado[0]["n_arvores"] > 0 and achado[0]["nome"] == pasta.name
    assert cli2.get("/api/projetos").json()["pasta"] == str(pasta.parent)
    vazio = TestClient(criar_app(projetos=tmp_path / "vazio")).get("/api/projetos").json()
    assert vazio["projetos"] == []


# ---------------------------------------------------------------- mimetypes

def test_mimetypes_fixos(monkeypatch):
    import mimetypes
    # simula o registro do Windows devolvendo text/plain para .js, .mjs e .css
    for ext in (".js", ".mjs", ".css"):
        mimetypes.add_type("text/plain", ext)
    assert mimetypes.guess_type("x.js")[0] == "text/plain"
    from tls_mangue import __version__
    cli = TestClient(criar_app())
    for url, tipo in (("/app.js", "text/javascript"), ("/vista.js", "text/javascript"), ("/vendor/three.module.js", "text/javascript"),
                      ("/estilos.css", "text/css")):
        url = f"/tela/{__version__}{url}"
        r = cli.get(url, follow_redirects=False)
        assert r.status_code == 200, url
        assert r.headers["content-type"].split(";")[0] == tipo, (url, r.headers["content-type"])
    assert mimetypes.guess_type("x.mjs")[0] == "text/javascript"


def test_exportacao_serve_arquivos_so_da_pasta(projeto):
    cli, pasta, _ = projeto
    j = espera(cli, cli.post("/api/exportar", json={}))
    assert j["estado"] == "concluida", j
    nome = Path(j["resultado"]["arquivos"]["relatorio_html"]).name
    r = cli.get(f"/api/exportacao/{nome}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    pdf = Path(j["resultado"]["arquivos"]["relatorio_pdf"]).name
    r = cli.get(f"/api/exportacao/{pdf}")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:5] == b"%PDF-"
    fig = sorted((Path(j["resultado"]["pasta"]) / "figuras").glob("*.png"))[0].name
    assert cli.get(f"/api/exportacao/figuras/{fig}").status_code == 200  # o HTML usa este caminho relativo
    # nada fora da pasta de exportacao
    for ruim in ("../parametros.json", "..%2Fparametros.json", "%2e%2e/correcoes.json", "nao_existe.pdf"):
        assert cli.get(f"/api/exportacao/{ruim}").status_code == 404, ruim


def test_exportar_planilha_por_arvore(projeto):
    cli, pasta, d = projeto
    j = espera(cli, cli.post("/api/exportar", json={}))
    assert j["estado"] == "concluida", j
    exp = pasta / "exportacao"
    fustes = pd.read_csv(exp / "arvores_corrigidas.csv")
    arv = pd.read_csv(exp / "arvores_por_arvore.csv")
    assert "arvore_id" in fustes.columns
    assert list(arv.columns)[:11] == ["arvore_id", "x", "y", "x_utm", "y_utm", "n_fustes", "dbhs_cm", "dbh_eq_cm", "basal_area_m2", "height_m", "flags"]
    assert len(arv) == fustes["arvore_id"].nunique() and arv["n_fustes"].sum() == len(fustes)
    for f in ("arvores_corrigidas.csv", "arvores_por_arvore.csv"):  # ASCII puro: abre certo no Excel do Windows
        (exp / f).read_bytes().decode("ascii")


def test_exportar_colunas_de_confianca(projeto):
    cli, pasta, d = projeto
    s = cli.app.state.estado.projeto.sessao
    s.stems[0]["flags"] = "LOW_DENSITY;REVIEW"
    s.stems[1]["flags"] = "GROUND_UNMEASURED;REVIEW;HEIGHT_ESTIMATED"
    j = espera(cli, cli.post("/api/exportar", json={}))
    assert j["estado"] == "concluida", j
    fustes = pd.read_csv(pasta / "exportacao" / "arvores_corrigidas.csv").set_index("stem_id")
    for c in ("confianca", "chao_medido", "altura_estimada"):
        assert c in fustes.columns
    a, b = s.stems[0]["stem_id"], s.stems[1]["stem_id"]
    assert fustes.loc[a, "confianca"] == "baixa"
    assert fustes.loc[b, "chao_medido"] == "nao" and fustes.loc[b, "altura_estimada"] == "sim"


def test_exportar_raizes_csv_ascii_e_laz_coerente(projeto):
    import laspy
    cli, pasta, _ = projeto
    j = espera(cli, cli.post("/api/exportar", json={}))
    assert j["estado"] == "concluida", j
    res = j["resultado"]
    csv_p = Path(res["arquivos"]["raizes_csv"])
    assert csv_p.name == "raizes.csv"
    csv_p.read_bytes().decode("ascii")
    r = pd.read_csv(csv_p)
    assert (r["exploratorio"] == "sim").all() and {"arvore_id", "n_rizoforos", "sugestao_especie"} <= set(r.columns)
    arv = pd.read_csv(res["arquivos"]["arvores_corrigidas_csv"] if "arvores_corrigidas_csv" in res["arquivos"] else res["arquivos"]["arvores_csv"])
    assert r["n_rizoforos"].sum() == arv["n_rizoforos"].sum()
    las = laspy.read(res["arquivos"]["laz"])
    cls = np.asarray(las.classification)
    assert set(np.unique(cls)) <= {1, 2, 3, 4}
    s = cli.app.state.estado.exige_projeto().sessao
    assert s.classe is not None and len(s.classe) == len(cls)
    assert (np.bincount(cls, minlength=5)[1:] == np.bincount(s.classe, minlength=5)[1:]).all()
