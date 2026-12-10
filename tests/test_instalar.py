"""Testes dos instaladores (sem rede e sem instalar nada)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
INSTALAR = RAIZ / "instalar"
sys.path.insert(0, str(INSTALAR))
import ajuda  # noqa: E402


@pytest.mark.parametrize("v,esperado", [((3, 11), True), ((3, 12), True), ((3, 12, 4), True),
                                        ((3, 10), False), ((3, 13), False), ((3, 9), False), ((2, 7), False)])
def test_versao_ok(v, esperado):
    assert ajuda.versao_ok(v) is esperado


def test_hash_estavel_e_sensivel(tmp_path):
    a = tmp_path / "r.txt"
    a.write_bytes(b"numpy>=1.24\nscipy>=1.10\n")
    h1 = ajuda.hash_requirements(a)
    a.write_bytes(b"numpy>=1.24\r\nscipy>=1.10\r\n")  # fim de linha do Windows nao muda
    assert ajuda.hash_requirements(a) == h1
    assert ajuda.hash_requirements(a, "extra") != h1
    a.write_bytes(b"numpy>=1.25\nscipy>=1.10\n")
    assert ajuda.hash_requirements(a) != h1


def _ambiente_falso(amb):
    py = Path(amb) / "venv" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
    py.parent.mkdir(parents=True)
    py.write_text("")
    return py


def test_precisa_instalar_ciclo(tmp_path):
    req = tmp_path / "requirements.txt"
    req.write_text("numpy\n")
    amb = tmp_path / "Ambiente com espaço e acentuação"
    assert ajuda.precisa_instalar(amb, req)            # nao existe
    _ambiente_falso(amb)
    assert ajuda.precisa_instalar(amb, req)            # sem marca: instalacao incompleta
    ajuda.gravar_marca(amb, req, "x")
    assert not ajuda.precisa_instalar(amb, req, "x")   # completo
    req.write_text("numpy\nscipy\n")
    assert ajuda.precisa_instalar(amb, req, "x")       # requirements mudou
    assert ajuda.python_do_ambiente(amb) is not None


def test_cli(tmp_path, capsys):
    req = tmp_path / "r.txt"
    req.write_text("numpy\n")
    assert ajuda.main(["hash", str(req)]) == 0
    assert capsys.readouterr().out.strip() == ajuda.hash_requirements(req)
    assert ajuda.main(["precisa", str(tmp_path / "nada"), str(req)]) == 0
    assert ajuda.main([]) == 2
    assert ajuda.main(["versao-ok"]) == (0 if ajuda.versao_ok() else 1)


def test_arquivos_dos_scripts():
    cmd = INSTALAR / "instalar_e_abrir.command"
    bat = INSTALAR / "instalar_e_abrir.bat"
    assert os.access(cmd, os.X_OK)
    bruto = bat.read_bytes()
    bruto.decode("ascii")                              # sem acentos no .bat
    assert b"\r\n" in bruto and b"\n" not in bruto.replace(b"\r\n", b"")
    txt = bruto.decode("ascii").lower()
    for item in ("setlocal enabledelayedexpansion", "py -3.12", "py -3.11", "python", "pause",
                 "%localappdata%", "if errorlevel 1", "--seco"):
        assert item in txt, item
    for proibido in ("runas", "net user", "reg add hklm", "setx /m"):
        assert proibido not in txt


@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("bash") is None or not (shutil.which("python3.11") or shutil.which("python3.12")),
                    reason="o .command so roda no Mac com Python 3.11 ou 3.12")
def test_command_modo_seco_ambiente_limpo(tmp_path):
    home = tmp_path / "Usuário Novo"
    home.mkdir()
    amb = tmp_path / "pasta com espaço" / "MangueTLS"
    env = dict(os.environ, HOME=str(home), MANGUE_AMBIENTE=str(amb))
    r = subprocess.run([str(INSTALAR / "instalar_e_abrir.command"), "--seco"], env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    saida = dict(l.split("=", 1) for l in r.stdout.splitlines() if "=" in l)
    assert saida["precisa_instalar"] == "1"
    assert saida["ambiente"] == str(amb)
    assert Path(saida["python"]).name in ("python3.11", "python3.12", "python3")
    assert not amb.exists()                            # o modo seco nao cria nada
    # sem HOME customizado o padrao fica na pasta do usuario
    env.pop("MANGUE_AMBIENTE")
    r = subprocess.run([str(INSTALAR / "instalar_e_abrir.command"), "--seco"], env=env,
                       capture_output=True, text=True, timeout=60)
    assert f"ambiente={home}/Library/Application Support/MangueTLS" in r.stdout
