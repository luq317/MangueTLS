"""Leitura e escrita de nuvens de pontos."""
import pathlib
import numpy as np
import pandas as pd


def thin_voxel_idx(xyz, size, origin=None):
    """Indices (int64, ordenados) do primeiro ponto de cada voxel; permite reduzir atributos junto com as coordenadas.
    origin: ancora da grade de voxels; use a mesma em varios blocos para a reducao ser igual a feita de uma vez."""
    mn = xyz.min(axis=0) if origin is None else origin
    ijk = np.floor((xyz - mn) / size).astype(np.int64)
    key = (ijk[:, 0] * 2_000_003 + ijk[:, 1]) * 2_000_003 + ijk[:, 2]
    del ijk
    _, idx = np.unique(key, return_index=True)
    return np.sort(idx)


def thin_voxel(xyz, size, origin=None):
    """Mantem 1 ponto por voxel (economiza memoria logo na leitura). Usa chaves int64 (ver thin_voxel_idx)."""
    return xyz[thin_voxel_idx(xyz, size, origin)]


def _read_e57_blocos(p, thin, deslocamento_grade=None, progresso=None):
    from .e57_stream import listar_scans, escolher_scans, ler_scan_xyz, limite_minimo
    scans = listar_scans(str(p)); sel = escolher_scans(scans)
    if len(sel) < len(scans):
        print(f"[io] lendo so o scan principal ({scans[sel[0]]['nome']}, {scans[sel[0]]['n']:,} pontos); os outros {len(scans) - 1} cabem nos limites dele", flush=True)
    # Grade de voxel deterministica: origem = minimo global x,y,z dos pontos (como o pacote `e57`), independente da
    # ordem dos blocos. Usa cartesianBounds dos scans (com a pose) se todos tiverem; senao faz uma passada so de minimo.
    origem = limite_minimo(str(p), scans, sel)
    if deslocamento_grade is not None:       # so para estudar a sensibilidade a grade
        origem = origem + np.asarray(deslocamento_grade, dtype=np.float64)
    partes = []
    total = sum(int(scans[i].get("n") or 0) for i in sel); lidos = 0
    for i in sel:
        for B in ler_scan_xyz(str(p), scans[i]):
            lidos += len(B)
            if progresso is not None and total:
                progresso(min(lidos / total, 1.0))   # fracao dos pontos ja lidos (0..1)
            B = B[np.isfinite(B).all(axis=1)]
            if not len(B):
                continue
            if thin:
                B = thin_voxel(B, thin, origem)
            partes.append((B - origem).astype(np.float32))   # relativo a origem, float32 (metade da memoria)
    pts = np.concatenate(partes); del partes
    if thin:
        pts = thin_voxel(pts, thin, np.zeros(3, dtype=np.float32))
    return pts.astype(np.float64) + origem


def read_cloud(path, thin=None, deslocamento_grade=None, progresso=None, info=None):
    """Le LAS/LAZ (laspy), E57 (pacote e57) ou texto XYZ/PTS/CSV (3 primeiras colunas = x y z).
    Retorna array (N,3) float64. thin = tamanho de voxel (m) para reduzir ja na leitura (util em E57 grandes).
    deslocamento_grade: (x, y, z) em m somado a origem da grade de voxel do leitor em blocos de E57 (padrao: nenhum).
    progresso: funcao opcional f(fracao 0..1) chamada a cada bloco lido de E57. info: dict opcional que recebe
    info["leitor"] com o nome do leitor usado (e57_blocos, e57_pacote, las, texto)."""
    info = info if info is not None else {}
    p = pathlib.Path(path)
    ext = p.suffix.lower()
    if ext in (".las", ".laz"):
        import laspy
        info["leitor"] = "las"
        las = laspy.read(str(p))
        return np.column_stack([np.asarray(las.x), np.asarray(las.y), np.asarray(las.z)]).astype(np.float64)
    if ext == ".e57":
        try:  # leitura em blocos: nao carrega o arquivo inteiro e le so o scan principal (exportacoes do CloudCompare repetem a nuvem em varios scans)
            pts = _read_e57_blocos(p, thin, deslocamento_grade, progresso)
            info["leitor"] = "e57_blocos"
            return pts
        except Exception as e:
            print(f"[io] leitura em blocos nao se aplica ({type(e).__name__}: {e}); usando o pacote e57", flush=True)
        info["leitor"] = "e57_pacote"
        import e57  # pip install e57 (leitor em Rust, sem compilar). Pontos de todos os scans, ja com a pose de cada scan.
        pts = np.asarray(e57.read_points(str(p)).points)[:, :3].astype(np.float32)
        pts = pts[np.isfinite(pts).all(axis=1)]
        if thin:
            pts = thin_voxel(pts, thin)
        return pts.astype(np.float64)
    if ext in (".xyz", ".pts", ".txt", ".csv"):
        info["leitor"] = "texto"
        with open(p, encoding="utf-8", errors="ignore") as f:
            first = f.readline().strip()
            second = f.readline().strip()
        skip = 1 if first.isdigit() else 0  # PTS traz o numero de pontos na primeira linha
        probe = second if skip else first
        sep = "," if "," in probe else (";" if ";" in probe else r"\s+")
        df = pd.read_csv(p, sep=sep, header=None, usecols=[0, 1, 2], skiprows=skip, engine="c" if sep != r"\s+" else "python")
        return df.to_numpy(dtype=np.float64)
    raise ValueError(f"Formato nao suportado: {ext}. Exporte como LAS/LAZ, E57, XYZ ou PTS.")


def write_labeled_las(path, xyz, tree_id, height, classe=None):
    """Grava LAS/LAZ com tree_id (int32, -1 = sem fuste) e height (altura acima do solo).
    O tree_id pode ser aberto no CloudCompare (campo escalar) ou editado no Segfix."""
    import laspy
    header = laspy.LasHeader(point_format=3, version="1.2")
    header.offsets = xyz.min(axis=0)
    header.scales = np.array([0.001, 0.001, 0.001])
    header.add_extra_dim(laspy.ExtraBytesParams(name="tree_id", type=np.int32))
    header.add_extra_dim(laspy.ExtraBytesParams(name="height", type=np.float32))
    las = laspy.LasData(header)
    las.x, las.y, las.z = xyz[:, 0], xyz[:, 1], xyz[:, 2]
    las.tree_id = np.asarray(tree_id, dtype=np.int32)
    las.height = np.asarray(height, dtype=np.float32)
    if classe is not None:  # 1 outro, 2 solo, 3 tronco, 4 raiz (veja classificar.py)
        las.classification = np.asarray(classe, dtype=np.uint8)
    las.write(str(path))
