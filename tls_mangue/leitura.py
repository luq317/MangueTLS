"""Leitura da nuvem reduzida (1 ponto por voxel) com cor e intensidade, e escolha das camadas (scans) do E57.
`local` e `origem` saem identicos aos que mangue_app/leitor.py gravava antes; os atributos seguem os mesmos indices."""
import logging
import pathlib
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


def _local(raw):
    """origem = minimo em float64 (UTM perde precisao em float32); local = raw - origem em float32."""
    origem = raw.min(axis=0)
    return (raw - origem).astype(np.float32), origem


def _validar_camadas(camadas, n_scans):
    for i in camadas:
        if not 0 <= i < n_scans:
            raise ValueError(f"Camada inexistente no arquivo: {i}. O arquivo tem {n_scans} camadas (0 a {n_scans - 1}).")


def _ler_e57_blocos(p, thin, scans, sel, progresso):
    com_cor = bool(sel) and all(e57_stream.tem_cor(scans[i]) for i in sel)
    com_int = bool(sel) and all(e57_stream.tem_intensidade(scans[i]) for i in sel)
    origem = e57_stream.limite_minimo(str(p), scans, sel)   # grade de voxel deterministica, como _read_e57_blocos
    total = sum(int(scans[i].get("n") or 0) for i in sel); lidos = 0
    pts, rgb, inten = [], [], []
    for i in sel:
        for B, ex in e57_stream.ler_scan(str(p), scans[i], atributos=com_cor or com_int):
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


def _ler_e57_pacote(p, thin, camadas, motivo):
    log.warning(f"leitor lento (pacote e57): {motivo}")
    if camadas is not None:
        log.warning("as camadas escolhidas foram ignoradas pelo leitor lento; ele le todas as camadas do arquivo")
    import e57  # pip install e57 (leitor em Rust). Pontos de todos os scans, ja com a pose de cada scan.
    pts = np.asarray(e57.read_points(str(p)).points)[:, :3].astype(np.float32)
    pts = pts[np.isfinite(pts).all(axis=1)]
    if thin:
        pts = thin_voxel(pts, thin)
    local, origem = _local(pts.astype(np.float64))
    return Nuvem(local, origem, None, None, {"leitor": "e57_pacote", "camadas": None})


def ler_nuvem(path, thin, camadas=None, progresso=None):
    """Le a nuvem e devolve uma Nuvem reduzida a 1 ponto por voxel de `thin` metros.
    camadas: indices dos scans do E57 (None = escolha automatica). progresso(fracao 0..1, mensagem)."""
    p = pathlib.Path(path)
    ext = p.suffix.lower()
    if ext == ".e57":
        try:  # como read_cloud: qualquer falha do leitor em blocos cai no pacote e57 (arquivos que abrem hoje continuam abrindo)
            scans = e57_stream.listar_scans(str(p))
        except Exception as e:
            return _ler_e57_pacote(p, thin, camadas, f"{type(e).__name__}: {e}")
        if camadas is not None:
            _validar_camadas(camadas, len(scans))   # fora do try: este erro chega ao chamador
        try:
            sel = e57_stream.escolher_scans(scans) if camadas is None else list(camadas)
            return _ler_e57_blocos(p, thin, scans, sel, progresso)
        except Exception as e:
            return _ler_e57_pacote(p, thin, camadas, f"{type(e).__name__}: {e}")
    if ext in (".las", ".laz"):
        raise NotImplementedError("LAS/LAZ entra na Tarefa 4")
    info = {}
    raw = read_cloud(str(p), thin=None, info=info)
    local, origem = _local(raw); del raw
    return Nuvem(thin_voxel(local, thin), origem, None, None, {"leitor": info["leitor"], "camadas": None})
