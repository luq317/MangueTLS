"""Projeto: uma pasta com os parametros, a nuvem reduzida em cache (npz), as correcoes (correcoes.json) e o historico.

    <pasta>/parametros.json      nuvem de origem, voxel, parametros do motor, recorte
    <pasta>/nuvem_reduzida.npz   cache da nuvem ja lida e reduzida (reabrir nao le o E57 de novo)
    <pasta>/correcoes.json       arvores (com especie, condicao, remocoes) e correcoes do usuario
    <pasta>/historico.json       eventos do projeto (abrir, recorte, solo, deteccao, com data)
    <pasta>/.bloqueio            arquivo de bloqueio: impede duas sessoes no mesmo projeto

Reabrir o projeto restaura recorte, arvores e correcoes; o solo (MDT e altura) e refeito sob demanda."""
import hashlib
import json
import logging
import os
import shutil
import time
import uuid
from pathlib import Path

import numpy as np

from .registro import liga_arquivo, desliga_arquivo
from .sessao import Sessao, ErroSessao, desloca_estado, desloca_recorte

log = logging.getLogger("mangue_app")

ARQ_PARAMETROS = "parametros.json"
ARQ_CACHE = "nuvem_reduzida.npz"
ARQ_CORRECOES = "correcoes.json"
ARQ_HISTORICO = "historico.json"
ARQ_BLOQUEIO = ".bloqueio"


def _pid_vivo(pid):
    """Diz se um processo existe (sem matar nada: no Windows os.kill(pid, 0) encerraria o processo)."""
    if pid == os.getpid():
        return True
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        codigo = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(codigo))
        k.CloseHandle(h)
        return bool(ok) and codigo.value == 259  # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _json_padrao(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, Path):
        return str(o)
    raise TypeError(f"{type(o).__name__} nao serializavel")


def _grava_json(caminho, dados):
    """Gravacao atomica: escreve num arquivo vizinho e troca, entao um corte no meio nao corrompe o JSON."""
    caminho = Path(caminho)
    tmp = caminho.with_name(caminho.name + f".{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")  # unico por escrita (varios fios, varias abas)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dados, f, indent=2, ensure_ascii=False, default=_json_padrao)
            f.flush()
            os.fsync(f.fileno())
        for tentativa in range(8):
            try:
                os.replace(tmp, caminho)
                break
            except PermissionError:  # Windows: alguem esta lendo o arquivo neste instante
                if tentativa == 7:
                    raise
                time.sleep(0.05)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def camadas_efetivas(nuvem, camadas):
    """As camadas que a leitura realmente usa, como lista ordenada sem repeticao: o que foi pedido ou, em branco, a escolha automatica
    do E57 (o mesmo que ler_nuvem faz). Outros formatos nao tem camadas (None). Serve para comparar a escolha gravada com a pedida:
    None gravado (0.3) e a escolha automatica pedida agora sao a mesma leitura."""
    if Path(nuvem).suffix.lower() != ".e57":
        return None
    if camadas:
        return sorted({int(i) for i in camadas})
    try:
        from tls_mangue.e57_stream import escolher_scans, listar_scans
        return sorted(escolher_scans(listar_scans(str(nuvem))))
    except Exception:
        return None


def id_do_projeto(pasta):
    return hashlib.sha1(str(Path(pasta).resolve()).encode("utf-8")).hexdigest()[:12]


class Projeto:
    def __init__(self, pasta):
        self.pasta = Path(pasta)
        self.sessao = Sessao()
        self.id = id_do_projeto(self.pasta)
        self.voxel = 0.02
        self.nuvem = None
        self.camadas = None  # camadas (scans) escolhidas; None = automatico
        self.info_carga = {}  # o que Sessao.carregar devolveu na ultima abertura (tem_cor, avisos...)
        self._log = None  # handler do log.txt deste projeto
        self._token = uuid.uuid4().hex  # identifica esta sessao (vale mesmo dentro do mesmo processo)
        self._com_bloqueio = False

    # ---------- bloqueio ----------
    def checar_bloqueio(self, token_aceito=None):
        """Levanta ErroSessao(409) se outra sessao viva segura o projeto (token_aceito: a sessao atual, que pode reabri-lo)."""
        arq = self.pasta / ARQ_BLOQUEIO
        if not arq.exists():
            return
        try:
            atual = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if atual.get("token") in (self._token, token_aceito):
            return
        if atual.get("pid") is not None and _pid_vivo(atual["pid"]):
            raise ErroSessao("Este projeto ja esta aberto em outra sessao (outra aba ou outra janela do MangueTLS, "
                             f"aberta desde {atual.get('inicio', '?')}). Feche a outra sessao e tente de novo.", 409)

    def _bloquear(self):
        arq = self.pasta / ARQ_BLOQUEIO
        self.pasta.mkdir(parents=True, exist_ok=True)
        conteudo = json.dumps(dict(pid=os.getpid(), token=self._token, inicio=time.strftime("%Y-%m-%d %H:%M:%S")))
        for _ in range(3):
            try:
                fd = os.open(str(arq), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    atual = json.loads(arq.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    atual = {}
                if atual.get("token") == self._token:
                    self._com_bloqueio = True
                    return
                if atual.get("pid") is not None and _pid_vivo(atual["pid"]):
                    raise ErroSessao("Este projeto ja esta aberto em outra sessao (outra aba ou outra janela do MangueTLS, "
                                     f"aberta desde {atual.get('inicio', '?')}). Feche a outra sessao e tente de novo.", 409)
                try:  # bloqueio abandonado (o programa foi fechado sem liberar)
                    arq.unlink()
                except OSError:
                    pass
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(conteudo)
            self._com_bloqueio = True
            return
        raise ErroSessao("Nao foi possivel reservar o projeto (arquivo de bloqueio). Tente de novo.", 409)

    def fechar(self):
        """Libera o bloqueio (so se for desta sessao) e solta o log.txt (so se ainda for o deste projeto)."""
        if self._log is not None:
            desliga_arquivo(self._log)
            self._log = None
        arq = self.pasta / ARQ_BLOQUEIO
        if self._com_bloqueio:
            try:
                if json.loads(arq.read_text(encoding="utf-8")).get("token") == self._token:
                    arq.unlink()
            except (OSError, ValueError):
                pass
            self._com_bloqueio = False

    # ---------- abrir, salvar, carregar ----------
    @staticmethod
    def le_parametros(pasta):
        arq = Path(pasta) / ARQ_PARAMETROS
        if not arq.exists():
            return None
        try:
            return json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise ErroSessao(f"O arquivo {ARQ_PARAMETROS} do projeto esta danificado.", 422)

    def abrir(self, nuvem, voxel=0.02, progress=None, camadas=None, reler=False):
        """Abre ou cria o projeto a partir de uma nuvem. Se a pasta ja e um projeto da mesma nuvem e do mesmo voxel, as correcoes
        (recorte, arvores, historico) sao sempre restauradas, com a origem local corrigida se ela mudou. Se tambem as camadas lidas
        sao as mesmas, usa a nuvem reduzida em cache (reler=True descarta o cache e le de novo). De outra nuvem ou voxel, as correcoes
        antigas sao guardadas em correcoes_<data>.json e descartadas. Retorna o id do projeto."""
        progress = progress or (lambda f, msg="": None)
        self._bloquear()
        try:
            self._log = liga_arquivo(self.pasta)
            nuvem = Path(nuvem)
            if not nuvem.exists():
                raise ErroSessao(f"Arquivo da nuvem nao encontrado: {nuvem}", 404)
            self.nuvem, self.voxel = str(nuvem), float(voxel)
            from tls_mangue import __version__
            log.info("abrindo: arquivo=%s tamanho=%.1f MB voxel=%s camadas=%s reler=%s versao=%s", nuvem, nuvem.stat().st_size / 1e6, self.voxel,
                     sorted({int(i) for i in camadas}) if camadas else "automatico", bool(reler), __version__)
            self.camadas = sorted({int(i) for i in camadas}) if camadas else None
            antigo = self.le_parametros(self.pasta)
            cache = self.pasta / ARQ_CACHE
            mesmo = bool(antigo) and antigo.get("nuvem") == self.nuvem and antigo.get("voxel") == self.voxel  # as correcoes valem para esta nuvem
            mesmas_camadas = mesmo and camadas_efetivas(self.nuvem, antigo.get("camadas")) == camadas_efetivas(self.nuvem, self.camadas)
            reaproveita = mesmo and mesmas_camadas and not reler and cache.exists()
            if not reaproveita and cache.exists():
                cache.unlink()  # outra nuvem, voxel ou escolha de camadas (ou pedido para reler): o cache nao vale
            progress(0.05, "Abrindo a nuvem do cache do projeto" if reaproveita else "Lendo e reduzindo a nuvem (pode demorar alguns minutos)")
            info = self.sessao.carregar(nuvem, thin=self.voxel, cache=cache, camadas=self.camadas, progress=progress)
            self.info_carga = {k: info[k] for k in ("tem_cor", "tem_intensidade", "aviso_cor", "leitor", "aviso_camadas")}
            progress(0.9, "Restaurando o projeto" if mesmo else "Salvando o projeto")
            if mesmo:  # as correcoes ficam com a nuvem: com o cache reaproveitado ou com a nuvem lida de novo
                self._restaurar(antigo)
                self.info_carga["aviso_correcoes"] = None
            else:
                self.info_carga["aviso_correcoes"] = self._guarda_correcoes(antigo)
            self.salvar()
            self.registrar("reabrir" if reaproveita else "abrir", n=info["n"])
            progress(1.0, "Pronto")
            return self.id
        except BaseException:
            log.exception("falha ao abrir %s", nuvem)  # antes de fechar(): depois o log.txt ja foi solto
            self.fechar()
            raise

    def abrir_existente(self, progress=None):
        """Reabre a pasta como projeto, sem informar a nuvem (usa a gravada em parametros.json)."""
        par = self.le_parametros(self.pasta)
        if not par:
            raise ErroSessao(f"A pasta {self.pasta} nao e um projeto do MangueTLS (falta {ARQ_PARAMETROS}). Informe a nuvem.", 404)
        return self.abrir(par["nuvem"], par.get("voxel", 0.02), progress, camadas=par.get("camadas"))

    def _restaurar(self, par):
        """Restaura recorte, arvores e correcoes. Se a origem local da nuvem mudou (outra escolha de camadas), desloca as coordenadas
        guardadas por (origem antiga - origem nova): a posicao no mundo (UTM) fica a mesma."""
        ant = par.get("origem_xyz")
        dx = dy = 0.0
        if ant is not None and len(ant) >= 2:
            dx, dy = float(ant[0]) - float(self.sessao.origin[0]), float(ant[1]) - float(self.sessao.origin[1])
        if dx or dy:
            log.info("origem da nuvem mudou: deslocando as correcoes do projeto em dx=%.3f dy=%.3f m", dx, dy)
        arq = self.pasta / ARQ_CORRECOES
        if arq.exists():
            try:
                estado = json.loads(arq.read_text(encoding="utf-8"))
                if dx or dy:
                    estado = desloca_estado(estado, dx, dy)
                self.sessao.restaurar(estado)
            except (OSError, ValueError, KeyError):
                raise ErroSessao(f"O arquivo {ARQ_CORRECOES} do projeto esta danificado. "
                                 "Copie-o para outro lugar e remova-o da pasta para abrir o projeto sem as correcoes.", 422)
        elif par.get("recorte"):
            self.sessao.crop = desloca_recorte(par["recorte"], dx, dy) if (dx or dy) else dict(par["recorte"])

    def _guarda_correcoes(self, antigo):
        """O projeto passou a ser de outra nuvem ou voxel: as correcoes antigas nao servem. Antes que salvar() as sobrescreva, copia
        correcoes.json para correcoes_AAAAMMDD-HHMMSS.json. Devolve o aviso (portugues) para a tela, ou None se nao havia o que guardar."""
        arq = self.pasta / ARQ_CORRECOES
        if not antigo or not arq.exists():
            return None
        base = time.strftime("correcoes_%Y%m%d-%H%M%S")
        copia = self.pasta / (base + ".json")
        n = 1
        while copia.exists():
            n += 1
            copia = self.pasta / f"{base}-{n}.json"
        shutil.copy2(arq, copia)
        log.warning("correcoes do projeto descartadas (outra nuvem ou outro voxel); copia em %s", copia.name)
        return ("Este projeto já tinha recorte, árvores e correções de outra nuvem ou de outro tamanho de voxel. Elas foram descartadas, "
                f"mas uma cópia ficou na pasta do projeto: {copia.name}.")

    def salvar(self):
        s = self.sessao
        self.pasta.mkdir(parents=True, exist_ok=True)
        _grava_json(self.pasta / ARQ_PARAMETROS, dict(versao=1, nuvem=self.nuvem, voxel=self.voxel, camadas=self.camadas, origem_xyz=s.origin,
                                                      recorte=s.crop, params=s.p.__dict__))
        _grava_json(self.pasta / ARQ_CORRECOES, s.estado())

    def carregar(self, progress=None):
        """Recarrega do disco (equivale a abrir_existente)."""
        return self.abrir_existente(progress)

    def registrar(self, evento, **dados):
        arq = self.pasta / ARQ_HISTORICO
        try:
            hist = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else []
        except (OSError, ValueError):
            hist = []
        hist.append(dict(data=time.strftime("%Y-%m-%d %H:%M:%S"), evento=evento, **dados))
        _grava_json(arq, hist)
