"""Leitura da nuvem em um processo separado.

Roda como `python -m mangue_app.leitor ENTRADA SAIDA.npz VOXEL [--camadas 0,3]`. O servidor chama este modulo por subprocess
porque o leitor de E57 pode segurar o interpretador durante toda a leitura e a memoria da leitura e devolvida
ao sistema quando o processo termina (o servidor continua respondendo e o pico de memoria fica fora dele).
O npz leva loc e origin e, quando existirem, rgb, inten e info (JSON em string: leitor e camadas lidas)."""
import json
import os
import sys
import time
import numpy as np
from tls_mangue.leitura import ler_nuvem

# Linhas de protocolo no stdout (lidas por Sessao._ler_em_processo): PROGRESSO <0..1> <msg>, TEMPO <etapa> <seg>, LEITOR <nome>, VELOCIDADE <MB/s>


def _diz(*partes):
    print(*partes, flush=True)


def ler(src, dst, thin, camadas=None):
    _diz("PROGRESSO", 0.0, "Lendo o arquivo")
    ultimo = [0.0]

    def prog(f, msg="Lendo o arquivo"):  # a leitura vale ate 0.9 do trabalho do leitor
        if f - ultimo[0] >= 0.01 or f >= 1.0:
            ultimo[0] = f
            _diz("PROGRESSO", round(0.9 * f, 3), msg)

    t0 = time.perf_counter()
    tempos = {}
    nuvem = ler_nuvem(src, thin, camadas=camadas, progresso=prog, tempos=tempos)
    _diz("LEITOR", nuvem.info.get("leitor", "desconhecido"))
    _diz("TEMPO", "ler_reduzir", round(time.perf_counter() - t0, 3))
    _diz("TEMPO", "ler_decodificar", round(tempos["ler_decodificar"], 3))  # ler os bytes e decodificar
    _diz("TEMPO", "reduzir", round(tempos["reduzir"], 3))                  # filtro, voxel e montagem
    if tempos["ler_decodificar"] > 0:
        _diz("VELOCIDADE", round(os.path.getsize(src) / 1e6 / tempos["ler_decodificar"], 1))  # MB/s do arquivo lido
    t0 = time.perf_counter()
    extras = {}
    if nuvem.rgb is not None:
        extras["rgb"] = nuvem.rgb
    if nuvem.intensidade is not None:
        extras["inten"] = nuvem.intensidade
    np.savez(dst, loc=nuvem.local, origin=nuvem.origem, info=json.dumps(nuvem.info, default=int), **extras)
    _diz("TEMPO", "gravar_cache", round(time.perf_counter() - t0, 3))
    _diz("PROGRESSO", 1.0, "Lendo: concluido")


def main(argv):
    """Interpreta os argumentos (ENTRADA SAIDA VOXEL [--camadas 0,3]) e le. Devolve o codigo de saida (0 ok, 2 erro do usuario).
    O executavel empacotado (packaging/launcher.py) chama esta funcao, entao o comportamento e o mesmo nos dois caminhos."""
    if hasattr(sys.stdout, "reconfigure"):  # app congelado pode ignorar PYTHONIOENCODING
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = list(argv)
    camadas = None
    if "--camadas" in args:
        k = args.index("--camadas")
        camadas = [int(x) for x in args[k + 1].split(",") if x != ""]
        del args[k:k + 2]
    try:
        ler(args[0], args[1], float(args[2]), camadas)
    except ValueError as e:  # ex.: camada inexistente: a mensagem vai por ultimo (e a que o usuario ve)
        import traceback
        traceback.print_exc()
        _diz(str(e))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
