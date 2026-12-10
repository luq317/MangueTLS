"""Servidor local (FastAPI). Escuta so em 127.0.0.1. Todas as rotas da API ficam sob /api; erros em portugues, em JSON
{"erro": mensagem}, com o codigo HTTP adequado e nunca com stack trace (o detalhe tecnico vai para o registro do servidor).

Tarefas longas (abrir nuvem, solo, deteccao) rodam em segundo plano: a rota devolve 202 {"tarefa": id} e o estado sai em
GET /api/tarefa/{id} -> {estado: na_fila|executando|concluida|erro, progresso: 0..1, mensagem, resultado, codigo}.
O formato das rotas binarias esta em FORMATO.md."""
import json
import logging
import math
import os
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Literal, Optional

import numpy as np
from fastapi import Body, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .projeto import Projeto, id_do_projeto
from .sessao import ErroSessao, SPECIES, CONDS

log = logging.getLogger("mangue_app")

HOST = "127.0.0.1"
PORTA_PADRAO = 8765
LIMITE_AMOSTRA = int(os.environ.get("MANGUE_AMOSTRA_MAX", 3_000_000))  # maximo de pontos que a tela recebe de uma vez
FORMATOS = (".las", ".laz", ".e57", ".xyz", ".pts", ".txt", ".csv")
MODOS = ("altura", "altura_norm", "rgb", "intensidade", "arvore", "classe")
WEB = Path(__file__).resolve().parent / "web"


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
            t.update(estado="erro", codigo=getattr(e, "codigo", 422), mensagem=getattr(e, "mensagem", None) or str(e))
        except MemoryError:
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


class NovaArvoreIn(BaseModel):
    x: float
    y: float
    h: float = Field(1.3, gt=0.0, le=10.0)
    dbh_manual: Optional[float] = Field(None, gt=0.0, le=300.0)


class RemedirIn(BaseModel):
    h: float = Field(1.3, gt=0.0, le=10.0)


# ---------------------------------------------------------------- binario

def _quantiza(v, lo, hi):
    if hi <= lo:
        return np.zeros(len(v), np.uint8)
    return np.clip((v - lo) / (hi - lo) * 255.0, 0, 255).astype(np.uint8)


def _empacota(sess, xyz, valores, modo, total, n_pedido):
    xyz = np.ascontiguousarray(xyz, dtype="<f4")
    valores = np.ascontiguousarray(valores, dtype=np.uint8)
    n = len(xyz)
    ext = (sess.raw.max(0) - sess.raw.min(0)).tolist() if sess.raw is not None and len(sess.raw) else [0, 0, 0]
    cab = dict(n=n, campos=["x", "y", "z", "valor"], tipos=["f4", "f4", "f4", "u1"], modo=modo, extent=ext,
               origin=sess.origin.tolist(), total=int(total), limite=LIMITE_AMOSTRA)
    return Response(content=json.dumps(limpa(cab)).encode("utf-8") + b"\n" + xyz.tobytes() + valores.tobytes(),
                    media_type="application/octet-stream")


def _valores(sess, xyz, modo, zlim):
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
        t = s.tabela()
        return limpa(t[t.stem_id == sid].iloc[0].to_dict())

    def descreve_recorte(s):
        c = s.corners()
        dentro = int(s.mask(s.raw).sum()) if s.raw is not None else 0
        return limpa(dict(s.crop, poligono=s.crop.get("poligono"), area_m2=s.area(), cantos=c.tolist(), pontos_dentro=dentro))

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
                novo.abrir(nuvem, dados.voxel, progresso)
            with estado.trava:
                if estado.projeto is not None:
                    estado.projeto.fechar()
                estado.projeto = novo
            s = novo.sessao
            return dict(id=novo.id, pasta=str(novo.pasta), n=int(len(s.raw)), n_tela=int(len(s.disp)), extent=(s.raw.max(0) - s.raw.min(0)).tolist(),
                        origin=s.origin.tolist(), recorte=s.crop, n_arvores=len(s.stems), reaberto=bool(s.stems))

        tid = estado.lancar("Abrir a nuvem", trabalho)
        return dict(id=id_do_projeto(pasta), tarefa=tid)

    # ---- nuvem
    @app.get("/api/nuvem/amostra")
    def nuvem_amostra(n: int = LIMITE_AMOSTRA, modo: str = "altura"):
        s = sessao()
        if modo not in MODOS:
            raise ErroApi(400, f"Modo desconhecido: {modo}. Use: {', '.join(MODOS)}.")
        if modo in ("rgb", "intensidade"):
            raise ErroApi(400, f"O modo \"{modo}\" ainda nao esta disponivel: a nuvem reduzida guarda so x, y e z.")
        n = max(1, min(int(n), LIMITE_AMOSTRA))
        xyz = s.disp
        if len(xyz) > n:
            xyz = xyz[_escolhe(len(xyz), n)]
        zmin, zmax = float(s.raw[:, 2].min()), float(s.raw[:, 2].max())
        return _empacota(s, xyz, _valores(s, xyz, modo, (zmin, zmax)), modo, len(s.raw), n)

    @app.get("/api/nuvem/regiao")
    def nuvem_regiao(x0: float, y0: float, x1: float, y1: float, n: int = LIMITE_AMOSTRA, modo: str = "altura"):
        s = sessao()
        if modo not in ("altura", "altura_norm", "arvore", "classe"):
            raise ErroApi(400, f"Modo nao disponivel para regiao: {modo}.")
        n = max(1, min(int(n), LIMITE_AMOSTRA))
        xa, xb, ya, yb = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        m = (s.raw[:, 0] >= xa) & (s.raw[:, 0] <= xb) & (s.raw[:, 1] >= ya) & (s.raw[:, 1] <= yb)
        xyz = s.raw[m]
        if len(xyz) > n:
            xyz = xyz[_escolhe(len(xyz), n)]
        return _empacota(s, xyz, _valores(s, xyz, modo, (float(s.raw[:, 2].min()), float(s.raw[:, 2].max()))), modo, int(m.sum()), n)

    # ---- recorte
    @app.post("/api/recorte")
    def recorte(d: RecorteIn):
        estado.exige_livre()
        p = estado.exige_projeto()
        s = p.sessao
        with estado.trava:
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
                raise ErroSessao("Nenhum fuste foi encontrado no recorte. Confira se o recorte esta sobre a parcela e se o solo esta certo.", 422)
            return dict(n_arvores=n, relatorio=rep)

        return dict(tarefa=estado.lancar("Deteccao de fustes e DAP", trabalho))

    @app.get("/api/tarefa/{tid}")
    def tarefa(tid: str):
        t = estado.tarefas.get(tid)
        if t is None:
            raise ErroApi(404, "Tarefa nao encontrada.")
        return {k: t[k] for k in ("id", "titulo", "estado", "progresso", "mensagem", "resultado", "codigo")}

    # ---- arvores
    @app.get("/api/arvores")
    def arvores():
        s = sessao()
        t = s.tabela()
        reg = limpa(t.to_dict(orient="records"))
        return dict(n=len(reg), arvores=reg)

    @app.patch("/api/arvores/{sid}")
    def arvore_editar(sid: int, d: ArvoreIn):
        estado.exige_livre()
        s = sessao()
        arvore_ou_404(s, sid)
        mudancas = {k: v for k, v in d.model_dump().items() if v is not None}
        if not mudancas:
            raise ErroApi(422, "Informe a especie (sp), a condicao (cond) ou a remocao (deleted).")
        with estado.trava:
            s.set_attr(sid, **mudancas)
            estado.salva()
        return linha(s, sid)

    @app.post("/api/arvores", status_code=201)
    def arvore_adicionar(d: NovaArvoreIn):
        estado.exige_livre()
        s = sessao()
        exige_solo(s)
        with estado.trava:
            novo = s.adicionar(d.x, d.y, d.h, d.dbh_manual)
            if novo is None:
                raise ErroApi(422, "Nao foi possivel ajustar um tronco nesse ponto (poucos pontos ou arco menor que 90 graus). "
                                   "Tente outra altura, clique mais perto do tronco ou informe o DAP manual.")
            estado.salva()
        return linha(s, novo["stem_id"])

    @app.post("/api/arvores/{sid}/remedir")
    def arvore_remedir(sid: int, d: RemedirIn = RemedirIn()):
        estado.exige_livre()
        s = sessao()
        exige_solo(s)
        arvore_ou_404(s, sid)
        with estado.trava:
            r = s.remedir(sid, d.h)
            if r is None:
                raise ErroApi(422, f"Nao foi possivel medir o DAP da arvore {sid} a {d.h:.2f} m (poucos pontos ou arco menor que 90 graus). Tente outra altura.")
            estado.salva()
        return dict(medida=limpa(r), arvore=linha(s, sid))

    @app.post("/api/desfazer")
    def desfazer(_: Optional[dict] = Body(None)):
        estado.exige_livre()
        s = sessao()
        with estado.trava:
            acao = s.desfazer()
            if acao is None:
                raise ErroApi(409, "Nao ha nada para desfazer.")
            estado.salva()
        return dict(desfeita=limpa(acao), n_arvores=len(s.stems), recorte=descreve_recorte(s))

    @app.get("/api/resumo")
    def resumo():
        s = sessao()
        return limpa(dict(area_m2=s.area(), n_arvores=len(s.stems), **s.resumo()))

    @app.post("/api/exportar")
    def exportar(_: Optional[dict] = Body(None)):
        sessao()
        raise ErroApi(501, "A exportacao (relatorio, CSV e LAZ) ainda nao foi implementada nesta versao.")

    if WEB.exists():
        app.mount("/", StaticFiles(directory=str(WEB), html=True), name="web")
    return app
