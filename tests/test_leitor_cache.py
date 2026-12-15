"""Leitor com cor e camadas, cache que guarda a escolha, rota de camadas e cuidados do subprocesso (dados sinteticos)."""
import subprocess
import sys
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from mangue_app import registro
from mangue_app.servidor import criar_app
from mangue_app.sessao import Sessao
from tests.e57_sintetico import escreve_e57
from tls_mangue.leitura import ler_nuvem


def _rgb(n, semente):
    return np.random.default_rng(semente).integers(0, 256, (n, 3)).astype(np.uint8)


@pytest.fixture
def e57_aninhado(tmp_path):
    """Scan 0 grande e scan 1 inteiro dentro da caixa dele; os dois com cor."""
    rng = np.random.default_rng(1)
    a, b = rng.uniform(0, 10, (6000, 3)), rng.uniform(3, 6, (3000, 3))
    arq = tmp_path / "aninhado.e57"
    escreve_e57(arq, [dict(nome="grande", xyz=a, rgb=_rgb(6000, 2), limites=True),
                       dict(nome="contido", xyz=b, rgb=_rgb(3000, 3), limites=True)], extras=("cor",))
    return arq


def espera(cli, resp, limite=120):
    assert resp.status_code == 202, resp.text
    tid = resp.json()["tarefa"]
    t0 = time.time()
    while time.time() - t0 < limite:
        j = cli.get(f"/api/tarefa/{tid}").json()
        if j["estado"] in ("concluida", "erro"):
            return j
        time.sleep(0.05)
    raise AssertionError("tarefa nao terminou")


def abre(cli, nuvem, pasta, **kw):
    j = espera(cli, cli.post("/api/projeto/abrir", json=dict(nuvem=str(nuvem), pasta=str(pasta), voxel=0.02, **kw)))
    assert j["estado"] == "concluida", j
    return j["resultado"]


def test_cache_antigo_sem_cor_abre(tmp_path):
    npz = tmp_path / "antigo.npz"
    np.savez(npz, loc=np.random.default_rng(0).uniform(0, 5, (500, 3)).astype(np.float32), origin=np.zeros(3))
    r = Sessao().carregar(tmp_path / "x.e57", cache=npz)
    assert r["tem_cor"] is False and r["tem_intensidade"] is False
    assert "Releia o arquivo" in r["aviso_cor"]


def test_cache_novo_guarda_cor(tmp_path, e57_aninhado, monkeypatch):
    npz = tmp_path / "c.npz"
    r1 = Sessao().carregar(e57_aninhado, cache=npz)
    assert r1["tem_cor"] is True and r1["aviso_cor"] is None and r1["leitor"] == "e57_blocos"

    def falha(*a, **k):
        raise AssertionError("o arquivo nao deveria ser lido de novo")
    monkeypatch.setattr(Sessao, "_ler_em_processo", staticmethod(falha))
    s = Sessao()
    r2 = s.carregar(e57_aninhado, cache=npz)
    assert r2["tem_cor"] is True and r2["aviso_cor"] is None and r2["leitor"] == "e57_blocos"
    assert s.rgb.shape == (len(s.raw), 3) and s.rgb.dtype == np.uint8 and s.inten is None


def test_camadas_mudam_cache(tmp_path, e57_aninhado):
    cli = TestClient(criar_app(tmp_path / "projetos"))
    pasta = tmp_path / "proj"
    r0 = abre(cli, e57_aninhado, pasta, camadas=[0])
    r1 = abre(cli, e57_aninhado, pasta, camadas=[1])
    assert r1["n"] == len(ler_nuvem(str(e57_aninhado), 0.02, camadas=[1]).local)
    assert r0["n"] == len(ler_nuvem(str(e57_aninhado), 0.02, camadas=[0]).local) and r1["n"] != r0["n"]
    r1b = abre(cli, e57_aninhado, pasta, camadas=[1])  # mesma escolha: reaproveita
    assert r1b["n"] == r1["n"] and r1b["tem_cor"] is True


def test_api_camadas_lista(tmp_path, e57_aninhado):
    cli = TestClient(criar_app(tmp_path / "projetos"))
    j = cli.get("/api/nuvem/camadas", params=dict(caminho=str(e57_aninhado))).json()
    assert len(j["camadas"]) == 2 and j["sugeridas"] == [0]
    assert j["camadas"][0]["dentro_de"] is None and j["camadas"][1]["dentro_de"] == 0
    c = j["camadas"][1]
    assert c["i"] == 1 and c["nome"] == "contido" and c["n"] == 3000 and c["cor"] is True and c["intensidade"] is False and c["pose"] is False


def test_api_camadas_nao_e57_e_inexistente(tmp_path):
    cli = TestClient(criar_app(tmp_path / "projetos"))
    txt = tmp_path / "a.xyz"
    txt.write_text("0 0 0\n1 1 1\n")
    assert cli.get("/api/nuvem/camadas", params=dict(caminho=str(txt))).json() == {"camadas": [], "sugeridas": []}
    assert cli.get("/api/nuvem/camadas", params=dict(caminho=str(tmp_path / "nao.e57"))).status_code == 404


def test_aviso_camadas_sobrepostas(tmp_path, e57_aninhado):
    s = Sessao()
    assert s.carregar(e57_aninhado, camadas=[0, 1], cache=tmp_path / "a.npz")["aviso_camadas"] == \
        "As camadas escolhidas se sobrepõem; pontos repetidos são juntados."
    assert Sessao().carregar(e57_aninhado, camadas=[1], cache=tmp_path / "b.npz")["aviso_camadas"] is None
    assert Sessao().carregar(e57_aninhado, cache=tmp_path / "c.npz")["aviso_camadas"] is None  # escolha automatica: so a grande


def test_disp_alinhado_com_atributos(tmp_path, e57_aninhado):
    s = Sessao()
    s.carregar(e57_aninhado, camadas=[0, 1], cache=tmp_path / "a.npz", n_tela=2000)
    assert len(s.disp) == 2000 and len(s.rgb[s.disp_idx]) == len(s.disp)
    assert np.array_equal(s.disp, s.raw[s.disp_idx])


def test_reler_cache_antigo(tmp_path, e57_aninhado):
    cli = TestClient(criar_app(tmp_path / "projetos"))
    pasta = tmp_path / "proj"
    abre(cli, e57_aninhado, pasta)
    npz = pasta / "nuvem_reduzida.npz"
    with np.load(npz) as z:
        np.savez(npz, loc=z["loc"], origin=z["origin"])  # vira cache de versao anterior
    antigo = abre(cli, e57_aninhado, pasta)
    assert antigo["tem_cor"] is False and "Releia o arquivo" in antigo["aviso_cor"]
    novo = abre(cli, e57_aninhado, pasta, reler=True)
    assert novo["tem_cor"] is True and novo["aviso_cor"] is None
    with np.load(npz) as z:
        assert "info" in z.files and "rgb" in z.files


def test_log_de_um_projeto_nao_recebe_linhas_de_outro(tmp_path, e57_aninhado):
    cli = TestClient(criar_app(tmp_path / "projetos"))
    a, b = tmp_path / "A", tmp_path / "B"
    abre(cli, e57_aninhado, a)
    texto_a = (a / "log.txt").read_text(encoding="utf-8")
    abre(cli, e57_aninhado, b)
    assert (a / "log.txt").read_text(encoding="utf-8") == texto_a
    assert "tempo etapa=" in (b / "log.txt").read_text(encoding="utf-8")


def test_log_sem_linhas_duplicadas_ao_reabrir(tmp_path, e57_aninhado):
    cli = TestClient(criar_app(tmp_path / "projetos"))
    pasta = tmp_path / "A"
    abre(cli, e57_aninhado, pasta)
    abre(cli, e57_aninhado, pasta)
    linhas = (pasta / "log.txt").read_text(encoding="utf-8").splitlines()
    assert sum("tempo etapa=subamostra_tela" in l for l in linhas) == 2  # uma por abertura


def test_fechar_solta_o_log(tmp_path, e57_aninhado):
    from mangue_app.projeto import Projeto
    p = Projeto(tmp_path / "A")
    p.abrir(e57_aninhado)
    assert registro._ATUAL is not None
    p.fechar()
    assert registro._ATUAL is None
    q = Projeto(tmp_path / "B")
    with pytest.raises(Exception):
        q.abrir(tmp_path / "nao_existe.e57")
    assert registro._ATUAL is None  # abrir falhou: o log.txt de B nao fica aberto


def test_fechar_do_projeto_antigo_nao_solta_o_log_do_novo(tmp_path, e57_aninhado):
    from mangue_app.projeto import Projeto
    a, b = Projeto(tmp_path / "A"), Projeto(tmp_path / "B")
    a.abrir(e57_aninhado)
    b.abrir(e57_aninhado)
    a.fechar()
    assert registro._ATUAL is not None
    b.fechar()
    assert registro._ATUAL is None


def _espia_popen(monkeypatch, comando=None):
    visto = {}
    real = subprocess.Popen

    def falso(cmd, *a, **k):
        visto["cmd"], visto["env"] = list(cmd), k.get("env")
        p = real(comando or cmd, *a, **k)
        visto["proc"] = p
        return p
    monkeypatch.setattr(subprocess, "Popen", falso)
    return visto


def test_leitor_recebe_camadas_e_utf8(tmp_path, e57_aninhado, monkeypatch):
    visto = _espia_popen(monkeypatch)
    Sessao._ler_em_processo(str(e57_aninhado), 0.02, camadas=[0, 1])
    assert visto["cmd"][-2:] == ["--camadas", "0,1"]
    assert visto["env"]["PYTHONIOENCODING"] == "utf-8"
    Sessao._ler_em_processo(str(e57_aninhado), 0.02)
    assert "--camadas" not in visto["cmd"]


def test_erro_na_leitura_mata_o_subprocesso(tmp_path, e57_aninhado, monkeypatch):
    dorminhoco = [sys.executable, "-c", "print('PROGRESSO 0.5 Lendo', flush=True); import time; time.sleep(120)"]
    visto = _espia_popen(monkeypatch, dorminhoco)

    def explode(f, msg=""):
        raise RuntimeError("falha no meio da leitura")
    t0 = time.time()
    with pytest.raises(RuntimeError, match="falha no meio"):
        Sessao._ler_em_processo(str(e57_aninhado), 0.02, progress=explode)
    assert time.time() - t0 < 60 and visto["proc"].poll() is not None


def test_camada_inexistente_da_mensagem_clara(tmp_path, e57_aninhado):
    from mangue_app.sessao import ErroSessao
    with pytest.raises(ErroSessao, match="Camada inexistente no arquivo: 7"):
        Sessao().carregar(e57_aninhado, camadas=[7], cache=tmp_path / "x.npz")


def _roda_launcher(args, tmp_path):
    """Roda packaging/launcher.py como o executavel empacotado faz: `-m mangue_app.leitor ...` (aqui o python do venv no lugar do .exe)."""
    import os
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent
    env = dict(os.environ, PYTHONPATH=str(raiz), PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(raiz / "packaging" / "launcher.py"), "-m", "mangue_app.leitor", *map(str, args)],
                          cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_launcher_respeita_camadas(tmp_path, e57_aninhado):
    import json
    dst = tmp_path / "saida.npz"
    r = _roda_launcher([e57_aninhado, dst, 0.02, "--camadas", "1"], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    with np.load(dst) as z:
        assert json.loads(str(z["info"]))["camadas"] == [1]
        assert len(z["loc"]) == len(ler_nuvem(str(e57_aninhado), 0.02, camadas=[1]).local)


def test_launcher_camada_inexistente_sai_com_2(tmp_path, e57_aninhado):
    r = _roda_launcher([e57_aninhado, tmp_path / "saida.npz", 0.02, "--camadas", "9"], tmp_path)
    assert r.returncode == 2, r.stdout + r.stderr
    assert "Camada inexistente" in r.stdout.strip().splitlines()[-1]


def test_log_tem_linha_de_inicio_progresso_e_divisao_de_tempo(tmp_path, e57_aninhado):
    from tls_mangue import __version__
    cli = TestClient(criar_app(tmp_path / "projetos"))
    pasta = tmp_path / "proj"
    abre(cli, e57_aninhado, pasta, camadas=[0])
    log = (pasta / "log.txt").read_text(encoding="utf-8")
    inicio = [l for l in log.splitlines() if "abrindo" in l][0]
    assert str(e57_aninhado) in inicio and "voxel=0.02" in inicio and "camadas=[0]" in inicio and f"versao={__version__}" in inicio and "MB" in inicio
    assert "progresso 0%" in log and "progresso 90%" in log and "progresso 100%" in log
    for etapa in ("ler_reduzir", "ler_decodificar", "reduzir"):
        assert f"etapa={etapa} " in log
    assert "velocidade_leitura mb_s=" in log


def test_ler_nuvem_separa_tempo_de_leitura_e_de_reducao(tmp_path, e57_aninhado):
    t = {}
    ler_nuvem(str(e57_aninhado), 0.02, tempos=t)
    assert set(t) == {"ler_decodificar", "reduzir"} and all(v >= 0 for v in t.values())


def test_abertura_que_falha_deixa_rastro_no_log(tmp_path, caplog):
    ruim = tmp_path / "quebrado.e57"
    ruim.write_bytes(b"isto nao e um e57" * 100)
    cli = TestClient(criar_app(tmp_path / "projetos"))
    pasta = tmp_path / "proj"
    with caplog.at_level("INFO", logger="mangue_app"):
        j = espera(cli, cli.post("/api/projeto/abrir", json=dict(nuvem=str(ruim), pasta=str(pasta), voxel=0.02)))
    assert j["estado"] == "erro"
    log = (pasta / "log.txt").read_text(encoding="utf-8")
    assert "quebrado.e57" in log and "Falha ao ler a nuvem" in log and "Traceback" in log
    assert "Abrir a nuvem" in caplog.text and "falhou" in caplog.text  # o executor registra a falha da tarefa com o titulo


def test_linhas_do_leitor_vao_para_o_log_em_info(tmp_path, monkeypatch, caplog):
    from mangue_app import sessao as sm
    saida = "\n".join(f"linha {i}" for i in range(500)) + "\n"

    class Falso:
        def __init__(self, *a, **k):
            self.stdout = __import__("io").StringIO(saida)
        def wait(self):
            return 1
        def kill(self):
            pass
    monkeypatch.setattr("subprocess.Popen", Falso)
    with caplog.at_level("INFO", logger="mangue_app"):
        with pytest.raises(sm.ErroSessao, match="linha 499"):
            Sessao._ler_em_processo(tmp_path / "x.e57", 0.02)
    assert "leitor: linha 0" in caplog.text and "leitor: linha 499" in caplog.text


def test_aviso_de_camadas_registra_a_falha_que_engole(monkeypatch, caplog, e57_aninhado):
    monkeypatch.setattr("tls_mangue.leitura.dentro_de", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("quebrou")))
    with caplog.at_level("WARNING", logger="mangue_app"):
        assert Sessao._aviso_camadas(e57_aninhado, {"camadas": [0, 1]}) is None
    assert "RuntimeError: quebrou" in caplog.text
