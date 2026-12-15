"""Registro em log.txt, tempos por etapa e progresso real do leitor (dados sinteticos)."""
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from mangue_app.registro import interpreta_linha
from mangue_app.servidor import criar_app
from mangue_app.sessao import Sessao
from tests.e57_sintetico import escreve_e57


@pytest.fixture
def e57(tmp_path):
    rng = np.random.default_rng(0)
    scans = [dict(nome=f"s{i}", xyz=rng.uniform(0, 10, (3000, 3)), pose=None) for i in range(2)]
    arq = tmp_path / "sint.e57"
    escreve_e57(arq, scans)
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


def test_interpreta_linha():
    assert interpreta_linha("PROGRESSO 0.45 Lendo o arquivo") == ("progresso", 0.45, "Lendo o arquivo")
    assert interpreta_linha("TEMPO ler_bytes 12.5") == ("tempo", "ler_bytes", 12.5)
    assert interpreta_linha("LEITOR e57_blocos") == ("leitor", "e57_blocos")
    assert interpreta_linha("[io] qualquer") is None


def test_log_txt_criado_na_pasta_do_projeto(tmp_path, e57):
    pasta = tmp_path / "proj"
    cli = TestClient(criar_app(tmp_path / "projetos"))
    j = espera(cli, cli.post("/api/projeto/abrir", json=dict(nuvem=str(e57), pasta=str(pasta), voxel=0.02)))
    assert j["estado"] == "concluida", j
    texto = (pasta / "log.txt").read_text(encoding="utf-8")
    assert "tempo etapa=" in texto and "leitor=" in texto


def test_progresso_do_leitor_chega_a_tarefa(e57):
    chamadas = []
    Sessao()._ler_em_processo(str(e57), 0.02, progress=lambda f, msg="": chamadas.append((f, msg)))
    assert any(0.05 < f < 0.90 and msg.startswith("Lendo") for f, msg in chamadas), chamadas


def test_registro_do_cliente(tmp_path, e57):
    pasta = tmp_path / "proj"
    cli = TestClient(criar_app(tmp_path / "projetos"))
    espera(cli, cli.post("/api/projeto/abrir", json=dict(nuvem=str(e57), pasta=str(pasta), voxel=0.02)))
    r = cli.post("/api/registro", json=dict(evento="amostra_na_tela", segundos=1.5))
    assert r.status_code == 204
    assert "cliente evento=amostra_na_tela s=1.50" in (pasta / "log.txt").read_text(encoding="utf-8")


def test_interpreta_velocidade():
    from mangue_app.registro import interpreta_linha
    assert interpreta_linha("VELOCIDADE 123.4") == ("velocidade", 123.4)
    assert interpreta_linha("VELOCIDADE abc") is None


@pytest.mark.parametrize("evento", ["x\nINFO falso", "com espaco", "a" * 65, "", "a/b"])
def test_registro_recusa_evento_fora_do_padrao(tmp_path, evento):
    cli = TestClient(criar_app(tmp_path / "projetos"))
    assert cli.post("/api/registro", json=dict(evento=evento, segundos=1.0)).status_code == 422
