"""Leitura da nuvem reduzida (1 ponto por voxel) com cor e intensidade, e escolha das camadas (scans) do E57.
`local` e `origem` saem identicos aos que mangue_app/leitor.py gravava antes; os atributos seguem os mesmos indices."""
import logging
import pathlib
import time
from dataclasses import dataclass, field

import numpy as np

from . import e57_stream
from .io_clouds import read_cloud, thin_voxel, thin_voxel_idx

log = logging.getLogger("tls_mangue")


@dataclass
class Nuvem:
    local: np.ndarray                  # (N,3) float32, relativo a `origem`
    origem: np.ndarray                 # (3,) float64
    rgb: "np.ndarray | None" = None    # (N,3) uint8
    intensidade: "np.ndarray | None" = None   # (N,) uint16
    info: dict = field(default_factory=dict)   # leitor: e57_blocos | e57_pacote | texto; camadas: indices lidos ou None


def _cronometrado(gerador, tempos, chave):
    """Repassa os itens do gerador somando em tempos[chave] so o tempo gasto DENTRO dele (ler os bytes e decodificar),
    sem o tempo que o chamador leva com cada item."""
    it = iter(gerador)
    while True:
        t0 = time.perf_counter()
        try:
            item = next(it)
        except StopIteration:
            tempos[chave] += time.perf_counter() - t0
            return
        tempos[chave] += time.perf_counter() - t0
        yield item


def _local(raw):
    """origem = minimo em float64 (UTM perde precisao em float32); local = raw - origem em float32."""
    origem = raw.min(axis=0)
    return (raw - origem).astype(np.float32), origem


def _validar_camadas(camadas, n_scans):
    for i in camadas:
        if not 0 <= i < n_scans:
            raise ValueError(f"Camada inexistente no arquivo: {i}. O arquivo tem {n_scans} camadas (0 a {n_scans - 1}).")


def _ler_e57_blocos(p, thin, scans, sel, progresso, tempos):
    t_ini = time.perf_counter()
    com_cor = bool(sel) and all(e57_stream.tem_cor(scans[i]) for i in sel)
    com_int = bool(sel) and all(e57_stream.tem_intensidade(scans[i]) for i in sel)
    origem = e57_stream.limite_minimo(str(p), scans, sel)   # grade de voxel deterministica, como _read_e57_blocos
    tempos["ler_decodificar"] += time.perf_counter() - t_ini   # (so le o arquivo quando algum scan nao tem cartesianBounds)
    total = sum(int(scans[i].get("n") or 0) for i in sel); lidos = 0
    pts, rgb, inten = [], [], []
    for i in sel:
        for B, ex in _cronometrado(e57_stream.ler_scan(str(p), scans[i], atributos=com_cor or com_int), tempos, "ler_decodificar"):
            lidos += len(B)
            if progresso is not None and total:
                progresso(min(lidos / total, 1.0), "Lendo o arquivo")
            ok = np.isfinite(B).all(axis=1)
            idx = np.flatnonzero(ok)
            if not len(idx):
                continue
            if thin:
                idx = idx[thin_voxel_idx(B[idx], thin, origem)]
            pts.append((B[idx] - origem).astype(np.float32))
            if com_cor:
                rgb.append(ex["rgb"][idx])
            if com_int:
                inten.append(ex["intensidade"][idx])
    p_ = np.concatenate(pts); del pts
    if thin:
        idx = thin_voxel_idx(p_, thin, np.zeros(3, dtype=np.float32))
        p_ = p_[idx]
    else:
        idx = slice(None)
    local, origem_min = _local(p_.astype(np.float64) + origem)
    return Nuvem(local, origem_min, np.concatenate(rgb)[idx] if com_cor else None,
                 np.concatenate(inten)[idx] if com_int else None, {"leitor": "e57_blocos", "camadas": sel})


def _ler_e57_pacote(p, thin, camadas, motivo, tempos):
    log.warning(f"leitor lento (pacote e57): {motivo}")
    if camadas is not None:
        log.warning("as camadas escolhidas foram ignoradas pelo leitor lento; ele le todas as camadas do arquivo")
    import e57  # pip install e57 (leitor em Rust). Pontos de todos os scans, ja com a pose de cada scan.
    t0 = time.perf_counter()
    pts = np.asarray(e57.read_points(str(p)).points)[:, :3].astype(np.float32)
    tempos["ler_decodificar"] += time.perf_counter() - t0
    pts = pts[np.isfinite(pts).all(axis=1)]
    if thin:
        pts = thin_voxel(pts, thin)
    local, origem = _local(pts.astype(np.float64))
    return Nuvem(local, origem, None, None, {"leitor": "e57_pacote", "camadas": None})


def _xyz_bloco(pts):
    return np.column_stack([np.asarray(pts.x), np.asarray(pts.y), np.asarray(pts.z)]).astype(np.float64)


def _ler_las_blocos(p, thin, bloco, progresso, tempos):
    """LAS/LAZ em blocos, sem segurar o arquivo inteiro. Identico a read_cloud -> origem = minimo -> float32 -> thin_voxel.
    Hoje loc.min(0) e exatamente 0 (loc = raw - min), entao a grade de voxel parte de zero; aqui o minimo e achado na 1a passada
    e cada bloco ja usa origin=0 sobre (xyz64 - origem).astype(float32), o que da a mesma grade e os mesmos primeiros pontos."""
    import laspy
    zero = np.zeros(3, dtype=np.float32)
    fmt = lambda f, m: progresso(min(f, 1.0), m) if progresso is not None else None
    with laspy.open(str(p)) as f:
        total = int(f.header.point_count) or 1
        com_cor = all(d in f.header.point_format.dimension_names for d in ("red", "green", "blue"))
        origem = np.full(3, np.inf); cmax = 0; lidos = 0
        for pts in _cronometrado(f.chunk_iterator(bloco), tempos, "ler_decodificar"):           # 1a passada: minimo (float64) e maximo da cor, para o arquivo todo
            origem = np.minimum(origem, _xyz_bloco(pts).min(axis=0))
            if com_cor:
                cmax = max(cmax, int(pts.red.max()), int(pts.green.max()), int(pts.blue.max()))
            lidos += len(pts)
            fmt(0.3 * lidos / total, "Lendo o arquivo (medindo)")
        f.seek(0)
        loc, rgb, inten = [], [], []; lidos = 0
        for pts in _cronometrado(f.chunk_iterator(bloco), tempos, "ler_decodificar"):           # 2a passada: reduz cada bloco
            l32 = (_xyz_bloco(pts) - origem).astype(np.float32)
            idx = thin_voxel_idx(l32, thin, zero) if thin else slice(None)
            loc.append(l32[idx])
            if com_cor:
                rgb.append(np.column_stack([np.asarray(pts.red), np.asarray(pts.green), np.asarray(pts.blue)])[idx])
            inten.append(np.asarray(pts.intensity)[idx])
            lidos += len(pts)
            fmt(0.3 + 0.7 * lidos / total, "Lendo o arquivo")
    loc = np.concatenate(loc)
    idx = thin_voxel_idx(loc, thin, zero) if thin else slice(None)
    rgb_ = None
    if com_cor:
        rgb_ = np.concatenate(rgb)[idx]
        rgb_ = (rgb_ >> 8 if cmax > 255 else rgb_).astype(np.uint8)   # escala decidida pelo arquivo todo, nao por bloco
    return Nuvem(loc[idx], origem, rgb_, np.concatenate(inten)[idx].astype(np.uint16),
                 {"leitor": "las_blocos", "camadas": None})


def ler_nuvem(path, thin, camadas=None, progresso=None, _bloco=5_000_000, tempos=None):
    """Le a nuvem e devolve uma Nuvem reduzida a 1 ponto por voxel de `thin` metros.
    camadas: indices dos scans do E57 (None = escolha automatica). progresso(fracao 0..1, mensagem).
    tempos: dict opcional preenchido com os segundos gastos em "ler_decodificar" (ler os bytes e decodificar) e em "reduzir" (o resto:
    filtro, reducao por voxel e montagem), para saber se a leitura e lenta por causa do disco ou da conta."""
    tempos = tempos if tempos is not None else {}
    tempos["ler_decodificar"] = 0.0
    t0 = time.perf_counter()
    nuvem = _ler_nuvem(path, thin, camadas, progresso, _bloco, tempos)
    tempos["reduzir"] = max(time.perf_counter() - t0 - tempos["ler_decodificar"], 0.0)
    return nuvem


def _ler_nuvem(path, thin, camadas, progresso, _bloco, tempos):
    p = pathlib.Path(path)
    ext = p.suffix.lower()
    if ext == ".e57":
        try:  # como read_cloud: qualquer falha do leitor em blocos cai no pacote e57 (arquivos que abrem hoje continuam abrindo)
            scans = e57_stream.listar_scans(str(p))
        except MemoryError:
            raise  # o leitor de memoria cheia so pioraria
        except Exception as e:
            return _ler_e57_pacote(p, thin, camadas, f"{type(e).__name__}: {e}", tempos)
        if camadas is not None:
            _validar_camadas(camadas, len(scans))   # fora do try: este erro chega ao chamador
        try:
            sel = e57_stream.escolher_scans(scans) if camadas is None else list(camadas)
            return _ler_e57_blocos(p, thin, scans, sel, progresso, tempos)
        except MemoryError:
            raise
        except Exception as e:
            tempos["ler_decodificar"] = 0.0
            return _ler_e57_pacote(p, thin, camadas, f"{type(e).__name__}: {e}", tempos)
    if ext in (".las", ".laz"):
        if camadas is not None:
            raise ValueError("Arquivos LAS/LAZ não têm camadas para escolher.")
        return _ler_las_blocos(p, thin, _bloco, progresso, tempos)
    info = {}
    t0 = time.perf_counter()
    raw = read_cloud(str(p), thin=None, info=info)
    tempos["ler_decodificar"] += time.perf_counter() - t0
    local, origem = _local(raw); del raw
    return Nuvem(thin_voxel(local, thin), origem, None, None, {"leitor": info["leitor"], "camadas": None})


def _caixa_no_arquivo(scan):
    """Caixa (xmin, xmax, ymin, ymax, zmin, zmax) do scan no referencial do arquivo (pose aplicada aos 8 cantos), ou None."""
    b = scan.get("bounds")
    if b is None:
        return None
    if scan.get("pose_rt") is not None:
        R, t = scan["pose_rt"]
        cantos = np.array([[b[a], b[2 + c], b[4 + d]] for a in (0, 1) for c in (0, 1) for d in (0, 1)]) @ np.asarray(R).T + np.asarray(t)
        lo, hi = cantos.min(axis=0), cantos.max(axis=0)
        return [lo[0], hi[0], lo[1], hi[1], lo[2], hi[2]]
    return list(b)


def dentro_de(scans, tol=0.01):
    """Para cada scan (na ordem dada): o indice (campo "i") da camada de caixa maior que contem a dele, ou None.
    Caixas iguais: so a de menor indice conta como a que contem. Sem cartesianBounds, o scan nao entra na conta."""
    caixas = [_caixa_no_arquivo(s) for s in scans]
    vol = lambda c: (c[1] - c[0]) * (c[3] - c[2]) * (c[5] - c[4])
    saida = []
    for k, c in enumerate(caixas):
        melhor = None
        for j, o in enumerate(caixas):
            if j == k or c is None or o is None:
                continue
            contem = all(o[2 * a] <= c[2 * a] + tol and o[2 * a + 1] >= c[2 * a + 1] - tol for a in range(3))
            igual = all(abs(o[m] - c[m]) <= tol for m in range(6))
            if contem and not (igual and scans[j]["i"] > scans[k]["i"]):
                if melhor is None or vol(o) > vol(caixas[melhor]):
                    melhor = j
        saida.append(None if melhor is None else scans[melhor]["i"])
    return saida
