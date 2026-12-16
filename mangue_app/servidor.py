"""Servidor local (FastAPI). Escuta so em 127.0.0.1. Todas as rotas da API ficam sob /api; erros em portugues, em JSON
{"erro": mensagem}, com o codigo HTTP adequado e nunca com stack trace (o detalhe tecnico vai para o registro do servidor).

Tarefas longas (abrir nuvem, solo, deteccao) rodam em segundo plano: a rota devolve 202 {"tarefa": id} e o estado sai em
GET /api/tarefa/{id} -> {estado: na_fila|executando|concluida|erro, progresso: 0..1, mensagem, resultado, codigo}.
O formato das rotas binarias esta em FORMATO.md."""
import json
import logging
import math
import mimetypes
import os
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Literal, Optional
from urllib.parse import unquote

import numpy as np
from fastapi import Body, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .exportar import MSG_SEM_ARVORES, arvores_ativas, exportar as exporta_parcela, nome_seguro
from .projeto import Projeto, id_do_projeto
from .recorte_arquivo import salvar_recorte_laz
from .sessao import ErroSessao, SPECIES, CONDS, MSG_ZERO_FUSTES
from tls_mangue.e57_stream import listar_scans, escolher_scans, tem_cor, tem_intensidade
from tls_mangue.leitura import dentro_de
from tls_mangue import __version__ as VERSAO

log = logging.getLogger("mangue_app")

HOST = "127.0.0.1"
PORTA_PADRAO = 8765
LIMITE_AMOSTRA = int(os.environ.get("MANGUE_AMOSTRA_MAX", 3_000_000))  # maximo de pontos que a tela recebe de uma vez
FORMATOS = (".las", ".laz", ".e57", ".xyz", ".pts", ".txt", ".csv")
MODOS = ("altura", "altura_norm", "rgb", "intensidade", "arvore", "classe")
WEB = Path(__file__).resolve().parent / "web"
FORMATOS_SELETOR = (".e57", ".las", ".laz", ".xyz", ".pts", ".csv")
LIMITE_LISTA = 3000  # maximo de itens devolvidos por pasta no seletor de arquivos


def fixa_mimetypes():
    """No Windows o tipo MIME vem do registro do sistema e pode sair text/plain para .js: o navegador bloquearia os modulos ES."""
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("text/javascript", ".mjs")
    mimetypes.add_type("text/css", ".css")


class ErroApi(Exception):
    def __init__(self, codigo, mensagem):
        super().__init__(mensagem)
        self.codigo, self.mensagem = codigo, mensagem


def limpa(o):
    """Converte numpy e NaN/inf em tipos do JSON (JSON nao tem NaN)."""
    if isinstance(o, dict):
        return {str(k): limpa(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, (list, tuple)):
        return [limpa(v) for v in o]
    if isinstance(o, np.ndarray):
        return limpa(o.tolist())
    if isinstance(o, np.generic):
        return limpa(o.item())
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    return o


# ---------------------------------------------------------------- porta

def escolher_porta(preferida=PORTA_PADRAO):
    """Liga um socket em 127.0.0.1 na porta preferida; se estiver ocupada, numa porta livre qualquer.
    Devolve o socket ja ligado (o uvicorn o usa, entao nao ha corrida entre escolher a porta e abri-la)."""
    for porta in ([preferida] if preferida else []) + [0]:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind((HOST, porta))
            return s
        except OSError:
            s.close()
    raise OSError("Nao foi possivel abrir uma porta local.")


# ---------------------------------------------------------------- estado

class Estado:
    def __init__(self, projetos=None, nuvem_inicial=None):
        self.projeto = None
        self.tarefas = {}
        self.trava = threading.RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mangue")
        self.projetos = Path(projetos or os.environ.get("MANGUE_PROJETOS") or Path.home() / "MangueTLS_projetos")
        self.nuvem_inicial = nuvem_inicial

    # ---- tarefas em segundo plano
    def ativa(self):
        return next((t for t in self.tarefas.values() if t["estado"] in ("na_fila", "executando")), None)

    def exige_livre(self):
        t = self.ativa()
        if t:
            raise ErroApi(409, f"Aguarde: ainda esta em andamento \"{t['titulo']}\" ({int(100 * t['progresso'])}%).")

    def lancar(self, titulo, fn):
        with self.trava:
            self.exige_livre()
            tid = uuid.uuid4().hex[:10]
            self.tarefas[tid] = dict(id=tid, titulo=titulo, estado="na_fila", progresso=0.0, mensagem=titulo, resultado=None, codigo=None)
            self.executor.submit(self._roda, tid, fn)
        return tid

    def _roda(self, tid, fn):
        t = self.tarefas[tid]

        def progresso(f, msg=""):
            t["progresso"] = float(min(max(f, 0.0), 1.0))
            if msg:
                t["mensagem"] = msg

        t["estado"] = "executando"
        try:
            res = fn(progresso)
            t.update(resultado=limpa(res), progresso=1.0, mensagem="Concluido", estado="concluida")
        except (ErroSessao, ErroApi) as e:
            log.warning("Tarefa %s (%s) falhou: %s", tid, t["titulo"], getattr(e, "mensagem", None) or e)
            t.update(estado="erro", codigo=getattr(e, "codigo", 422), mensagem=getattr(e, "mensagem", None) or str(e))
        except MemoryError:
            log.error("Tarefa %s (%s): faltou memoria", tid, t["titulo"])
            t.update(estado="erro", codigo=507, mensagem="Faltou memoria. Feche outros programas ou use um voxel maior.")
        except Exception:
            log.exception("Falha na tarefa %s (%s)", tid, t["titulo"])
            t.update(estado="erro", codigo=500, mensagem=f"Erro interno em \"{t['titulo']}\". O detalhe tecnico esta no registro do servidor.")

    def exige_projeto(self):
        if self.projeto is None:
            raise ErroApi(409, "Nenhum projeto aberto. Abra uma nuvem primeiro.")
        return self.projeto

    def fechar(self):
        with self.trava:
            if self.projeto is not None:
                self.projeto.fechar()

    def salva(self, evento=None, **dados):
        p = self.exige_projeto()
        p.salvar()
        if evento:
            p.registrar(evento, **dados)


# ---------------------------------------------------------------- modelos de entrada

class AbrirIn(BaseModel):
    nuvem: Optional[str] = None
    pasta: Optional[str] = None
    voxel: float = Field(0.02, gt=0.0, le=0.5)
    camadas: Optional[List[int]] = None  # scans do E57 a ler (None = escolha automatica)
    reler: bool = False  # descarta o cache do projeto e le o arquivo de novo


class RegistroIn(BaseModel):
    evento: str = Field(pattern=r"^[\w.-]{1,64}$")  # sem espaco nem quebra de linha: nao forja linha no log.txt
    segundos: float


class RecorteIn(BaseModel):
    cx: Optional[float] = None
    cy: Optional[float] = None
    w: Optional[float] = None
    h: Optional[float] = None
    ang: float = 0.0
    cantos: Optional[List[List[float]]] = None  # 4 cantos [[x, y], ...] em ordem (quadrilatero exato, ex.: CSV da parcela)
    poligono: Optional[List[List[float]]] = None  # poligono desenhado: 3 a 500 vertices [[x, y], ...]
    coordenadas: Literal["local", "utm"] = "local"


class ArvoreIn(BaseModel):
    sp: Optional[Literal[tuple(SPECIES)]] = None
    cond: Optional[Literal[tuple(CONDS)]] = None
    deleted: Optional[bool] = None


class LoteIn(BaseModel):
    ids: List[int]
    sp: Optional[Literal[tuple(SPECIES)]] = None
    cond: Optional[Literal[tuple(CONDS)]] = None
    deleted: Optional[bool] = None


class JuntarIn(BaseModel):
    ids: List[int]


class SepararIn(BaseModel):
    id: int


class NovaArvoreIn(BaseModel):
    x: float
    y: float
    h: float = Field(1.3, gt=0.0, le=10.0)
    dbh_manual: Optional[float] = Field(None, gt=0.0, le=300.0)


class RemedirIn(BaseModel):
    h: float = Field(1.3, gt=0.0, le=10.0)


class ExportarIn(BaseModel):
    planilha: Optional[str] = None  # planilha de campo (.xlsx ou .csv), opcional: traz a comparacao parcela a parcela no relatorio
    aba: Optional[str] = None


# ---------------------------------------------------------------- binario

def _quantiza(v, lo, hi):
    if hi <= lo:
        return np.zeros(len(v), np.uint8)
    return np.clip((v - lo) / (hi - lo) * 255.0, 0, 255).astype(np.uint8)


def _empacota(sess, xyz, valores, modo, total, n_pedido, so_recorte=False):
    xyz = np.ascontiguousarray(xyz, dtype="<f4")
    valores = np.ascontiguousarray(valores, dtype=np.uint8)  # modo rgb: (n, 3), intercalado r g b
    n = len(xyz)
    ext = (sess.raw.max(0) - sess.raw.min(0)).tolist() if sess.raw is not None and len(sess.raw) else [0, 0, 0]
    campos, tipos = (["x", "y", "z", "r", "g", "b"], ["f4"] * 3 + ["u1"] * 3) if modo == "rgb" else (["x", "y", "z", "valor"], ["f4"] * 3 + ["u1"])
    cab = dict(n=n, campos=campos, tipos=tipos, modo=modo, extent=ext,
               origin=sess.origin.tolist(), total=int(total), limite=LIMITE_AMOSTRA)
    if so_recorte:
        cab["so_recorte"] = True
    return Response(content=json.dumps(limpa(cab)).encode("utf-8") + b"\n" + xyz.tobytes() + valores.tobytes(),
                    media_type="application/octet-stream")


def _valores(sess, xyz, modo, zlim, idx=None):
    """idx: indices de sess.raw dos pontos de xyz; so os modos rgb e intensidade precisam deles."""
    if modo == "rgb":
        if sess.rgb is None:
            raise ErroApi(400, "Este arquivo não tem cor.")
        return sess.rgb[idx]
    if modo == "intensidade":
        if sess.inten is None:
            raise ErroApi(400, "Este arquivo não tem intensidade.")
        return (sess.inten[idx] >> 8).astype(np.uint8)
    if modo == "altura":
        return _quantiza(xyz[:, 2], *zlim)
    if modo == "altura_norm":  # altura acima do solo (0 a 20 m); sem MDT calculado, cai para zeros
        if sess.dtm is None:
            return np.zeros(len(xyz), np.uint8)
        return _quantiza(xyz[:, 2] - sess.dtm(xyz[:, 0], xyz[:, 1]), 0.0, 20.0)
    if modo == "arvore":  # 0 = sem arvore; 1..255 = numero da arvore (volta ao 1 depois de 255)
        v = np.zeros(len(xyz), np.uint8)
        for s in sess.stems:
            if s.get("deleted"):
                continue
            r = max(0.15, 2.5 * float(s.get("_r", 0.05)))
            m = (np.hypot(xyz[:, 0] - s["x"], xyz[:, 1] - s["y"]) <= r) & (xyz[:, 2] >= 0)
            v[m] = (int(s["stem_id"]) - 1) % 255 + 1
        return v
    return np.zeros(len(xyz), np.uint8)  # classe: a separacao de classes ainda nao existe (Tarefa 8)


def _escolhe(n_total, n, semente=0):
    rng = np.random.default_rng(semente)
    return np.sort(rng.choice(n_total, n, replace=False))


# ---------------------------------------------------------------- app

def criar_app(projetos=None, nuvem_inicial=None):
    fixa_mimetypes()
    estado = Estado(projetos, nuvem_inicial)

    @asynccontextmanager
    async def vida(app):
        yield
        estado.fechar()

    app = FastAPI(title="MangueTLS", docs_url=None, redoc_url=None, openapi_url=None, lifespan=vida)
    app.state.estado = estado

    # ---- erros: portugues, JSON, sem stack trace
    @app.exception_handler(ErroApi)
    async def _erro_api(request, e):
        return JSONResponse(status_code=e.codigo, content=dict(erro=e.mensagem))

    @app.exception_handler(ErroSessao)
    async def _erro_sessao(request, e):
        return JSONResponse(status_code=e.codigo, content=dict(erro=str(e)))

    @app.exception_handler(RequestValidationError)
    async def _erro_validacao(request, e):
        campos = sorted({str(x["loc"][-1]) for x in e.errors() if x.get("loc")})
        return JSONResponse(status_code=422, content=dict(erro="Valor invalido em: " + (", ".join(campos) or "o pedido") + ". Confira os dados enviados."))

    @app.exception_handler(StarletteHTTPException)
    async def _erro_http(request, e):
        msg = {404: "Recurso nao encontrado.", 405: "Metodo nao permitido para este endereco."}.get(e.status_code, "Pedido invalido.")
        return JSONResponse(status_code=e.status_code, content=dict(erro=msg))

    @app.exception_handler(Exception)
    async def _erro_geral(request, e):
        log.error("Erro nao tratado em %s %s", request.method, request.url.path, exc_info=e)
        return JSONResponse(status_code=500, content=dict(erro="Erro interno do servidor. O detalhe tecnico esta no registro do servidor."))

    # ---- utilitarios
    def sessao():
        return estado.exige_projeto().sessao

    def exige_solo(s):
        if s.xyz_n is None and not s.solo_pendente:
            raise ErroApi(409, "Rode o solo (MDT e altura) antes desta etapa.")

    def arvore_ou_404(s, sid):
        if sid < 1 or sid > len(s.stems):
            raise ErroApi(404, f"A arvore {sid} nao existe.")
        return s.stems[sid - 1]

    def linha(s, sid):
        t = s.tabela_revisao()
        return limpa(t[t.stem_id == sid].iloc[0].to_dict())

    def resumo_arvores(s):
        na, nf = s.contagem()
        return dict(n_arvores_ids=na, n_fustes=nf, texto_arvores=f"{na} árvores ({nf} fustes)")

    def prepara(request, s):
        """Cabecalhos das rotas que corrigem: X-Usuario (nome livre, opcional, em %-codificacao) vai em cada registro; X-Revisao (a
        revisao da lista que a aba tem) recusa a escrita de uma aba com lista velha (outra aba corrigiu no meio). Chamar com a trava."""
        rev = request.headers.get("x-revisao")
        if rev is not None:
            try:
                velha = int(rev) != s.rev
            except ValueError:
                velha = False
            if velha:
                raise ErroApi(409, "As árvores foram alteradas em outra aba (ou outra janela) desde que esta lista foi carregada. "
                                   "Nada foi gravado. A lista foi recarregada: confira e repita a correção.")
        s.usuario = unquote(request.headers.get("x-usuario", "")).strip()[:80]

    def descreve_recorte(s):
        c = s.corners()
        dentro = int(s.mask(s.raw).sum()) if s.raw is not None else 0
        return limpa(dict(s.crop, poligono=s.crop.get("poligono"), area_m2=s.area(), cantos=c.tolist(), pontos_dentro=dentro,
                          arvores_desatualizadas=s.arvores_desatualizadas, aviso_arvores=s.aviso_arvores()))

    @app.middleware("http")
    async def _revisao(request, call_next):
        resp = await call_next(request)
        p = estado.projeto
        if p is not None and request.url.path.startswith("/api/"):
            resp.headers["X-Revisao"] = str(p.sessao.rev)
        return resp

    # ---- projeto
    @app.get("/api/inicio")
    def inicio():
        return dict(nuvem=estado.nuvem_inicial, projetos=str(estado.projetos), limite_amostra=LIMITE_AMOSTRA, formatos=list(FORMATOS))

    @app.post("/api/projeto/abrir", status_code=202)
    def projeto_abrir(dados: AbrirIn):
        if dados.nuvem:
            nuvem = Path(dados.nuvem).expanduser()
            if not nuvem.exists():
                raise ErroApi(404, f"Arquivo da nuvem nao encontrado: {nuvem}")
            if nuvem.suffix.lower() not in FORMATOS:
                raise ErroApi(400, f"Formato nao suportado: {nuvem.suffix or '(sem extensao)'}. Use E57, LAS, LAZ, XYZ, PTS, TXT ou CSV.")
            pasta = Path(dados.pasta).expanduser() if dados.pasta else estado.projetos / nuvem.stem
        elif dados.pasta:
            nuvem, pasta = None, Path(dados.pasta).expanduser()
            if Projeto.le_parametros(pasta) is None:
                raise ErroApi(404, f"A pasta {pasta} nao e um projeto do MangueTLS. Informe a nuvem para criar o projeto.")
        else:
            raise ErroApi(422, "Informe a nuvem (ou a pasta de um projeto existente).")

        atual = estado.projeto
        Projeto(pasta).checar_bloqueio(atual._token if atual is not None and atual.pasta.resolve() == pasta.resolve() else None)

        def trabalho(progresso):
            with estado.trava:
                antigo = estado.projeto
                if antigo is not None and antigo.pasta.resolve() == pasta.resolve():
                    antigo.fechar()  # reabrir o mesmo projeto nesta sessao e permitido
                    estado.projeto = None
                    antigo = None
            novo = Projeto(pasta)
            if nuvem is None:
                novo.abrir_existente(progresso)
            else:
                novo.abrir(nuvem, dados.voxel, progresso, camadas=dados.camadas, reler=dados.reler)
            with estado.trava:
                if estado.projeto is not None:
                    estado.projeto.fechar()
                estado.projeto = novo
            s = novo.sessao
            return dict(id=novo.id, pasta=str(novo.pasta), n=int(len(s.raw)), n_tela=int(len(s.disp)), extent=(s.raw.max(0) - s.raw.min(0)).tolist(),
                        origin=s.origin.tolist(), recorte=s.crop, n_arvores=len(s.stems), reaberto=bool(s.stems), **novo.info_carga)

        tid = estado.lancar("Abrir a nuvem", trabalho)
        return dict(id=id_do_projeto(pasta), tarefa=tid)

    # ---- nuvem
    @app.get("/api/nuvem/camadas")
    def nuvem_camadas(caminho: str):
        """Camadas (scans) do E57 antes de abrir: para escolher quais ler. Outros formatos nao tem camadas."""
        arq = Path(caminho).expanduser()
        if not arq.exists():
            raise ErroApi(404, f"Arquivo da nuvem nao encontrado: {arq}")
        vazio = dict(camadas=[], sugeridas=[])
        if arq.suffix.lower() != ".e57":
            return vazio
        try:
            scans = listar_scans(str(arq))
        except Exception as e:  # o leitor tambem cai no pacote e57 nesse caso: o arquivo abre, so sem escolha de camadas
            log.warning("camadas: nao foi possivel listar os scans de %s: %s", arq, e)
            return vazio
        dentro = dentro_de(scans)
        camadas = [dict(i=sc["i"], nome=sc["nome"], n=sc["n"], pose=bool(sc["pose"]), cor=tem_cor(sc),
                        intensidade=tem_intensidade(sc), dentro_de=d) for sc, d in zip(scans, dentro)]
        return dict(camadas=camadas, sugeridas=escolher_scans(scans))

    @app.get("/api/nuvem/amostra")
    def nuvem_amostra(n: int = LIMITE_AMOSTRA, modo: str = "altura", recorte: int = 0):
        s = sessao()
        if modo not in MODOS:
            raise ErroApi(400, f"Modo desconhecido: {modo}. Use: {', '.join(MODOS)}.")
        n = max(1, min(int(n), LIMITE_AMOSTRA))
        zlim = (float(s.raw[:, 2].min()), float(s.raw[:, 2].max()))
        if recorte:  # so os pontos dentro do recorte, sorteados como a tela se passarem de n
            dentro = np.flatnonzero(s.mask(s.raw))
            idx = dentro[s._indices_tela(len(dentro), n)]
            return _empacota(s, s.raw[idx], _valores(s, s.raw[idx], modo, zlim, idx), modo, len(dentro), n, so_recorte=True)
        xyz, idx = s.disp, s.disp_idx if modo in ("rgb", "intensidade") else None  # idx so serve a cor e a intensidade
        if len(xyz) > n:
            sel = _escolhe(len(xyz), n)
            xyz, idx = xyz[sel], (idx[sel] if idx is not None else None)
        return _empacota(s, xyz, _valores(s, xyz, modo, zlim, idx), modo, len(s.raw), n)

    @app.get("/api/nuvem/regiao")
    def nuvem_regiao(x0: float, y0: float, x1: float, y1: float, n: int = LIMITE_AMOSTRA, modo: str = "altura", recorte: int = 0):
        s = sessao()
        if modo not in MODOS:
            raise ErroApi(400, f"Modo nao disponivel para regiao: {modo}.")
        n = max(1, min(int(n), LIMITE_AMOSTRA))
        xa, xb, ya, yb = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        m = (s.raw[:, 0] >= xa) & (s.raw[:, 0] <= xb) & (s.raw[:, 1] >= ya) & (s.raw[:, 1] <= yb)
        if recorte:  # tela mostrando so o recorte: o detalhe tambem so traz pontos de dentro dele (retangulo visivel E recorte)
            cand = np.flatnonzero(m)
            m = np.zeros(len(s.raw), bool)
            m[cand[s.mask(s.raw[cand])]] = True
        idx = np.flatnonzero(m)
        total = len(idx)
        if total > n:
            idx = idx[_escolhe(total, n)]
        xyz = s.raw[idx]
        return _empacota(s, xyz, _valores(s, xyz, modo, (float(s.raw[:, 2].min()), float(s.raw[:, 2].max())), idx), modo, total, n,
                         so_recorte=bool(recorte))

    # ---- recorte
    @app.post("/api/registro", status_code=204)
    def registro(dados: RegistroIn):
        """Tempos medidos no navegador (ex.: amostra_na_tela) vao para o log.txt do projeto."""
        log.info("cliente evento=%s s=%.2f", dados.evento, dados.segundos)
        return Response(status_code=204)

    @app.post("/api/recorte")
    def recorte(d: RecorteIn, request: Request):
        estado.exige_livre()
        p = estado.exige_projeto()
        s = p.sessao
        with estado.trava:
            prepara(request, s)
            if d.cantos is not None or d.poligono is not None:
                pts = d.cantos if d.cantos is not None else d.poligono
                if d.cantos is not None and len(pts) != 4:
                    raise ErroApi(422, "Informe exatamente 4 cantos [x, y] para o recorte.")
                c = np.array(pts, float) if all(len(v) == 2 for v in pts) else None
                if c is None:
                    raise ErroApi(422, "Cada vertice do recorte precisa ter [x, y].")
                if d.coordenadas == "utm":
                    c = c - s.origin[:2]
                s.definir_poligono(c)
            elif None in (d.cx, d.cy, d.w, d.h):
                raise ErroApi(422, "Informe o recorte por centro, largura, altura e angulo (cx, cy, w, h, ang), por 4 cantos ou por um poligono.")
            else:
                cx, cy = d.cx, d.cy
                if d.coordenadas == "utm":
                    cx, cy = cx - s.origin[0], cy - s.origin[1]
                s.definir_recorte(cx, cy, d.w, d.h, d.ang)
            estado.salva("recorte", **s.crop)
            return descreve_recorte(s)

    @app.get("/api/recorte/sugestao")
    def recorte_sugestao(area_m2: float = 225.0, quadrado: bool = True):
        s = sessao()
        if area_m2 <= 0:
            raise ErroApi(422, "A area do recorte precisa ser maior que zero.")
        anterior = dict(s.crop)
        try:
            s.sugerir_recorte(area_m2, quadrado)
            return descreve_recorte(s)
        finally:
            s.crop = anterior  # so propoe: quem aplica e o POST /api/recorte

    @app.post("/api/recorte/salvar", status_code=202)
    def recorte_salvar(_: Optional[dict] = Body(None)):
        """Grava o recorte aplicado em <pasta>/exportacao/<projeto>_recorte.laz, relendo o arquivo original (resolucao total)."""
        estado.exige_livre()
        p = estado.exige_projeto()
        s = p.sessao
        if not p.nuvem or not Path(p.nuvem).exists():
            raise ErroApi(404, f"Arquivo da nuvem nao encontrado: {p.nuvem}. O recorte e salvo a partir do arquivo original.")
        poligono, origem = s.corners().copy(), s.origin.copy()
        camadas = (s.info_leitura or {}).get("camadas")
        destino = p.pasta / "exportacao" / f"{nome_seguro(Path(p.nuvem).stem)}_recorte.laz"

        def trabalho(progresso):
            progresso(0.0, "Salvando o recorte")
            res = salvar_recorte_laz(Path(p.nuvem), destino, poligono, origem, camadas, progresso)
            p.registrar("salvar_recorte", n=res["n"], arquivo=destino.name)
            return res

        return dict(tarefa=estado.lancar("Salvar recorte", trabalho))

    # ---- solo e deteccao
    @app.post("/api/solo", status_code=202)
    def solo(_: Optional[dict] = Body(None)):
        estado.exige_livre()
        p = estado.exige_projeto()

        def trabalho(progresso):
            rep = p.sessao.solo(progresso)
            p.salvar()
            p.registrar("solo", pontos=int(len(p.sessao.xyz_n)))
            return dict(relatorio=rep, **p.sessao.resumo_solo())

        return dict(tarefa=estado.lancar("Solo e altura", trabalho))

    @app.post("/api/detectar", status_code=202)
    def detectar(_: Optional[dict] = Body(None)):
        estado.exige_livre()
        p = estado.exige_projeto()
        if p.sessao.xyz_n is None:
            raise ErroApi(409, "Rode o solo (MDT e altura) antes de detectar os troncos.")

        def trabalho(progresso):
            rep = p.sessao.detectar(progresso)
            n = len(p.sessao.stems)
            p.salvar()
            p.registrar("detectar", n=n)
            if n == 0:
                raise ErroSessao(MSG_ZERO_FUSTES, 422)
            return dict(n_arvores=n, relatorio=rep)

        return dict(tarefa=estado.lancar("Deteccao de fustes e DAP", trabalho))

    @app.post("/api/classificar", status_code=202)
    def classificar(_: Optional[dict] = Body(None)):
        """Classifica os pontos do recorte (solo, tronco, raiz, outro). Roda fora da trava de leitura, com progresso, como o solo."""
        estado.exige_livre()
        p = estado.exige_projeto()
        if p.sessao.xyz_n is None and not p.sessao.solo_pendente:
            raise ErroApi(409, "Rode o solo (MDT e altura) antes de classificar os pontos.")

        def trabalho(progresso):
            res = p.sessao.classificar(progresso)
            p.registrar("classificar", **res["contagem"])
            return res

        return dict(tarefa=estado.lancar("Classificacao dos pontos", trabalho))

    @app.get("/api/classes_amostra")
    def classes_amostra(n: int = LIMITE_AMOSTRA):
        """Amostra dos pontos do recorte com a classe de cada um (modo classe: 1 outro, 2 solo, 3 tronco, 4 raiz). Exige POST /api/classificar antes."""
        s = sessao()
        cls = s.classe
        if cls is None:
            raise ErroApi(409, "Classifique os pontos antes (as correcoes, o recorte ou o solo mudaram desde a ultima classificacao).")
        n = max(1, min(int(n), LIMITE_AMOSTRA))
        idx = np.arange(len(cls)) if len(cls) <= n else _escolhe(len(cls), n)
        return _empacota(s, s.xyz_ground[idx], cls[idx], "classe", len(cls), n)

    @app.get("/api/raizes")
    def raizes():
        """Geometria dos rizoforos (exploratorio) dos fustes nao removidos; lista vazia em projeto sem rizoforos."""
        s = sessao()
        return limpa(dict(exploratorio=True, n=len(s.raizes_para_tela()), raizes=s.raizes_para_tela()))

    @app.get("/api/tarefa/{tid}")
    def tarefa(tid: str):
        t = estado.tarefas.get(tid)
        if t is None:
            raise ErroApi(404, "Tarefa nao encontrada.")
        return {k: t[k] for k in ("id", "titulo", "estado", "progresso", "mensagem", "resultado", "codigo")}

    # ---- arvores
    @app.get("/api/arvores")
    def arvores(ordenar: Optional[str] = None, ordem: Literal["asc", "desc"] = "asc"):
        """Tabela de revisao. Cada arvore traz os indicadores de qualidade: arc_deg (arco coberto), circle_rmse_cm (erro do circulo)
        e raiz (DAP medido acima da zona de raiz); `ordenar` aceita qualquer um deles e as demais colunas da lista."""
        s = sessao()
        try:
            t = s.tabela_revisao(ordenar, ordem)
        except ErroSessao as e:
            raise ErroApi(422, "Parametro ordenar invalido. " + str(e))
        reg = limpa(t.to_dict(orient="records"))
        return dict(n=len(reg), rev=s.rev, desatualizadas=s.arvores_desatualizadas, aviso=s.aviso_arvores(), arvores=reg)

    @app.patch("/api/arvores/{sid}")
    def arvore_editar(sid: int, d: ArvoreIn, request: Request):
        estado.exige_livre()
        s = sessao()
        arvore_ou_404(s, sid)
        mudancas = {k: v for k, v in d.model_dump().items() if v is not None}
        if not mudancas:
            raise ErroApi(422, "Informe a especie (sp), a condicao (cond) ou a remocao (deleted).")
        with estado.trava:
            prepara(request, s)
            s.set_attr(sid, **mudancas)
            estado.salva()
        return linha(s, sid)

    @app.patch("/api/arvores")
    def arvore_editar_lote(d: LoteIn, request: Request):
        """Mesma correcao para varias arvores (selecao com o laco), em um passo de desfazer."""
        estado.exige_livre()
        s = sessao()
        if not d.ids:
            raise ErroApi(422, "Nenhuma arvore selecionada.")
        for i in d.ids:
            arvore_ou_404(s, i)
        mudancas = {k: v for k, v in d.model_dump(exclude={"ids"}).items() if v is not None}
        if not mudancas:
            raise ErroApi(422, "Informe a especie (sp), a condicao (cond) ou a remocao (deleted).")
        with estado.trava:
            prepara(request, s)
            n = s.set_attr_lote(sorted(set(d.ids)), **mudancas)
            estado.salva()
        return dict(n=n, selecionadas=len(set(d.ids)))

    @app.post("/api/arvores", status_code=201)
    def arvore_adicionar(d: NovaArvoreIn, request: Request):
        estado.exige_livre()
        s = sessao()
        exige_solo(s)
        with estado.trava:
            prepara(request, s)
            novo = s.adicionar(d.x, d.y, d.h, d.dbh_manual)
            if novo is None:
                raise ErroApi(422, "Nao foi possivel ajustar um tronco nesse ponto (poucos pontos ou arco menor que 90 graus). "
                                   "Tente outra altura, clique mais perto do tronco ou informe o DAP manual.")
            estado.salva()
        return linha(s, novo["stem_id"])

    @app.post("/api/arvores/{sid}/remedir")
    def arvore_remedir(sid: int, request: Request, d: RemedirIn = RemedirIn()):
        estado.exige_livre()
        s = sessao()
        exige_solo(s)
        arvore_ou_404(s, sid)
        with estado.trava:
            prepara(request, s)
            r = s.remedir(sid, d.h)
            if r is None:
                raise ErroApi(422, f"Nao foi possivel medir o DAP da arvore {sid} a {d.h:.2f} m (poucos pontos ou arco menor que 90 graus). Tente outra altura.")
            estado.salva()
        return dict(medida=limpa(r), arvore=linha(s, sid))

    @app.post("/api/juntar")
    def arvore_juntar(d: JuntarIn, request: Request):
        """Junta fustes em uma arvore so (todos recebem o menor arvore_id). Um passo de desfazer."""
        estado.exige_livre()
        s = sessao()
        ids = sorted(set(d.ids))
        if len(ids) < 2:
            raise ErroApi(422, "Escolha pelo menos dois troncos para juntar.")
        for i in ids:
            arvore_ou_404(s, i)
        with estado.trava:
            prepara(request, s)
            s.juntar(ids)
            estado.salva()
        return dict(arvores=limpa(s.tabela_revisao().to_dict(orient="records")), rev=s.rev, **resumo_arvores(s))

    @app.post("/api/separar")
    def arvore_separar(d: SepararIn, request: Request):
        """Faz do fuste uma arvore propria (arvore_id novo = max+1). Um passo de desfazer."""
        estado.exige_livre()
        s = sessao()
        arvore_ou_404(s, d.id)
        with estado.trava:
            prepara(request, s)
            s.separar(d.id)
            estado.salva()
        return dict(arvores=limpa(s.tabela_revisao().to_dict(orient="records")), rev=s.rev, **resumo_arvores(s))

    @app.post("/api/desfazer")
    def desfazer(request: Request, _: Optional[dict] = Body(None)):
        estado.exige_livre()
        s = sessao()
        with estado.trava:
            prepara(request, s)
            acao = s.desfazer()
            if acao is None:
                raise ErroApi(409, "Nao ha nada para desfazer.")
            estado.salva()
        return dict(desfeita=limpa(acao), n_arvores=len(s.stems), recorte=descreve_recorte(s))

    @app.get("/api/resumo")
    def resumo():
        s = sessao()
        return limpa(dict(area_m2=s.area(), n_arvores=len(s.stems), **resumo_arvores(s), **s.resumo()))

    @app.post("/api/exportar", status_code=202)
    def exportar(d: ExportarIn = ExportarIn()):
        estado.exige_livre()
        p = estado.exige_projeto()
        if not arvores_ativas(p.sessao):
            raise ErroApi(409, MSG_SEM_ARVORES)
        planilha = (d.planilha or "").strip().strip("\"'") or None
        nome = nome_seguro(Path(p.nuvem).stem if p.nuvem else p.pasta.name)

        def trabalho(progresso):
            res = exporta_parcela(p.sessao, p.pasta / "exportacao", nome, planilha, d.aba, progresso)
            p.registrar("exportar", n=res["n_arvores"], pasta=res["pasta"], planilha=bool(planilha))
            return res

        return dict(tarefa=estado.lancar("Relatorio e exportacao", trabalho))

    def raiz_arquivos():
        return Path(os.environ.get("MANGUE_RAIZ_ARQUIVOS") or Path.home()).resolve()

    def dentro(raiz, p):
        try:
            p.relative_to(raiz)
            return True
        except ValueError:
            return False

    @app.get("/api/exportacao/{caminho:path}")
    def exportacao_arquivo(caminho: str):
        """Serve um arquivo da pasta de exportacao do projeto aberto (PDF e HTML abrem no navegador; os demais baixam)."""
        p = estado.exige_projeto()
        base = (p.pasta / "exportacao").resolve()
        alvo = (base / caminho).resolve()
        if not dentro(base, alvo) or not alvo.is_file():
            raise ErroApi(404, "Arquivo de exportacao nao encontrado. Gere o relatorio de novo no passo 6.")
        if alvo.suffix.lower() in (".pdf", ".html", ".png"):
            return FileResponse(str(alvo))
        return FileResponse(str(alvo), filename=alvo.name)

    # ---- seletor de arquivos e projetos recentes
    trava_janela = threading.Lock()

    @app.post("/api/escolher-arquivo")
    def escolher_arquivo_nativo(dados: dict):
        """Abre a janela "Abrir arquivo" do sistema e devolve o caminho escolhido ({"caminho": None} se cancelou)."""
        from .escolher import escolher_arquivo, IndisponivelErro
        if not trava_janela.acquire(blocking=False):
            raise ErroApi(409, "Ja existe uma janela de escolha de arquivo aberta. Procure por ela atras do navegador.")
        try:
            caminho = escolher_arquivo(str(dados.get("tipo") or "nuvem"), dados.get("inicial") or str(Path.home()))
        except IndisponivelErro as e:
            raise ErroApi(501, str(e) + " Digite o caminho do arquivo no campo de texto.")
        finally:
            trava_janela.release()
        return dict(caminho=caminho)

    @app.get("/api/arquivos")
    def arquivos(pasta: Optional[str] = None):
        """Lista as subpastas e os arquivos de nuvem de uma pasta. So navega dentro da pasta do usuario: '..', caminhos absolutos de fora
        e links simbolicos que saem dela sao recusados."""
        raiz = raiz_arquivos()
        if pasta and pasta.strip():
            pedido = Path(pasta.strip()).expanduser()
            alvo = (pedido if pedido.is_absolute() else raiz / pedido).resolve()
        else:
            alvo = raiz
        if not dentro(raiz, alvo):
            raise ErroApi(403, "So e possivel navegar dentro da pasta do usuario. Para usar um arquivo de outro lugar, copie-o para uma pasta do usuario.")
        if not alvo.is_dir():
            raise ErroApi(404, f"Pasta nao encontrada: {alvo}")
        pastas, arqs = [], []
        try:
            itens = sorted(alvo.iterdir(), key=lambda q: q.name.lower())
        except PermissionError:
            raise ErroApi(403, f"Sem permissao para abrir a pasta {alvo}.")
        for q in itens:
            if q.name.startswith(".") or len(pastas) + len(arqs) >= LIMITE_LISTA:
                continue
            try:
                r = q.resolve()
                if not dentro(raiz, r):
                    continue  # atalho que aponta para fora do diretorio do usuario
                if q.is_dir():
                    pastas.append(dict(nome=q.name, caminho=str(q)))
                elif q.is_file() and q.suffix.lower() in FORMATOS_SELETOR:
                    arqs.append(dict(nome=q.name, caminho=str(q), tamanho=q.stat().st_size))
            except OSError:
                continue
        return dict(pasta=str(alvo), acima=str(alvo.parent) if alvo != raiz else None, raiz=str(raiz), pastas=pastas, arquivos=arqs,
                    formatos=[f[1:] for f in FORMATOS_SELETOR])

    @app.get("/api/projetos")
    def projetos():
        """Projetos da pasta de projetos (cada subpasta com parametros.json), do mais recente para o mais antigo."""
        base = estado.projetos
        lista = []
        if base.is_dir():
            for q in base.iterdir():
                try:
                    par = Projeto.le_parametros(q) if q.is_dir() else None
                    if not par:
                        continue
                    n = 0
                    cor = q / "correcoes.json"
                    if cor.exists():
                        n = sum(1 for a in json.loads(cor.read_text(encoding="utf-8")).get("arvores", []) if not a.get("deleted"))
                    t = max((x.stat().st_mtime for x in (q / "parametros.json", cor) if x.exists()), default=0)
                    lista.append(dict(nome=q.name, pasta=str(q), nuvem=par.get("nuvem"), voxel=par.get("voxel"), n_arvores=n, id=id_do_projeto(q),
                                      modificado=time.strftime("%Y-%m-%d %H:%M", time.localtime(t)), _t=t))
                except (OSError, ValueError, ErroSessao):
                    continue
        lista.sort(key=lambda d: d["_t"], reverse=True)
        for d in lista:
            d.pop("_t")
        return dict(pasta=str(base), projetos=lista)

    if WEB.exists():
        class TelaSemCache(StaticFiles):
            """Arquivos da tela: o navegador revalida sempre (ETag continua valendo), para uma atualização não misturar versões."""
            async def get_response(self, path, scope):
                resp = await super().get_response(path, scope)
                resp.headers["Cache-Control"] = "no-cache"
                return resp

        # A tela fica sob /tela/<versao>/: o navegador nunca mistura modulos JS guardados de uma versao anterior com os desta
        # (a 0.3 os servia sem Cache-Control, e o navegador os guarda por heuristica). Com a versao no caminho, uma versao nova
        # e sempre um endereco novo.
        app.mount(f"/tela/{VERSAO}", TelaSemCache(directory=str(WEB), html=True), name="web")

        def _para_a_versao_atual(resto=""):
            return RedirectResponse(f"/tela/{VERSAO}/{resto}", status_code=307, headers={"Cache-Control": "no-store"})

        @app.get("/", include_in_schema=False)
        def raiz():
            return _para_a_versao_atual()

        @app.get("/tela/{versao}", include_in_schema=False)
        def tela_outra_versao_raiz(versao: str):
            return _para_a_versao_atual()

        @app.get("/tela/{versao}/{resto:path}", include_in_schema=False)
        def tela_outra_versao(versao: str, resto: str, request: Request):
            """Aba aberta de uma versao anterior (ou favorito antigo): vai para o mesmo arquivo da versao atual."""
            consulta = f"?{request.url.query}" if request.url.query else ""
            return _para_a_versao_atual(resto + consulta)
    return app
