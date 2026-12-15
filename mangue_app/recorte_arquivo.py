"""Salva o recorte da parcela como LAZ (LAS 1.4), na resolucao original do arquivo, com cor e intensidade.

Le o arquivo original em blocos, fica com os pontos dentro do poligono do recorte e grava cada bloco na hora:
nunca segura o arquivo inteiro (a unica excecao e o leitor lento do pacote e57, que ja carrega tudo para abrir).
Grava num nome temporario na mesma pasta e renomeia no fim, entao uma falha nao deixa arquivo pela metade."""
import logging
import os
from pathlib import Path

import numpy as np
from matplotlib.path import Path as Poligono

from tls_mangue import e57_stream
from tls_mangue.leitura import dentro_de

from .sessao import ErroSessao

log = logging.getLogger("mangue_app")

MSG_DISCO = ("Não foi possível gravar o recorte: {erro}. Confira se há espaço no disco e se a pasta do projeto pode ser escrita "
             "(e se o arquivo de saída não está aberto em outro programa).")
AVISO_SOBREPOSTAS = "As camadas escolhidas se sobrepõem: o arquivo pode ter pontos repetidos."
MSG_VAZIO = ("Nenhum ponto do arquivo original cai dentro do recorte. Confira se o recorte está sobre a nuvem "
             "e, em arquivos E57, se as camadas escolhidas na abertura cobrem a parcela.")


def _dentro(poligono, xy_arquivo, origem_local):
    """Teste em float64: nunca subtrai a origem em float32."""
    return poligono.contains_points(xy_arquivo - origem_local[:2])


def _cabecalho_e57(poligono_local, origem_local, com_cor):
    import laspy
    h = laspy.LasHeader(version="1.4", point_format=7 if com_cor else 6)
    cantos = np.asarray(poligono_local, float) + origem_local[:2]
    h.scales = [0.001, 0.001, 0.001]
    h.offsets = [np.floor(cantos[:, 0].min()), np.floor(cantos[:, 1].min()), 0.0]
    return h


def _cabecalho_las(src_header, com_cor):
    import laspy
    h = laspy.LasHeader(version="1.4", point_format=7 if com_cor else 6)
    h.scales = src_header.scales
    h.offsets = src_header.offsets
    for v in src_header.vlrs:
        h.vlrs.append(v)
    for v in (src_header.evlrs or []):
        h.evlrs.append(v)
    if src_header.global_encoding.wkt:
        h.global_encoding.wkt = True
    return h


def _registro(h, n):
    import laspy
    return laspy.ScaleAwarePointRecord.zeros(n, header=h)


def _grava_las(origem, tmp, poligono, origem_local, bloco, progresso):
    import laspy
    n = 0
    with laspy.open(str(origem)) as f:
        total = int(f.header.point_count) or 1
        com_cor = all(d in f.header.point_format.dimension_names for d in ("red", "green", "blue"))
        h = _cabecalho_las(f.header, com_cor)
        lidos = 0
        with laspy.open(str(tmp), mode="w", header=h, do_compress=True) as w:
            for pts in f.chunk_iterator(bloco):
                lidos += len(pts)
                xy = np.column_stack([np.asarray(pts.x), np.asarray(pts.y)])
                m = _dentro(poligono, xy, origem_local)
                k = int(m.sum())
                if k:
                    rec = _registro(h, k)
                    rec.X = np.asarray(pts.X)[m]; rec.Y = np.asarray(pts.Y)[m]; rec.Z = np.asarray(pts.Z)[m]
                    rec.intensity = np.asarray(pts.intensity)[m]
                    if com_cor:   # cor 16 bits do original, sem escala (o >> 8 vale so para a tela)
                        rec.red = np.asarray(pts.red)[m]; rec.green = np.asarray(pts.green)[m]; rec.blue = np.asarray(pts.blue)[m]
                    w.write_points(rec)
                    n += k
                if progresso is not None:
                    progresso(min(lidos / total, 1.0), "Salvando o recorte")
    return n


def _grava_e57(origem, tmp, poligono, poligono_local, origem_local, scans, sel, bloco, progresso, gravou):
    """gravou: dict com a contagem de pontos ja escritos em tmp (gravou["n"]); quem chama usa para saber se ainda da para recomecar."""
    import laspy
    com_cor = bool(sel) and all(e57_stream.tem_cor(scans[i]) for i in sel)
    h = _cabecalho_e57(poligono_local, origem_local, com_cor)
    total = sum(int(scans[i].get("n") or 0) for i in sel) or 1
    n = 0; lidos = 0
    with laspy.open(str(tmp), mode="w", header=h, do_compress=True) as w:
        for i in sel:
            for B, ex in e57_stream.ler_scan(str(origem), scans[i], bloco=bloco, atributos=True):
                lidos += len(B)
                m = np.isfinite(B).all(axis=1)
                m[m] = _dentro(poligono, B[m][:, :2], origem_local)
                k = int(m.sum())
                if k:
                    rec = _registro(h, k)
                    rec.x = B[m, 0]; rec.y = B[m, 1]; rec.z = B[m, 2]
                    if "intensidade" in ex:
                        rec.intensity = ex["intensidade"][m]
                    if com_cor:   # uint8 -> 16 bits: 255 vira 65535
                        c = ex["rgb"][m].astype(np.uint16) * 257
                        rec.red = c[:, 0]; rec.green = c[:, 1]; rec.blue = c[:, 2]
                    w.write_points(rec)
                    n += k
                    gravou["n"] = n
                if progresso is not None:
                    progresso(min(lidos / total, 1.0), "Salvando o recorte")
    return n


def _grava_pacote(origem, tmp, poligono, poligono_local, origem_local, progresso):
    """Leitor lento: o pacote e57 traz o arquivo todo na memoria (como ja acontece na abertura desses arquivos)."""
    import laspy
    import e57
    pts = np.asarray(e57.read_points(str(origem)).points)[:, :3].astype(np.float64)
    pts = pts[np.isfinite(pts).all(axis=1)]
    pts = pts[_dentro(poligono, pts[:, :2], origem_local)]
    h = _cabecalho_e57(poligono_local, origem_local, False)
    with laspy.open(str(tmp), mode="w", header=h, do_compress=True) as w:
        if len(pts):
            rec = _registro(h, len(pts))
            rec.x = pts[:, 0]; rec.y = pts[:, 1]; rec.z = pts[:, 2]
            w.write_points(rec)
    if progresso is not None:
        progresso(1.0, "Salvando o recorte")
    return len(pts)


def _aviso_leitor_lento(scans, sel):
    """O que o leitor lento (pacote e57) faz diferente do leitor em blocos: nao traz cor nem intensidade e le todas as camadas."""
    partes = []
    if scans is None or (sel and all(e57_stream.tem_cor(scans[i]) for i in sel)) or (sel and all(e57_stream.tem_intensidade(scans[i]) for i in sel)):
        partes.append("sem cor nem intensidade")
    if scans is None or len(scans) > len(sel or []):
        partes.append("com todas as camadas do arquivo, não só as escolhidas")
    if not partes:
        return None
    return "O leitor rápido não conseguiu ler este arquivo; o recorte foi salvo pelo leitor lento, " + " e ".join(partes) + "."


def salvar_recorte_laz(origem_arquivo, destino, poligono_local, origem_local, camadas, progresso=None, bloco=5_000_000):
    """Grava em `destino` (LAS 1.4, point format 7 com cor, 6 sem) os pontos do arquivo original dentro do poligono.
    poligono_local: (k,2) relativo a `origem_local` (coordenadas do arquivo = local + origem). camadas: indices dos scans
    do E57 lidos na abertura (None = a escolha automatica, a mesma de ler_nuvem). Devolve {"n", "caminho", "aviso"};
    sem pontos dentro, levanta ErroSessao. Erro de gravacao (disco) e falta de memoria nao tentam outro leitor: so uma falha do
    leitor em blocos ANTES de gravar qualquer ponto cai no leitor lento do pacote e57 (e o aviso diz o que ele perde)."""
    origem_arquivo, destino = Path(origem_arquivo), Path(destino)
    poligono_local = np.asarray(poligono_local, float)
    origem_local = np.asarray(origem_local, float)
    poligono = Poligono(poligono_local)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".parcial")
    aviso = None
    try:
        if origem_arquivo.suffix.lower() in (".las", ".laz"):
            n = _grava_las(origem_arquivo, tmp, poligono, origem_local, bloco, progresso)
        else:
            gravou = {"n": 0}
            scans = sel = None
            try:
                scans = e57_stream.listar_scans(str(origem_arquivo))
                sel = e57_stream.escolher_scans(scans) if camadas is None else list(camadas)
                if len(sel) > 1 and any(d is not None for d in dentro_de([scans[i] for i in sel])):
                    aviso = AVISO_SOBREPOSTAS
                n = _grava_e57(origem_arquivo, tmp, poligono, poligono_local, origem_local, scans, sel, bloco, progresso, gravou)
            except (OSError, MemoryError):
                raise  # disco ou memoria: o leitor lento so pioraria (e na memoria do servidor)
            except Exception as e:   # como ao abrir: o que o leitor em blocos nao entende, o pacote e57 le, mas so se nada foi gravado
                if gravou["n"]:
                    log.exception("salvar recorte: falha depois de gravar %d pontos", gravou["n"])
                    raise
                log.warning("salvar recorte: leitor em blocos falhou (%s: %s); usando o pacote e57 (le o arquivo todo)", type(e).__name__, e)
                aviso = _aviso_leitor_lento(scans, sel)
                n = _grava_pacote(origem_arquivo, tmp, poligono, poligono_local, origem_local, progresso)
        if not n:
            raise ErroSessao(MSG_VAZIO, 422)
        os.replace(tmp, destino)
    except OSError as e:
        log.exception("salvar recorte: erro de gravacao em %s", destino)
        raise ErroSessao(MSG_DISCO.format(erro=e.strerror or str(e)), 500)
    finally:
        if tmp.exists():
            tmp.unlink()
    return dict(n=int(n), caminho=str(destino), aviso=aviso)
