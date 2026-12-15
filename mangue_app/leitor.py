"""Leitura da nuvem em um processo separado.

Roda como `python -m mangue_app.leitor ENTRADA SAIDA.npz VOXEL`. O servidor chama este modulo por subprocess
porque o leitor de E57 pode segurar o interpretador durante toda a leitura e a memoria da leitura e devolvida
ao sistema quando o processo termina (o servidor continua respondendo e o pico de memoria fica fora dele)."""
import sys
import time
import numpy as np
from tls_mangue.io_clouds import read_cloud, thin_voxel

# Linhas de protocolo no stdout (lidas por Sessao._ler_em_processo): PROGRESSO <0..1> <msg>, TEMPO <etapa> <seg>, LEITOR <nome>


def _diz(*partes):
    print(*partes, flush=True)


def ler(src, dst, thin):
    e57 = src.lower().endswith(".e57")
    _diz("PROGRESSO", 0.0, "Lendo o arquivo")
    info = {}
    ultimo = [0.0]

    def prog(f):  # blocos de E57: a leitura vale ate 0.9 do trabalho do leitor
        if f - ultimo[0] >= 0.01 or f >= 1.0:
            ultimo[0] = f
            _diz("PROGRESSO", round(0.9 * f, 3), "Lendo o arquivo")

    t0 = time.perf_counter()
    raw = read_cloud(src, thin=thin if e57 else None, progresso=prog, info=info)  # float64
    _diz("LEITOR", info.get("leitor", "desconhecido"))
    _diz("TEMPO", "ler_bytes", round(time.perf_counter() - t0, 3))
    t0 = time.perf_counter()
    origin = raw.min(axis=0)  # subtrai a origem em float64 antes de ir para float32 (coordenadas UTM perdem precisao em float32)
    loc = (raw - origin).astype(np.float32)
    del raw
    if not e57:
        _diz("PROGRESSO", 0.92, "Lendo: reduzindo a nuvem")
        loc = thin_voxel(loc, thin)
    _diz("TEMPO", "reduzir", round(time.perf_counter() - t0, 3))
    t0 = time.perf_counter()
    np.savez(dst, loc=loc, origin=origin)
    _diz("TEMPO", "gravar_npz", round(time.perf_counter() - t0, 3))
    _diz("PROGRESSO", 1.0, "Lendo: concluido")


if __name__ == "__main__":
    ler(sys.argv[1], sys.argv[2], float(sys.argv[3]))
