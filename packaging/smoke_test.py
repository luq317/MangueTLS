"""Teste de fumaca do executavel: sobe o app, abre uma nuvem sintetica e roda solo, deteccao e exportacao pela API.

Uso: python packaging/smoke_test.py CAMINHO_DO_EXECUTAVEL
Pega erros que so aparecem no executavel empacotado (ex.: o subprocesso de leitura da nuvem)."""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

import numpy as np

BASE = None


def pede(metodo, caminho, corpo=None):
    assert BASE
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(BASE + caminho, data=dados, method=metodo, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{metodo} {caminho} -> {e.code}: {e.read().decode(errors='replace')}")


def espera(tid, limite=600):
    t0 = time.time()
    while time.time() - t0 < limite:
        t = pede("GET", f"/api/tarefa/{tid}")
        if t["estado"] == "concluida":
            return t["resultado"]
        if t["estado"] not in ("na_fila", "executando"):
            raise SystemExit(f"tarefa falhou: {t.get('mensagem')}")
        time.sleep(0.5)
    raise SystemExit("tempo esgotado na tarefa")


def nuvem_sintetica(pasta):
    """Solo plano com 6 troncos cilindricos (raio 6 cm) numa parcela de 15 m x 15 m."""
    rng = np.random.default_rng(0)
    solo = np.c_[rng.uniform(0, 15, 60000), rng.uniform(0, 15, 60000), rng.normal(0, 0.01, 60000)]
    troncos = []
    for cx, cy in [(3, 3), (7, 4), (11, 3), (4, 10), (8, 11), (12, 12)]:
        z = rng.uniform(0, 6, 8000); a = rng.uniform(0, 2 * np.pi, 8000)
        troncos.append(np.c_[cx + 0.06 * np.cos(a), cy + 0.06 * np.sin(a), z])
    xyz = np.vstack([solo] + troncos)
    caminho = os.path.join(pasta, "sintetica.xyz")
    np.savetxt(caminho, xyz, fmt="%.4f")
    return caminho


def main(exe):
    pasta = tempfile.mkdtemp()
    nuvem = nuvem_sintetica(pasta)
    global BASE
    proc = subprocess.Popen([exe, "--sem-navegador", "--porta", "0", "--projetos", os.path.join(pasta, "projetos")],
                            stdout=subprocess.PIPE, text=True)
    try:
        linha = proc.stdout.readline()  # "MangueTLS em http://127.0.0.1:PORTA/tela/VERSAO/ ..."
        print(linha.strip())
        url = urllib.parse.urlsplit(linha.split(" em ")[1].split()[0])  # o endereco impresso traz /tela/<versao>/: so esquema, host e porta valem
        BASE = f"{url.scheme}://{url.netloc}"
        for _ in range(60):
            try:
                pede("GET", "/api/inicio"); break
            except Exception:
                time.sleep(1)
        else:
            raise SystemExit("o executavel nao subiu")
        # sintetica.xyz nao tem camadas: camadas vai explicito como null (o caminho com camadas do leitor empacotado
        # e coberto por tests/test_leitor_cache.py::test_launcher_respeita_camadas)
        r = espera(pede("POST", "/api/projeto/abrir", {"nuvem": nuvem, "voxel": 0.02, "camadas": None})["tarefa"])
        print("abrir:", r["n"], "pontos")
        r = espera(pede("POST", "/api/solo", {})["tarefa"]); print("solo: ok")
        r = espera(pede("POST", "/api/detectar", {})["tarefa"]); print("detectar:", r.get("n_arvores"), "fustes")
        r = espera(pede("POST", "/api/exportar", {})["tarefa"]); print("exportar:", r.get("n_arvores"), "arvores ->", r.get("pasta"))
        print("SMOKE OK")
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main(sys.argv[1])
