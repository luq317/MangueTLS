"""Sessao: estado da parcela, recorte, solo, troncos, medicao manual, resumo e desfazer (sem interface).
Logica movida da antiga classe Parcela (mangue_viewer/engine.py) sem mudar os algoritmos nem as chamadas ao motor tls_mangue;
saiu so o que dependia de Qt. Acrescentados: desfazer(), estado serializavel (projeto) e avisos de progresso."""
import collections, copy, logging, math, time, json
from pathlib import Path
import numpy as np
import pandas as pd
from matplotlib.path import Path as MplPath

from .registro import Cronometro, interpreta_linha
from tls_mangue.config import Params
from tls_mangue.arvores import agrupar_fustes, tabela_arvores
from tls_mangue.classificar import classificar_pontos, CLASSE_OUTRO, CLASSE_SOLO, CLASSE_TRONCO, CLASSE_RAIZ
from tls_mangue.raizes import COLUNAS as COLUNAS_RAIZ, tabela_raizes
from tls_mangue.io_clouds import read_cloud, thin_voxel
from tls_mangue.preprocess import preprocess
from tls_mangue.ground import build_dtm, chao_medido, normalize_height
from tls_mangue.stems import detect_stems, _stem_height, fit_dbh_perpendicular

log = logging.getLogger("mangue_app")

SPECIES = ["?", "Rh", "Av", "Lg"]
CONDS = ["?", "v", "m"]  # ? = nao classificado, v = viva, m = morta
MSG_ZERO_FUSTES = ("Nenhum fuste foi encontrado no recorte. Confira se o recorte está sobre a parcela, se o solo está certo "
                   "(passo 3) e se a nuvem tem troncos visíveis acima do chão.")
MSG_CACHE_ANTIGO = "Este projeto foi aberto numa versão anterior. Releia o arquivo para ver a cor."
MSG_CAMADAS_SOBREPOSTAS = "As camadas escolhidas se sobrepõem; pontos repetidos são juntados."
LIMITE_LACUNA_SOLO = 0.30  # acima dessa fracao de celulas do MDT sem ponto do chao, o solo da aviso


def rect_corners(cx, cy, w, h, ang_deg):
    a = math.radians(ang_deg); c, s = math.cos(a), math.sin(a)
    pts = np.array([[-w/2, -h/2], [w/2, -h/2], [w/2, h/2], [-w/2, h/2]])
    R = np.array([[c, -s], [s, c]])
    return pts @ R.T + np.array([cx, cy])


def area_poligono(pts):
    """Area (m2) de um poligono simples pela formula do cadarco."""
    p = np.asarray(pts, float)
    return 0.5 * abs(float(np.dot(p[:, 0], np.roll(p[:, 1], -1)) - np.dot(p[:, 1], np.roll(p[:, 0], -1))))


def _cruza(a, b, c, d):
    """Os segmentos ab e cd se cruzam (de verdade, nao so nas pontas)?"""
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def valida_poligono(pts):
    """Poligono simples com 3 a 500 vertices finitos e area util. Retorna array (n,2) ou levanta ErroSessao (422)."""
    try:
        p = np.asarray(pts, float)
    except (TypeError, ValueError):
        raise ErroSessao("O poligono do recorte tem coordenadas que nao sao numeros.", 422)
    if p.ndim != 2 or p.shape[1] != 2 or not np.isfinite(p).all():
        raise ErroSessao("O poligono do recorte precisa ser uma lista de pontos [x, y] com numeros validos.", 422)
    if len(p) > 1 and np.allclose(p[0], p[-1]):
        p = p[:-1]  # vertice final repetido (CSV fechado)
    if len(p) < 3:
        raise ErroSessao("O poligono do recorte precisa de pelo menos 3 vertices.", 422)
    if len(p) > 500:
        raise ErroSessao("O poligono do recorte tem vertices demais (maximo 500).", 422)
    if area_poligono(p) < 0.5:
        raise ErroSessao("O poligono do recorte tem area quase nula (menos de 0,5 m2). Confira os vertices.", 422)
    n = len(p)
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _cruza(p[i], p[(i + 1) % n], p[j], p[(j + 1) % n]):
                raise ErroSessao("O poligono do recorte se cruza (arestas que passam uma pela outra). Refaca os vertices na ordem em volta da parcela.", 422)
    return p


def fit_circle(xy, iters=4):
    """Circulo por minimos quadrados com descarte iterativo de pontos fora (robusto a ruido). Retorna (cx, cy, r, rmse, arc_deg, n)."""
    xy = np.asarray(xy, float)
    if len(xy) < 8:
        return None
    keep = np.ones(len(xy), bool)
    for _ in range(iters):
        P = xy[keep]
        if len(P) < 8:
            return None
        A = np.column_stack([2 * P[:, 0], 2 * P[:, 1], np.ones(len(P))])
        b = (P ** 2).sum(1)
        sol, *_ = np.linalg.lstsq(A, b, rcond=None)
        cx, cy = sol[0], sol[1]
        r = math.sqrt(max(sol[2] + cx * cx + cy * cy, 1e-12))
        d = np.abs(np.hypot(xy[:, 0] - cx, xy[:, 1] - cy) - r)
        mad = np.median(d[keep]) + 1e-4
        keep = d < max(0.012, 3.0 * mad)
    P = xy[keep]
    d = np.hypot(P[:, 0] - cx, P[:, 1] - cy) - r
    ang = np.degrees(np.arctan2(P[:, 1] - cy, P[:, 0] - cx)) % 360
    arc = 10.0 * len(np.unique((ang // 10).astype(int)))
    return float(cx), float(cy), float(r), float(np.sqrt(np.mean(d ** 2))), float(arc), int(keep.sum())


class ErroSessao(RuntimeError):
    """Erro esperado, com mensagem em portugues para o usuario e o codigo HTTP que a rota deve devolver."""
    def __init__(self, mensagem, codigo=422):
        super().__init__(mensagem)
        self.codigo = codigo


def _lista(v):
    return v.tolist() if isinstance(v, np.ndarray) else v


class _Historico(list):
    """Lista de correcoes: cada registro novo leva a data (ISO) e o usuario (nome livre, opcional) da sessao."""
    def __init__(self, sessao, itens=()):
        super().__init__(itens)
        self._sessao = sessao

    def append(self, reg):
        reg = dict(reg)
        reg.setdefault("data", time.strftime("%Y-%m-%dT%H:%M:%S"))
        reg.setdefault("usuario", getattr(self._sessao, "usuario", "") or "")
        super().append(reg)


def desloca_recorte(crop, dx, dy):
    """Copia do recorte com o centro (e os vertices do poligono, se houver) deslocados por (dx, dy) m."""
    c = dict(crop)
    c["cx"] = float(c["cx"]) + dx
    c["cy"] = float(c["cy"]) + dy
    if c.get("poligono"):
        c["poligono"] = [[float(x) + dx, float(y) + dy] for x, y in c["poligono"]]
    return c


def desloca_estado(d, dx, dy):
    """Copia do estado de correcoes.json (Sessao.estado) com toda coordenada local deslocada por (dx, dy) m: recorte (centro e poligono),
    arvores (x, y e o termo constante dos polinomios do eixo _bx e _by) e as linhas do historico que guardam x e y.
    Serve quando a origem local da nuvem muda (outra escolha de camadas): a posicao no mundo (UTM) fica a mesma."""
    d = copy.deepcopy(d)
    if d.get("recorte"):
        d["recorte"] = desloca_recorte(d["recorte"], dx, dy)
    for a in d.get("arvores", []):
        for k, delta in (("x", dx), ("y", dy)):
            if a.get(k) is not None:
                a[k] = float(a[k]) + delta
        for k, delta in (("_bx", dx), ("_by", dy)):
            if a.get(k):
                a[k] = [float(v) for v in a[k]]
                a[k][-1] += delta  # o ultimo coeficiente de np.polyval e o termo constante
        for rz in a.get("_rizoforos") or []:  # geometria dos rizoforos (x, y por ponto da cadeia)
            g = rz.get("geom") or {}
            for k, delta in (("x", dx), ("y", dy)):
                if g.get(k) is not None:
                    g[k] = [float(v) + delta for v in g[k]]
    for r in d.get("correcoes", []):
        if isinstance(r, dict) and r.get("x") is not None and r.get("y") is not None:
            r["x"], r["y"] = round(float(r["x"]) + dx, 2), round(float(r["y"]) + dy, 2)
    return d


ORDENAVEIS = ("stem_id", "sp", "cond", "dbh_cm", "height_m", "quality", "arc_deg", "circle_rmse_cm", "raiz", "confianca", "chao_medido", "altura_estimada",
              "n_rizoforos", "rizoforo_vol_m3", "sugestao_especie")


class Sessao:
    def __init__(self):
        # padroes de teste em manguezal: nuvem a 2 cm, cadeia minima de 5 fatias, arco minimo 90 graus (mesmos dos testes em F2, H2, I2 e F3)
        self.p = Params(voxel_size=0.02, min_chain_slices=5, min_arc_deg=90.0)
        self.path = None
        self.origin = np.zeros(3)
        self.raw = None          # (N,3) local (origem subtraida)
        self.disp = None         # subamostra para a tela (raw[disp_idx])
        self.disp_idx = None     # indices de raw que formam disp
        self.rgb = None          # (N,3) uint8, mesmos indices de raw; None se a nuvem nao tem cor
        self.inten = None        # (N,) uint16, idem
        self.info_leitura = None  # {"leitor", "camadas"} gravado no cache; None em cache de versao anterior
        self.crop = dict(cx=0.0, cy=0.0, w=15.0, h=15.0, ang=0.0)
        self.xyz_n = None        # dentro do recorte, z = altura acima do solo
        self.xyz_ground = None   # mesmo recorte com z original
        self.dtm = None
        self.report = {}
        self.stems = []          # lista de dicts
        self._classe = None      # classe por ponto de xyz_n (uint8); ver a propriedade classe
        self._classe_chave = None
        self.geo = 0             # revisao da geometria (remedir, adicionar, juntar, separar, remover, desfazer): invalida a classe
        self.usuario = ""        # nome livre de quem corrige (opcional); vai em cada registro de correcao
        self.rev = 0             # contador de revisao das arvores: a segunda aba com lista velha e recusada
        self.arvores_desatualizadas = False  # o recorte mudou depois da deteccao
        self.log = _Historico(self)  # correcoes do usuario
        self._desfazer = []      # pilha de estados anteriores (arvores e recorte)
        self.estacoes = None     # (k,2) posicoes das estacoes no sistema local (so E57 com pose); None = sem informacao
        self.lacuna_solo = None  # fracao das celulas do MDT, dentro do recorte, sem ponto do chao
        self.solo_pendente = False  # True depois de reabrir um projeto: xyz_n e o MDT ainda nao foram refeitos

    # ---------- 1. carregar ----------
    def carregar(self, path, thin=0.02, n_tela=3_000_000, cache=None, camadas=None, progress=None):
        """cache: arquivo .npz da nuvem reduzida (do projeto). Se existir, e usado; se nao, a leitura o cria.
        camadas: indices dos scans do E57 a ler (None = escolha automatica). rgb e inten (ou None) seguem os indices de raw;
        disp_idx sao os indices de raw que formam disp. Cache sem a chave `info` e de versao anterior: abre sem cor."""
        self.path = str(path)
        if cache is not None and Path(cache).exists():
            with np.load(cache) as z:
                loc, origin = np.array(z["loc"]), np.array(z["origin"])
                rgb = np.array(z["rgb"]) if "rgb" in z.files else None
                inten = np.array(z["inten"]) if "inten" in z.files else None
                info = json.loads(str(z["info"])) if "info" in z.files else None
        else:
            loc, origin, rgb, inten, info = self._ler_em_processo(path, thin, cache, camadas=camadas, progress=progress)
        self.origin = origin
        self.estacoes = self._estacoes_locais(path, origin)
        self.raw, self.rgb, self.inten, self.info_leitura = loc, rgb, inten, info
        with Cronometro("subamostra_tela", {}):
            self.disp_idx = self._indices_tela(len(self.raw), n_tela)
            self.disp = self.raw if len(self.disp_idx) == len(self.raw) else self.raw[self.disp_idx]
        c = self.raw[:, :2]
        self.crop = dict(cx=float((c[:, 0].min() + c[:, 0].max()) / 2), cy=float((c[:, 1].min() + c[:, 1].max()) / 2), w=15.0, h=15.0, ang=0.0)
        return dict(n=len(self.raw), n_tela=len(self.disp), extent=(self.raw.max(0) - self.raw.min(0)).tolist(),
                    tem_cor=rgb is not None, tem_intensidade=inten is not None,
                    aviso_cor=MSG_CACHE_ANTIGO if info is None else None,
                    leitor=(info or {}).get("leitor"), aviso_camadas=self._aviso_camadas(path, info))

    @staticmethod
    def _aviso_camadas(path, info):
        """Aviso quando duas das camadas lidas tem a caixa de uma dentro da outra (os pontos se repetem e sao juntados)."""
        lidas = (info or {}).get("camadas")
        if not lidas or len(lidas) < 2 or Path(path).suffix.lower() != ".e57":
            return None
        try:
            from tls_mangue.e57_stream import listar_scans
            from tls_mangue.leitura import dentro_de
            scans = listar_scans(str(path))
            return MSG_CAMADAS_SOBREPOSTAS if any(d is not None for d in dentro_de([scans[i] for i in lidas])) else None
        except Exception as e:
            log.warning("aviso de camadas sobrepostas nao pode ser calculado (%s: %s)", type(e).__name__, e)
            return None

    @staticmethod
    def _ler_em_processo(path, thin, cache=None, camadas=None, progress=None):
        """Le e reduz a nuvem num subprocesso (o servidor nao congela). Retorna (xyz float32 local, origem float64, rgb, inten, info);
        rgb e inten sao None quando a nuvem nao tem cor ou intensidade.
        Com cache (caminho .npz do projeto) o resultado fica gravado la; sem cache usa uma pasta temporaria.
        O leitor avisa progresso, tempos e nome do leitor por linhas no stdout (ver registro.interpreta_linha)."""
        import shutil, subprocess, sys, tempfile, os, time
        raiz = str(Path(__file__).resolve().parent.parent)  # pasta que contem mangue_app e tls_mangue
        progress = progress or (lambda f, msg="": None)
        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, "nuvem.npz")
            env = dict(os.environ); env["PYTHONPATH"] = raiz + os.pathsep + env.get("PYTHONPATH", "")
            env["PYTHONIOENCODING"] = "utf-8"  # nomes de camada e mensagens com acento chegam inteiros (no Windows o padrao nao e utf-8)
            kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}  # sem janela de console no Windows
            cmd = [sys.executable, "-m", "mangue_app.leitor", str(path), dst, str(thin)]
            if camadas:
                cmd += ["--camadas", ",".join(str(int(i)) for i in camadas)]
            t0 = time.perf_counter()
            # stderr junto do stdout: um pipe so, lido ate o fim (nenhum dos dois enche e trava o leitor)
            proc = subprocess.Popen(cmd, cwd=raiz, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                    encoding="utf-8", errors="replace", **kw)
            outras = collections.deque(maxlen=200)  # as ultimas linhas que nao sao do protocolo (a ultima e a mensagem de erro)
            decimo = -1
            try:
                for linha in proc.stdout:
                    ev = interpreta_linha(linha)
                    if ev is None:
                        if linha.strip():
                            outras.append(linha.strip())
                            log.info("leitor: %s", linha.strip())  # motivo do leitor lento, traceback do filho...
                    elif ev[0] == "progresso":
                        progress(0.05 + 0.85 * min(max(ev[1], 0.0), 1.0), ev[2])
                        if int(ev[1] * 10) > decimo:  # uma linha a cada 10% do trabalho do leitor, com o tempo decorrido
                            decimo = int(ev[1] * 10)
                            log.info("leitor progresso %d%% (%.1f s)", decimo * 10, time.perf_counter() - t0)
                    elif ev[0] == "velocidade":
                        log.info("velocidade_leitura mb_s=%.1f", ev[1])
                    elif ev[0] == "tempo":
                        log.info("tempo etapa=%s s=%.2f", ev[1], ev[2])
                    elif ev[0] == "leitor":
                        log.info("leitura leitor=%s", ev[1])
            except BaseException:
                proc.kill()  # nada de filho solto segurando o arquivo da pasta temporaria
                raise
            finally:
                proc.stdout.close()
                codigo = proc.wait()
            log.info("tempo etapa=subprocesso_leitor s=%.2f", time.perf_counter() - t0)
            if codigo != 0 or not os.path.exists(dst):
                raise ErroSessao("Falha ao ler a nuvem: " + (outras[-1] if outras else f"codigo {codigo}. Pode faltar memoria."), 422)
            with Cronometro("carregar_npz", {}):
                with np.load(dst) as z:  # fecha o arquivo antes de apagar a pasta temporaria (o Windows nao apaga arquivo aberto)
                    loc, origin = np.array(z["loc"]), np.array(z["origin"])
                    rgb = np.array(z["rgb"]) if "rgb" in z.files else None
                    inten = np.array(z["inten"]) if "inten" in z.files else None
                    info = json.loads(str(z["info"])) if "info" in z.files else None
            if cache is not None:  # grava no projeto de forma atomica (arquivo parcial nunca vira cache)
                Path(cache).parent.mkdir(parents=True, exist_ok=True)
                parcial = str(cache) + ".parcial.npz"
                with Cronometro("copiar_cache", {}):
                    shutil.copyfile(dst, parcial)
                    os.replace(parcial, str(cache))
        return loc, origin, rgb, inten, info

    @staticmethod
    def _indices_tela(n, n_max):
        """Indices de raw que vao para a tela: todos se couberem, senao n_max sorteados (semente fixa), em ordem."""
        if n <= n_max:
            return np.arange(n)
        return np.sort(np.random.default_rng(0).choice(n, n_max, replace=False))

    @staticmethod
    def _subamostra(xyz, n_max):
        if len(xyz) <= n_max:
            return xyz
        return xyz[Sessao._indices_tela(len(xyz), n_max)]

    # ---------- 2. recorte ----------
    # O recorte e um retangulo girado (cx, cy, w, h, ang) ou, se crop["poligono"] existir, um poligono simples qualquer
    # (desenhado na tela ou lido de um CSV de cantos). Nos dois casos area(), corners() e mask() valem.
    def corners(self):
        c = self.crop
        if c.get("poligono"):
            return np.asarray(c["poligono"], float)
        return rect_corners(c["cx"], c["cy"], c["w"], c["h"], c["ang"])

    def area(self):
        c = self.crop
        if c.get("poligono"):
            return area_poligono(c["poligono"])
        return float(c["w"] * c["h"])

    def mask(self, xyz, margin=0.0):
        c = self.crop
        if c.get("poligono"):
            return self._mask_poligono(xyz, np.asarray(c["poligono"], float), margin)
        a = math.radians(-c["ang"]); cs, sn = math.cos(a), math.sin(a)
        dx, dy = xyz[:, 0] - c["cx"], xyz[:, 1] - c["cy"]
        u, v = dx * cs - dy * sn, dx * sn + dy * cs
        return (np.abs(u) <= c["w"] / 2 + margin) & (np.abs(v) <= c["h"] / 2 + margin)

    @staticmethod
    def _mask_poligono(xyz, poly, margin=0.0):
        """Pontos dentro do poligono ou a ate `margin` m das suas arestas. Testa so os pontos da caixa do poligono (+ margem)."""
        out = np.zeros(len(xyz), bool)
        lo, hi = poly.min(0) - margin, poly.max(0) + margin
        cand = np.flatnonzero((xyz[:, 0] >= lo[0]) & (xyz[:, 0] <= hi[0]) & (xyz[:, 1] >= lo[1]) & (xyz[:, 1] <= hi[1]))
        if not len(cand):
            return out
        q = np.asarray(xyz[cand, :2], float)
        dentro = MplPath(poly).contains_points(q)
        if margin > 0:
            resto = np.flatnonzero(~dentro)
            if len(resto):
                d = np.full(len(resto), np.inf)
                a, b = poly, np.roll(poly, -1, axis=0)
                for p0, p1 in zip(a, b):
                    e = p1 - p0
                    t = np.clip(((q[resto] - p0) @ e) / max(float(e @ e), 1e-12), 0.0, 1.0)
                    d = np.minimum(d, np.hypot(*(q[resto] - (p0 + t[:, None] * e)).T))
                dentro[resto[d <= margin]] = True
        out[cand] = dentro
        return out

    def sugerir_recorte(self, area_m2=225.0, quadrado=True, d_ok=12.0):
        """Janela quadrada de area dada que reune mais pontos acima do solo, buscando posicao e angulo (0 a 85 graus).
        Cada ponto pesa pela densidade e pela distancia horizontal a estacao mais proxima (self.estacoes, so E57 com pose):
        peso 1 ate d_ok m e queda exponencial depois (longe da estacao o fuste fica mal amostrado). Sem estacoes, so densidade.
        Levanta ErroSessao se a nuvem nao tem pontos acima do solo ou e menor que a janela."""
        xyz = self.disp
        z0 = np.percentile(xyz[:, 2], 5)
        up = xyz[xyz[:, 2] > z0 + 0.5]
        if len(up) < 100:
            raise ErroSessao("Nao ha pontos acima do solo suficientes para sugerir um recorte.", 422)
        peso = None
        if self.estacoes is not None and len(self.estacoes):
            from scipy.spatial import cKDTree
            d, _ = cKDTree(np.asarray(self.estacoes, float)).query(up[:, :2])
            peso = np.where(d <= d_ok, 1.0, np.exp(-(d - d_ok) / d_ok))
        L = math.sqrt(area_m2)
        best = None
        cx0, cy0 = np.median(up[:, 0]), np.median(up[:, 1])
        for ang in range(0, 90, 5):
            a = math.radians(-ang); cs, sn = math.cos(a), math.sin(a)
            u = (up[:, 0] - cx0) * cs - (up[:, 1] - cy0) * sn
            v = (up[:, 0] - cx0) * sn + (up[:, 1] - cy0) * cs
            H, ue, ve = np.histogram2d(u, v, bins=[np.arange(u.min(), u.max() + 0.5, 0.5), np.arange(v.min(), v.max() + 0.5, 0.5)], weights=peso)
            k = max(1, int(round(L / 0.5)))
            cs2 = H.cumsum(0).cumsum(1)
            cs2 = np.pad(cs2, ((1, 0), (1, 0)))
            if cs2.shape[0] <= k or cs2.shape[1] <= k:
                continue
            S = cs2[k:, k:] - cs2[:-k, k:] - cs2[k:, :-k] + cs2[:-k, :-k]
            i, j = np.unravel_index(np.argmax(S), S.shape)
            if best is None or S[i, j] > best[0]:
                uc, vc = ue[i] + k * 0.25, ve[j] + k * 0.25
                a2 = math.radians(ang)
                cx = cx0 + uc * math.cos(a2) - vc * math.sin(a2)
                cy = cy0 + uc * math.sin(a2) + vc * math.cos(a2)
                best = (S[i, j], cx, cy, ang)
        if best is None:
            raise ErroSessao("A nuvem e menor que a area pedida para o recorte. Peça uma area menor.", 422)
        _, cx, cy, ang = best
        self.crop = dict(cx=float(cx), cy=float(cy), w=L, h=L, ang=float(ang))
        return self.crop

    @staticmethod
    def estacoes_do_arquivo(path):
        """Posicoes (x, y) das estacoes na nuvem, no sistema do arquivo, a partir da pose de cada scan do E57
        (tls_mangue.e57_stream.listar_scans). None para fontes sem estacoes (LAS, LAZ, XYZ...) ou se a leitura falhar."""
        p = Path(path)
        if p.suffix.lower() != ".e57" or not p.exists():
            return None
        try:
            from tls_mangue.e57_stream import listar_scans
            pos = []
            for sc in listar_scans(str(p)):
                pose = sc.get("pose_rt")
                t = np.zeros(3) if pose is None else np.asarray(pose[1], float)  # sem pose = scanner na origem
                pos.append(t[:2])
            return np.array(pos) if pos else None
        except Exception:
            return None

    @classmethod
    def _estacoes_locais(cls, path, origin):
        est = cls.estacoes_do_arquivo(path)
        return None if est is None else est - np.asarray(origin)[:2]

    # ---------- 3. solo e altura ----------
    def solo(self, progress=None):
        progress = progress or (lambda f, msg="": None)
        p = self.p
        m = self.mask(self.raw, margin=p.edge_buffer + 1.0)
        xyz = self.raw[m].astype(np.float64)
        if len(xyz) < 1000:
            raise ErroSessao("Poucos pontos dentro do recorte. Ajuste o recorte para cobrir a parcela.", 422)
        progress(0.1, "Limpando a nuvem do recorte")
        xyz, rep_pre = preprocess(xyz, p)
        if len(xyz) < 100:
            raise ErroSessao("Nao foi possivel estimar o solo neste recorte: a limpeza da nuvem descartou quase todos os pontos (nuvem esparsa demais). "
                             "Confira o recorte e o voxel.", 422)
        progress(0.4, "Calculando o modelo digital do terreno (MDT)")
        try:
            dtm, rep_full, grade = build_dtm(xyz, p)
            rep_g = {k: v for k, v in rep_full.items() if k != "medidas"}  # a mascara nao vai para o JSON da tela
        except (RuntimeError, ValueError) as e:
            raise ErroSessao("Nao foi possivel estimar o solo neste recorte: quase nao ha pontos do chao (a nuvem nao alcancou o chao ou o recorte esta fora da parcela). "
                             "Mova ou aumente o recorte, ou confira o voxel. Detalhe: " + str(e), 422)
        progress(0.8, "Normalizando a altura")
        zn, keep = normalize_height(xyz, dtm, p)
        xyz, zn = xyz[keep], zn[keep]
        self.xyz_ground = xyz
        self.xyz_n = np.column_stack([xyz[:, 0], xyz[:, 1], zn])
        self.dtm = dtm
        self.chao = lambda x, y: chao_medido(rep_full, grade, x, y, p.ground_base_radius)
        self.lacuna_solo = self._lacuna_solo()
        self.report = dict(pre=rep_pre, ground=rep_g)
        self.solo_pendente = False
        self._classe = None
        return self.report

    def _lacuna_solo(self):
        """Fracao das celulas do MDT (grade de ground_cell m), dentro do recorte, sem ponto do chao: menos de
        ground_min_points pontos a ate 0,3 m do MDT. Nessas celulas o solo e interpolado, nao medido."""
        p = self.p
        c = self.corners()
        lo, hi = c.min(0), c.max(0)
        cel = p.ground_cell
        nx, ny = max(1, int(math.ceil((hi[0] - lo[0]) / cel))), max(1, int(math.ceil((hi[1] - lo[1]) / cel)))
        gx, gy = np.meshgrid(lo[0] + (np.arange(nx) + 0.5) * cel, lo[1] + (np.arange(ny) + 0.5) * cel, indexing="ij")
        centros = np.column_stack([gx.ravel(), gy.ravel(), np.zeros(gx.size)])
        dentro = self.mask(centros)
        if not dentro.any():
            return None
        P = self.xyz_n
        chao = P[(P[:, 2] <= 0.3) & self.mask(P)]
        ix = np.clip(((chao[:, 0] - lo[0]) / cel).astype(int), 0, nx - 1)
        iy = np.clip(((chao[:, 1] - lo[1]) / cel).astype(int), 0, ny - 1)
        cont = np.bincount(ix * ny + iy, minlength=nx * ny)
        return float(np.mean(cont[dentro] < p.ground_min_points))

    def aviso_solo(self, limite=LIMITE_LACUNA_SOLO):
        """Texto de aviso (portugues) se a lacuna do solo passa do limite; senao None."""
        if self.lacuna_solo is None or self.lacuna_solo <= limite:
            return None
        return (f"Mais de {int(round(100 * limite))}% das celulas do MDT ({100 * self.lacuna_solo:.0f}%) nao tem ponto do chao dentro do recorte: "
                "o solo ali foi interpolado, nao medido. Confira o MDT na vista, ajuste o recorte para fugir da area sem chao "
                "e desconfie das alturas e dos DAP nessa parte.")

    def mdt_malha(self, step=0.25, max_celulas=10000):
        """Malha regular do MDT sobre o recorte: (X, Y, Z) com NaN fora do recorte. O passo cresce se a malha passar de max_celulas."""
        c = self.corners()
        lo, hi = c.min(0), c.max(0)
        step = max(step, math.sqrt(float(np.prod(hi - lo)) / max_celulas))
        xs = np.arange(lo[0], hi[0] + step, step); ys = np.arange(lo[1], hi[1] + step, step)
        X, Y = np.meshgrid(xs, ys)
        Z = self.dtm(X.ravel(), Y.ravel()).reshape(X.shape)
        dentro = self.mask(np.column_stack([X.ravel(), Y.ravel(), np.zeros(X.size)])).reshape(X.shape)
        Z = np.where(dentro, Z, np.nan)  # recorte girado: nao desenha o solo extrapolado fora da parcela
        return X, Y, Z

    def resumo_solo(self):
        """O que a tela precisa depois do solo: malha do MDT (baixa resolucao), estatisticas da altura normalizada e o aviso."""
        X, Y, Z = self.mdt_malha()
        h = self.xyz_n[:, 2]
        q = np.percentile(h[::max(1, len(h) // 200000)], [50, 95, 99.9])
        step = float(X[0, 1] - X[0, 0]) if X.shape[1] > 1 else 0.0
        return dict(
            mdt=dict(x0=float(X[0, 0]), y0=float(Y[0, 0]), passo=step, nx=int(X.shape[1]), ny=int(X.shape[0]),
                     z=Z.ravel().tolist(), z_min=float(np.nanmin(Z)), z_max=float(np.nanmax(Z))),  # z em linhas (y) e colunas (x): z[j * nx + i]
            altura=dict(p50_m=float(q[0]), p95_m=float(q[1]), max_m=float(q[2])),
            lacuna_solo=self.lacuna_solo, aviso=self.aviso_solo(), pontos=int(len(self.xyz_n)))

    # ---------- 4. troncos ----------
    def detectar(self, progress=None):
        if self.xyz_n is None:
            raise ErroSessao("Rode o solo antes de detectar os troncos.", 409)
        (progress or (lambda f, msg="": None))(0.1, "Detectando fustes e medindo o DAP")
        self._empilhar()
        m = self.mask(self.xyz_n, margin=self.p.edge_buffer)
        try:
            stems, rep = detect_stems(self.xyz_n[m], self.p, dtm=self.dtm, chao=getattr(self, "chao", None))
        except (RuntimeError, ValueError):
            self._desfazer.pop()  # nada mudou
            raise ErroSessao(MSG_ZERO_FUSTES, 422)
        self.arvores_desatualizadas = False
        keep = []
        for s in stems:
            inside = self.mask(np.array([[s["x"], s["y"], 0.0]]))[0]
            if inside:
                keep.append(s)
        self.stems = []
        for i, s in enumerate(keep, 1):
            s = dict(s); s["stem_id"] = i; s.update(sp="?", cond="?", deleted=False, origem="auto")
            self.stems.append(s)
        self._garante_arvore_id()
        self.log.append(dict(t=time.strftime("%H:%M:%S"), acao="detectar", n=len(self.stems)))
        return rep

    def _axis_xy(self, s, z):
        return float(np.polyval(s["_bx"], z)), float(np.polyval(s["_by"], z))

    def remedir(self, sid, h):
        """Refaz o DAP do fuste a altura h (m) com as fatias de +-5 cm em torno do eixo."""
        self.garantir_solo()
        s = self.stems[sid - 1]
        lean = s.get("lean_deg")
        if lean is not None and lean == lean and lean >= self.p.tilt_min_deg and len(s.get("_bx", ())) >= 2 and s.get("axis_dz"):
            return self._remedir_inclinado(s, sid, h, float(lean))
        cx0, cy0 = self._axis_xy(s, h) if s["origem"] == "auto" else (s["x"], s["y"])
        P = self.xyz_n
        rmax = max(0.35, 2.2 * s["_r"] + 0.1)
        m = (np.abs(P[:, 2] - h) <= 0.05) & (np.hypot(P[:, 0] - cx0, P[:, 1] - cy0) <= rmax)
        fit = fit_circle(P[m][:, :2])
        if fit is None or not (0.012 <= fit[2] <= 0.45) or fit[4] < 90:
            return None
        cx, cy, r, rmse, arc, n = fit
        self._empilhar()
        old = s["dbh_cm"]
        s.update(x=cx, y=cy, dbh_cm=200 * r, dbh_height_m=float(h), basal_area_m2=math.pi * r ** 2, circle_rmse_cm=100 * rmse, arc_deg=arc, _r=r)
        if s["origem"] == "auto":
            s["origem"] = "auto+remedido"
        drop = {"REVIEW", "NO_SLICE_AT_DBH", "DBH_EXTRAPOLATED", "HIGH_DBH_HEIGHT", "ROOT_ADJUSTED"}
        s["flags"] = ";".join(f for f in s["flags"].split(";") if f and f not in drop)
        if {"GROUND_UNMEASURED", "LOW_DENSITY"} & set(s["flags"].split(";")):
            s["flags"] += ";REVIEW"
        s["quality"] = max(s["quality"], 0.6)
        self.log.append(dict(t=time.strftime("%H:%M:%S"), acao="remedir", id=sid, h=h, dbh_antes=round(old, 2), dbh_depois=round(200 * r, 2)))
        return dict(dbh=200 * r, rmse_cm=100 * rmse, arc=arc)

    def _remedir_inclinado(self, s, sid, h, lean):
        """Tronco inclinado (lean >= tilt_min_deg): h e a distancia ao longo do eixo e o circulo e ajustado no plano perpendicular a ele
        (mesma regra do motor). Se o ajuste perpendicular for recusado, usa o circulo horizontal vezes cos(inclinacao)."""
        cl = math.cos(math.radians(lean))
        ax = np.array([s["axis_dx"], s["axis_dy"], s["axis_dz"]], float)
        bx, by = s["_bx"], s["_by"]
        P = self.xyz_n
        fallback = False
        rp, arc = fit_dbh_perpendicular(P, (float(np.polyval(bx, 0.0)), float(np.polyval(by, 0.0))), ax, h - 0.05, h + 0.05, s["_r"] * cl, self.p)
        if rp is None:
            cx0, cy0 = self._axis_xy(s, h)
            rmax = max(0.35, 2.2 * s["_r"] + 0.1)
            m = (np.abs(P[:, 2] - h * cl) <= 0.05) & (np.hypot(P[:, 0] - cx0, P[:, 1] - cy0) <= rmax)
            fit = fit_circle(P[m][:, :2])
            if fit is None or not (0.012 <= fit[2] <= 0.45) or fit[4] < 90:
                return None
            rp, arc = fit[2] * cl, fit[4]
            fallback = True
            rmse_h = 100 * fit[3] * cl
        if not (0.012 <= rp <= 0.45):
            return None
        cx, cy = self._axis_xy(s, h)
        self._empilhar()
        old = s["dbh_cm"]
        s.update(x=cx, y=cy, dbh_cm=200 * rp, dbh_height_m=float(h), basal_area_m2=math.pi * rp ** 2, arc_deg=arc, _r=rp / cl)  # _r fica horizontal (como no motor)
        if fallback:
            s["circle_rmse_cm"] = rmse_h
        if s["origem"] == "auto":
            s["origem"] = "auto+remedido"
        drop = {"REVIEW", "NO_SLICE_AT_DBH", "DBH_EXTRAPOLATED", "HIGH_DBH_HEIGHT", "ROOT_ADJUSTED"}
        s["flags"] = ";".join(dict.fromkeys([f for f in s["flags"].split(";") if f and f not in drop] + ["TILT_CORRECTED"] + (["LOW_ARC"] if fallback else [])))
        if {"GROUND_UNMEASURED", "LOW_DENSITY"} & set(s["flags"].split(";")):
            s["flags"] += ";REVIEW"
        s["quality"] = max(s["quality"], 0.6)
        self.log.append(dict(t=time.strftime("%H:%M:%S"), acao="remedir", id=sid, h=h, dbh_antes=round(old, 2), dbh_depois=round(200 * rp, 2)))
        return dict(dbh=200 * rp, rmse_cm=float(s.get("circle_rmse_cm") or float("nan")), arc=arc)

    def adicionar(self, x, y, h=1.3, dbh_manual=None):
        self.garantir_solo()
        P = self.xyz_n
        m = (np.abs(P[:, 2] - h) <= 0.05) & (np.hypot(P[:, 0] - x, P[:, 1] - y) <= 0.35)
        fit = fit_circle(P[m][:, :2])
        if dbh_manual is not None:
            cx, cy, r, rmse, arc, n = x, y, dbh_manual / 200.0, float("nan"), float("nan"), 0
        elif fit is None or not (0.012 <= fit[2] <= 0.45) or fit[4] < 90:
            return None
        else:
            cx, cy, r, rmse, arc, n = fit
        info = {}
        height, hocc = _stem_height(P, [0.0, cx], [0.0, cy], h, h, self.p, dtm=self.dtm, info=info)
        flags_m = ["MANUAL"]
        if info.get("estimated"):
            flags_m.append("HEIGHT_ESTIMATED")
        if getattr(self, "chao", None) is not None and not self.chao(cx, cy):
            flags_m += ["GROUND_UNMEASURED", "REVIEW"]
        self._empilhar()
        sid = len(self.stems) + 1
        s = dict(plot="", x=cx, y=cy, dbh_cm=200 * r, dbh_height_m=float(h), root_zone_top_m=float("nan"), height_m=float(height), height_occ_m=float(hocc),
                 basal_area_m2=math.pi * r ** 2, quality=0.7 if dbh_manual is None else 0.5, n_slices=1, n_slices_dbh=1, z_min=h, z_max=h, lean_deg=0.0,
                 circle_rmse_cm=100 * rmse if rmse == rmse else float("nan"), arc_deg=arc, radius_cv=float("nan"), flags=";".join(flags_m), stem_id=sid,
                 _bx=[cx], _by=[cy], _r=r, sp="?", cond="?", deleted=False, origem="manual",
                 arvore_id=self._novo_arvore_id(), _rizoforos=[], **{c: 0 for c in COLUNAS_RAIZ})
        self.stems.append(s)
        self.log.append(dict(t=time.strftime("%H:%M:%S"), acao="adicionar", id=sid, x=round(cx, 2), y=round(cy, 2), dbh=round(200 * r, 2)))
        return s

    def set_attr(self, sid, **kw):
        s = self.stems[sid - 1]
        if any(s.get(k) != v for k, v in kw.items()):
            self._empilhar(geo="deleted" in kw)  # uma correcao = um passo de desfazer, mesmo com varios campos
        for k, v in kw.items():
            if s.get(k) != v:
                self.log.append(dict(t=time.strftime("%H:%M:%S"), acao=k, id=sid, de=s.get(k), para=v))
                s[k] = v

    def set_attr_lote(self, ids, **kw):
        """Mesma correcao em varias arvores (selecao com o laco): um unico passo de desfazer."""
        mudam = [i for i in ids if any(self.stems[i - 1].get(k) != v for k, v in kw.items())]
        if not mudam:
            return 0
        self._empilhar(geo="deleted" in kw)
        for sid in mudam:
            s = self.stems[sid - 1]
            for k, v in kw.items():
                if s.get(k) != v:
                    self.log.append(dict(acao=k, id=sid, de=s.get(k), para=v, lote=len(mudam)))
                    s[k] = v
        return len(mudam)

    # ---------- varias fustes por arvore ----------
    def _novo_arvore_id(self):
        ids = [int(v) for v in (s.get("arvore_id") for s in self.stems) if v is not None and v == v]
        return max(ids, default=0) + 1

    def _garante_arvore_id(self):
        """Todo fuste tem arvore_id. Se nenhum tem (deteccao nova ou projeto antigo), agrupa pela base (agrupar_fustes);
        se so alguns nao tem (fuste adicionado), cada um ganha um id novo (max+1)."""
        sem = [s for s in self.stems if s.get("arvore_id") is None or s.get("arvore_id") != s.get("arvore_id")]
        if not sem:
            return
        if len(sem) == len(self.stems):
            df = pd.DataFrame([{k: s.get(k) for k in ("x", "y", "_bx", "_by")} for s in self.stems])
            for s, a in zip(self.stems, agrupar_fustes(df, self.p.multi_stem_dist, self.p.slice_min)):
                s["arvore_id"] = int(a)
            return
        for s in sem:
            s["arvore_id"] = self._novo_arvore_id()

    def juntar(self, ids):
        """Fustes de ids (stem_id) passam a ser da mesma arvore: todos recebem o menor arvore_id entre eles."""
        ids = sorted(set(ids))
        if len(ids) < 2:
            raise ErroSessao("Escolha pelo menos dois troncos para juntar.", 422)
        self._garante_arvore_id()
        alvo = min(int(self.stems[i - 1]["arvore_id"]) for i in ids)
        if all(self.stems[i - 1]["arvore_id"] == alvo for i in ids):
            return
        self._empilhar()
        de = [int(self.stems[i - 1]["arvore_id"]) for i in ids]
        for i in ids:
            self.stems[i - 1]["arvore_id"] = alvo
        self.log.append(dict(t=time.strftime("%H:%M:%S"), acao="juntar", ids=ids, de=de, para=alvo))

    def separar(self, sid):
        """O fuste sid vira uma arvore so dele (arvore_id novo = max+1)."""
        self._garante_arvore_id()
        s = self.stems[sid - 1]
        self._empilhar()
        de = s["arvore_id"]
        s["arvore_id"] = self._novo_arvore_id()
        self.log.append(dict(t=time.strftime("%H:%M:%S"), acao="separar", id=sid, de=de, para=s["arvore_id"]))

    # ---------- raizes e classes de pontos (exploratorio) ----------
    @property
    def classe(self):
        """Classe por ponto de xyz_n (uint8: 1 outro, 2 solo, 3 tronco, 4 raiz) ou None. Vale so para o solo e as arvores com que foi
        calculada: qualquer correcao (rev), mudanca de recorte ou solo novo a invalida."""
        if self._classe is None or self._classe_chave != (id(self.xyz_n), self.geo):
            return None
        return self._classe

    def classificar(self, progress=None):
        """Classifica os pontos de xyz_n em solo, tronco, raiz e outro (fustes nao removidos). Guarda self.classe e devolve
        {contagem: {solo, tronco, raiz, outro}, total}."""
        progress = progress or (lambda f, msg="": None)
        if self.xyz_n is None and not self.solo_pendente:
            raise ErroSessao("Rode o solo (MDT e altura) antes de classificar os pontos.", 409)
        self.garantir_solo()  # projeto reaberto: refaz o solo na primeira vez que precisa dele
        progress(0.1, "Classificando os pontos (solo, tronco, raiz)")
        ativos = [s for s in self.stems if not s.get("deleted")]
        cls = classificar_pontos(self.xyz_n, ativos, self.p)
        self._classe, self._classe_chave = cls, (id(self.xyz_n), self.geo)
        n = np.bincount(cls, minlength=5)
        progress(1.0, "Pronto")
        return dict(contagem=dict(solo=int(n[CLASSE_SOLO]), tronco=int(n[CLASSE_TRONCO]), raiz=int(n[CLASSE_RAIZ]), outro=int(n[CLASSE_OUTRO])), total=int(len(cls)))

    def garantir_classe(self, progress=None):
        if self.classe is None:
            self.classificar(progress)
        return self.classe

    def raizes_para_tela(self):
        """Rizoforos dos fustes nao removidos: [{stem_id, arvore_id, geom: {z, x, y, r}}], sem as medidas escalares."""
        self._garante_arvore_id()
        out = []
        for s in self.stems:
            if s.get("deleted"):
                continue
            for rz in s.get("_rizoforos") or []:
                out.append(dict(stem_id=int(s["stem_id"]), arvore_id=int(s["arvore_id"]), geom=rz["geom"]))
        return out

    def tabela_raizes(self):
        """raizes.csv: uma linha por arvore (fustes nao removidos). Exploratorio."""
        df = self.tabela()
        df = df[~df.deleted.astype(bool)] if len(df) else df
        return tabela_raizes(df, self.p)

    def tabela_arvores(self):
        """Uma linha por arvore (fustes nao removidos), no formato da planilha de arvores."""
        df = self.tabela()
        df = df[~df.deleted.astype(bool)] if len(df) else df
        return tabela_arvores(df, self.p.multi_stem_dist)

    def contagem(self):
        """(arvores, fustes) entre os nao removidos."""
        df = self.tabela()
        df = df[~df.deleted.astype(bool)] if len(df) else df
        return int(df["arvore_id"].nunique()) if len(df) else 0, int(len(df))

    def proximo(self, x, y, tol=0.5):
        best, bd = None, tol
        for s in self.stems:
            d = math.hypot(s["x"] - x, s["y"] - y)
            if d < bd:
                best, bd = s["stem_id"], d
        return best

    # ---------- desfazer, recorte e estado do projeto (novos) ----------
    def _empilhar(self, geo=True):
        """Guarda o estado atual (arvores e recorte) antes de uma correcao (desfazer ilimitado na sessao).
        geo=False: a correcao nao muda a geometria (so especie, condicao, notas) e nao invalida a classe dos pontos."""
        if geo:
            self.geo += 1
        self._desfazer.append((copy.deepcopy(self.stems), len(self.log), copy.deepcopy(self.crop), self.arvores_desatualizadas))
        self.rev += 1

    def desfazer(self):
        """Volta um passo (correcao de arvore ou mudanca de recorte). Retorna a acao desfeita (dict do historico) ou None."""
        if not self._desfazer:
            return None
        self.stems, n_log, crop, self.arvores_desatualizadas = self._desfazer.pop()
        self.rev += 1
        self.geo += 1
        desfeitas = self.log[n_log:]
        del self.log[n_log:]
        self.log.append(dict(t=time.strftime("%H:%M:%S"), acao="desfazer", desfeitas=len(desfeitas)))
        if crop != self.crop:
            self.crop = crop
            self._invalida_solo()
        reais = [d for d in desfeitas if d.get("acao") != "desfazer"]  # os registros "desfazer" de passos anteriores nao contam
        return reais[-1] if reais else dict(acao="?")

    def _invalida_solo(self):
        """O solo calculado era de outro recorte: descarta e marca para refazer sob demanda."""
        tinha = self.xyz_n is not None
        self.xyz_n = self.xyz_ground = self.dtm = None
        self._classe = None
        self.lacuna_solo = None
        self.solo_pendente = tinha or self.solo_pendente

    def garantir_solo(self):
        """Depois de reabrir um projeto, refaz o solo (MDT e altura) na primeira vez que ele for preciso."""
        if self.xyz_n is None:
            if self.raw is None:
                raise ErroSessao("Nenhuma nuvem aberta.", 409)
            self.solo()

    def definir_recorte(self, cx, cy, w, h, ang=0.0):
        """Recorte retangular (centro, largura, altura, angulo em graus)."""
        if not all(math.isfinite(v) for v in (cx, cy, w, h, ang)):
            raise ErroSessao("O recorte tem valores que nao sao numeros.", 422)
        if w <= 0 or h <= 0:
            raise ErroSessao("O recorte precisa ter largura e altura maiores que zero.", 422)
        return self._aplica_recorte(dict(cx=float(cx), cy=float(cy), w=float(w), h=float(h), ang=float(ang)))

    def definir_poligono(self, pontos):
        """Recorte poligonal (vertices [x, y] em ordem, sistema local). Serve para o poligono desenhado e para cantos de CSV."""
        p = valida_poligono(pontos)
        lo, hi = p.min(0), p.max(0)
        return self._aplica_recorte(dict(cx=float((lo[0] + hi[0]) / 2), cy=float((lo[1] + hi[1]) / 2), w=float(hi[0] - lo[0]), h=float(hi[1] - lo[1]),
                                         ang=0.0, poligono=p.tolist()))

    def _aplica_recorte(self, novo):
        antigo = self.crop
        if novo == antigo:
            return self.crop
        self._empilhar()
        self.crop = novo
        if self.stems:
            self.arvores_desatualizadas = True  # as arvores foram detectadas no recorte anterior
        self.log.append(dict(t=time.strftime("%H:%M:%S"), acao="recorte", area_m2=round(self.area(), 2), poligono=bool(novo.get("poligono"))))
        if self.xyz_n is not None:
            self._invalida_solo()
        return self.crop

    def estado(self):
        """Estado que vai para o projeto (correcoes.json): recorte, arvores e historico. Tudo em tipos do JSON."""
        stems = [{k: _lista(v) for k, v in s.items()} for s in self.stems]
        return dict(versao=1, recorte=self.crop, arvores=stems, correcoes=list(self.log), arvores_desatualizadas=self.arvores_desatualizadas)

    def aviso_arvores(self):
        """Texto de aviso (portugues) se o recorte mudou depois da deteccao; senao None."""
        if not self.arvores_desatualizadas:
            return None
        return (f"O recorte mudou depois da detecção: as {len(self.stems)} árvores listadas foram detectadas no recorte anterior e podem estar desatualizadas. "
                "Reprocesse (solo e detecção) para detectar de novo no recorte atual; as correções feitas à mão nessas árvores serão substituídas, "
                "mas você pode desfazer.")

    def restaurar(self, d):
        self.crop = dict(d["recorte"])  # com ou sem "poligono" (projetos antigos so tem o retangulo)
        self.stems = []
        for s in d.get("arvores", []):
            s = dict(s)
            for k in ("_bx", "_by"):
                if k in s:
                    s[k] = np.asarray(s[k], float)
            self.stems.append(s)
        self._garante_arvore_id()  # projeto antigo (sem arvore_id): recalcula pelo agrupamento
        self.log = _Historico(self, d.get("correcoes", []))
        self.arvores_desatualizadas = bool(d.get("arvores_desatualizadas", False))
        self._desfazer = []
        self.xyz_n = self.xyz_ground = self.dtm = None
        self._classe = None
        self.solo_pendente = bool(self.stems)

    # ---------- 5. resumo e exportacao ----------
    def tabela(self):
        self._garante_arvore_id()
        cols = ["stem_id", "arvore_id", "sp", "cond", "dbh_cm", "dbh_height_m", "height_m", "basal_area_m2", "quality", "flags", "origem", "deleted", "x", "y", "circle_rmse_cm", "arc_deg",
                "lean_deg", "lean_az_deg", "axis_dx", "axis_dy", "axis_dz"]
        df = pd.DataFrame([{k: s.get(k) for k in cols} for s in self.stems], columns=cols)
        for c in COLUNAS_RAIZ:  # fuste adicionado a mao ou projeto da 0.4.0b2: sem medida de raiz = 0
            df[c] = [s.get(c) or 0 for s in self.stems]
        if len(df):
            df["x_utm"] = df.x + self.origin[0]; df["y_utm"] = df.y + self.origin[1]
        # marcas de confianca, derivadas das flags: baixa = esparso (LOW_DENSITY) ou a revisar (REVIEW); chao so interpolado; altura pela copa
        fl = [set(str(f).split(";")) if isinstance(f, str) else set() for f in df["flags"]]
        df["confianca"] = ["baixa" if {"LOW_DENSITY", "REVIEW"} & f else "normal" for f in fl]
        df["chao_medido"] = ["nao" if "GROUND_UNMEASURED" in f else "sim" for f in fl]
        df["altura_estimada"] = ["sim" if "HEIGHT_ESTIMATED" in f else "nao" for f in fl]
        # sugestao de especie (exploratoria): Rhizophora quando a arvore (todos os fustes juntos) tem root_suggest_min ou mais rizoforos e a especie e "?"
        vivos = df["n_rizoforos"].where(~df["deleted"].astype(bool), 0)  # fustes removidos nao contam (como em raizes.csv)
        tot = vivos.groupby(df["arvore_id"]).transform("sum") if len(df) else df["n_rizoforos"]
        df["sugestao_especie"] = np.where((df["sp"] == "?") & (self.p.root_suggest_min > 0) & (tot >= self.p.root_suggest_min), "Rh?", "")
        return df

    def tabela_revisao(self, ordenar=None, ordem="asc"):
        """Tabela para a tela de revisao: tabela() mais o sinalizador de raiz (DAP medido acima da zona de raiz, ROOT_ADJUSTED).
        Indicadores de qualidade por arvore: arc_deg (arco coberto), circle_rmse_cm (erro do circulo) e raiz. Pode ser ordenada.
        Arvore sem medida (NaN) vai sempre para o fim."""
        df = self.tabela()
        df["raiz"] = [("ROOT_ADJUSTED" in str(f).split(";")) for f in df["flags"]] if len(df) else pd.Series(dtype=bool)
        if len(df):  # cota do chao sob cada arvore (para desenhar o fuste na vista); NaN se o solo ainda nao foi refeito (projeto reaberto)
            try:
                df["z_chao"] = np.asarray(self.dtm(df["x"].to_numpy(float), df["y"].to_numpy(float)), float) if self.dtm is not None else np.nan
            except Exception:
                df["z_chao"] = np.nan
        else:
            df["z_chao"] = pd.Series(dtype=float)
        if ordenar:
            if ordenar not in ORDENAVEIS:
                raise ErroSessao("Nao da para ordenar por \"%s\". Use: %s." % (ordenar, ", ".join(ORDENAVEIS)), 422)
            if ordenar not in df.columns:   # projeto antigo sem a coluna: mantem a ordem natural
                return df
            df = df.sort_values(ordenar, ascending=(ordem != "desc"), na_position="last", kind="stable")
        return df

    def resumo(self):
        """Regra do MangueTREE: cada tronco e um fuste; DAP medio = fuste de area basal media; altura = media das alturas."""
        df = self.tabela()
        A = self.area()
        out = {}
        for nome, sel in [("todos (nao removidos)", ~df.deleted), ("vivos + nao classificados", ~df.deleted & (df.cond != "m")), ("so vivos marcados", ~df.deleted & (df.cond == "v"))]:
            d = df[sel] if len(df) else df
            n = len(d)
            ab = float(np.sum(0.00007854 * d.dbh_cm ** 2)) if n else 0.0
            out[nome] = dict(n=n, dens_ha=n * 1e4 / A, ab_m2ha=ab * 1e4 / A, dap_cm=math.sqrt(ab * 12732.39 / n) if n else float("nan"),
                             h_m=float(d.height_m.mean()) if n else float("nan"))
        return out

    def exportar(self, pasta):
        import pathlib
        pasta = pathlib.Path(pasta); pasta.mkdir(parents=True, exist_ok=True)
        df = self.tabela(); df.to_csv(pasta / "arvores_corrigidas.csv", index=False, float_format="%.4f")
        pd.DataFrame(self.resumo()).T.to_csv(pasta / "resumo_parcela.csv", float_format="%.4f")
        with open(pasta / "correcoes.json", "w", encoding="utf-8") as f:
            json.dump(dict(nuvem=self.path, origem_xyz=self.origin.tolist(), recorte=self.crop, area_m2=self.area(), cantos_utm=(self.corners() + self.origin[:2]).tolist(),
                           params=self.p.__dict__, correcoes=self.log), f, indent=2, ensure_ascii=False, default=float)
        return str(pasta)
