"""Auxiliar dos instaladores (so biblioteca padrao, roda em qualquer Python 3).

Usado por instalar_e_abrir.command (Mac) e instalar_e_abrir.bat (Windows):
    python ajuda.py versao-ok          codigo 0 se este Python e 3.11 ou 3.12
    python ajuda.py hash ARQ [EXTRA]   escreve o hash (sha256) de ARQ (+ texto EXTRA)
    python ajuda.py precisa AMB ARQ [EXTRA]
                                       codigo 0 se precisa instalar (ambiente
                                       ausente, incompleto ou requirements mudou), 1 se nao
    python ajuda.py marca AMB ARQ [EXTRA]
                                       grava o hash em AMB/requirements.sha256
Sem acentos de proposito: a saida passa pelo console do Windows.
"""
import hashlib
import sys
from pathlib import Path

VERSOES_OK = ((3, 11), (3, 12))
ARQ_MARCA = "requirements.sha256"


def versao_ok(versao=None):
    """True se a versao (tupla major, minor, ...) e 3.11 ou 3.12."""
    v = tuple(versao if versao is not None else sys.version_info[:2])
    return v[:2] in VERSOES_OK


def hash_requirements(arq, extra=""):
    """sha256 do conteudo de arq (fim de linha normalizado) mais o texto extra."""
    dados = Path(arq).read_bytes().replace(b"\r\n", b"\n")
    h = hashlib.sha256(dados)
    h.update(b"\n--extra--\n" + extra.encode("utf-8"))
    return h.hexdigest()


def python_do_ambiente(amb):
    """Caminho do python dentro do ambiente (Windows ou Mac/Linux)."""
    amb = Path(amb)
    for rel in ("Scripts/python.exe", "bin/python"):
        p = amb / "venv" / rel
        if p.is_file():
            return p
    return None


def precisa_instalar(amb, arq, extra=""):
    """True se falta o ambiente, se a instalacao anterior nao terminou ou se requirements mudou."""
    if python_do_ambiente(amb) is None:
        return True
    marca = Path(amb) / ARQ_MARCA
    if not marca.is_file():
        return True
    return marca.read_text(encoding="utf-8").strip() != hash_requirements(arq, extra)


def gravar_marca(amb, arq, extra=""):
    Path(amb).mkdir(parents=True, exist_ok=True)
    (Path(amb) / ARQ_MARCA).write_text(hash_requirements(arq, extra) + "\n", encoding="utf-8")


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if not a:
        print(__doc__)
        return 2
    cmd, args = a[0], a[1:]
    if cmd == "versao-ok":
        return 0 if versao_ok() else 1
    if cmd == "hash" and args:
        print(hash_requirements(args[0], args[1] if len(args) > 1 else ""))
        return 0
    if cmd == "precisa" and len(args) >= 2:
        return 0 if precisa_instalar(args[0], args[1], args[2] if len(args) > 2 else "") else 1
    if cmd == "marca" and len(args) >= 2:
        gravar_marca(args[0], args[1], args[2] if len(args) > 2 else "")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
