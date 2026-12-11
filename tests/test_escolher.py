"""Janela nativa de escolha de arquivo: endpoint e montagem dos scripts (a janela em si nao abre nos testes)."""
import shutil
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from mangue_app import escolher
from mangue_app.servidor import criar_app


def test_endpoint_devolve_caminho_e_cancelamento(monkeypatch, tmp_path):
    cli = TestClient(criar_app(str(tmp_path)))
    monkeypatch.setattr(escolher, "escolher_arquivo", lambda tipo, inicial=None: f"/x/{tipo}.e57")
    assert cli.post("/api/escolher-arquivo", json={"tipo": "nuvem"}).json() == {"caminho": "/x/nuvem.e57"}
    monkeypatch.setattr(escolher, "escolher_arquivo", lambda tipo, inicial=None: None)
    assert cli.post("/api/escolher-arquivo", json={}).json() == {"caminho": None}


def test_endpoint_indisponivel_vira_501(monkeypatch, tmp_path):
    def falha(tipo, inicial=None):
        raise escolher.IndisponivelErro("sem janela")
    monkeypatch.setattr(escolher, "escolher_arquivo", falha)
    r = TestClient(criar_app(str(tmp_path))).post("/api/escolher-arquivo", json={"tipo": "nuvem"})
    assert r.status_code == 501 and "sem janela" in r.text


def test_script_windows_escapa_aspas():
    s = escolher.script_windows("Escolha", "Nuvens", ["e57", "laz"], r"C:\Users\o'neil")
    assert "o''neil" in s and "*.e57;*.laz" in s


@pytest.mark.skipif(not (sys.platform == "win32" and shutil.which("powershell")), reason="so no Windows")
def test_script_windows_tem_sintaxe_valida():
    s = escolher.script_windows("Escolha", "Nuvens", ["e57", "laz"], r"C:\Users")
    cod = "$e=$null; [void][System.Management.Automation.Language.Parser]::ParseInput($env:S, [ref]$null, [ref]$e); if ($e) { exit 1 }"
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cod], env={**__import__("os").environ, "S": s}, capture_output=True)
    assert r.returncode == 0, r.stderr
