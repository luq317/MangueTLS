"""Leitura da nuvem em um processo separado.

Roda como `python -m mangue_app.leitor ENTRADA SAIDA.npz VOXEL`. O servidor chama este modulo por subprocess
porque o leitor de E57 pode segurar o interpretador durante toda a leitura e a memoria da leitura e devolvida
ao sistema quando o processo termina (o servidor continua respondendo e o pico de memoria fica fora dele)."""
import sys
import numpy as np
from tls_mangue.io_clouds import read_cloud, thin_voxel


def ler(src, dst, thin):
    e57 = src.lower().endswith(".e57")
    raw = read_cloud(src, thin=thin if e57 else None)  # float64
    origin = raw.min(axis=0)  # subtrai a origem em float64 antes de ir para float32 (coordenadas UTM perdem precisao em float32)
    loc = (raw - origin).astype(np.float32)
    del raw
    if not e57:
        loc = thin_voxel(loc, thin)
    np.savez(dst, loc=loc, origin=origin)


if __name__ == "__main__":
    ler(sys.argv[1], sys.argv[2], float(sys.argv[3]))
