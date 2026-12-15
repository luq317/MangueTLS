"""Registro em arquivo (log.txt do projeto), cronometro de etapas e leitura das linhas que o leitor imprime."""
import logging
import time
from pathlib import Path

FORMATO = "%(asctime)s %(levelname)s %(message)s"
_NOMES = ("mangue_app", "tls_mangue")
_ATUAL = None  # handler do projeto aberto


def desliga_arquivo(handler=None):
    """Solta o log.txt do projeto aberto. Com `handler`, so age se ele ainda for o atual (um projeto antigo que fecha
    depois de o novo abrir nao solta o log do novo)."""
    global _ATUAL
    if _ATUAL is None or (handler is not None and handler is not _ATUAL):
        return
    for nome in _NOMES:
        logging.getLogger(nome).removeHandler(_ATUAL)
    _ATUAL.close()
    _ATUAL = None


def liga_arquivo(pasta):
    """Grava os loggers mangue_app e tls_mangue em <pasta>/log.txt. Remove o handler do projeto anterior."""
    global _ATUAL
    desliga_arquivo()
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    h = logging.FileHandler(pasta / "log.txt", encoding="utf-8")
    h.setFormatter(logging.Formatter(FORMATO))
    h.setLevel(logging.INFO)
    for nome in _NOMES:
        lg = logging.getLogger(nome)
        lg.addHandler(h)
        if lg.getEffectiveLevel() > logging.INFO:
            lg.setLevel(logging.INFO)
    _ATUAL = h
    return h


class Cronometro:
    """Context manager: mede uma etapa, guarda em tempos[etapa] e registra `tempo etapa=<etapa> s=<seg>`."""

    def __init__(self, etapa, tempos):
        self.etapa, self.tempos = etapa, tempos

    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        seg = time.perf_counter() - self.t0
        self.tempos[self.etapa] = seg
        logging.getLogger("mangue_app").info("tempo etapa=%s s=%.2f", self.etapa, seg)
        return False


def interpreta_linha(linha):
    """Reconhece as linhas do leitor: PROGRESSO <fracao> <msg>, TEMPO <etapa> <seg>, LEITOR <nome>, VELOCIDADE <MB/s>. Outras: None."""
    partes = linha.strip().split(None, 2)
    try:
        if partes[0] == "PROGRESSO" and len(partes) >= 2:
            return ("progresso", float(partes[1]), partes[2] if len(partes) > 2 else "")
        if partes[0] == "TEMPO" and len(partes) == 3:
            return ("tempo", partes[1], float(partes[2]))
        if partes[0] == "LEITOR" and len(partes) == 2:
            return ("leitor", partes[1])
        if partes[0] == "VELOCIDADE" and len(partes) == 2:
            return ("velocidade", float(partes[1]))
    except (IndexError, ValueError):
        pass
    return None
