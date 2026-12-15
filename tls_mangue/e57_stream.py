"""Leitor E57 em blocos para arquivos grandes, sem carregar o arquivo inteiro na memoria.

Decodifica os tres campos de coordenadas: cartesianX/Y/Z (Float single/double ou Integer/ScaledInteger de qualquer
largura de 1 a 64 bits, com os bits continuos entre pacotes) ou, se o scan so tiver coordenadas esfericas (Faro/Leica
estruturado: sphericalRange, sphericalAzimuth, sphericalElevation), converte para cartesianas. Opcionalmente (`ler_scan`
com atributos=True) decodifica tambem cor (uint8) e intensidade (uint16). Os demais campos (normais, estado, indices de
linha e coluna de 12 ou 14 bits etc.) sao pulados pelos tamanhos dos fluxos do pacote, sem decodificar,
entao um campo extra incomum nao derruba a leitura. A pose de cada scan (quaternio + translacao) e aplicada a cada bloco.
Levanta NotImplementedError so quando faltam coordenadas (nem cartesianas nem esfericas) ou a secao de dados e
inesperada; nesses casos o chamador usa o pacote `e57` (que le tudo na memoria).

Tambem escolhe o scan: se um scan contem os limites de todos os outros e nenhum tem pose, os demais sao so
recortes ou segmentos dele (ex.: "ground points", "off-ground points", "section") e le so o maior, evitando
reler os mesmos pontos varias vezes.
Nao filtra pontos marcados como invalidos (cartesianInvalidState); o pacote `e57` filtra."""
import math, re, struct
import numpy as np
import xml.etree.ElementTree as ET

PAGE, PAYLOAD = 1024, 1020


class _Logico:
    """Leitura sequencial do fluxo logico (sem os 4 bytes de CRC no fim de cada pagina de 1024 bytes)."""
    def __init__(self, f, phys):
        self.f = f; self.page = phys // PAGE; self.pos = phys % PAGE; self.buf = b""
        self._load()

    def _load(self):
        self.f.seek(self.page * PAGE); raw = self.f.read(PAGE)
        self.buf = raw[:PAYLOAD]; self.page += 1

    def read(self, n):
        out = []
        while n > 0:
            if self.pos >= len(self.buf):
                if len(self.buf) < PAYLOAD and self.buf: raise EOFError("fim do arquivo")
                self._load(); self.pos = 0
                if not self.buf: raise EOFError("fim do arquivo")
            take = min(n, len(self.buf) - self.pos)
            out.append(self.buf[self.pos:self.pos + take]); self.pos += take; n -= take
        return b"".join(out)


def _xml(f):
    f.seek(0); h = f.read(48)
    if h[:8] != b"ASTM-E57":
        raise NotImplementedError("nao e E57")
    xml_off, xml_len = struct.unpack("<QQ", h[24:40])
    txt = _Logico(f, xml_off).read(xml_len).decode("utf-8", "replace")
    txt = re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", txt)        # remove namespaces
    txt = re.sub(r'<(/?)\w+:(\w)', r'<\1\2', txt)          # prefixos em tags (e57:, xsi:)
    txt = re.sub(r'(\s)\w+:(\w+=)', r'\1\2', txt)          # prefixos em atributos
    return ET.fromstring(txt)


def _num(e, tag):
    x = e.find(tag)
    return float(x.text) if x is not None and x.text else None


def listar_scans(path):
    """Retorna a lista de scans com nome, numero de pontos, deslocamento do vetor, campos e limites cartesianos."""
    with open(path, "rb") as f:
        root = _xml(f)
    scans = []
    for i, sc in enumerate(root.find("data3D")):
        pts = sc.find("points")
        proto = pts.find("prototype")
        campos = []
        for c in proto:
            campos.append(dict(nome=c.tag, tipo=c.get("type"), precisao=c.get("precision"),
                               minimo=c.get("minimum"), maximo=c.get("maximum"), escala=c.get("scale"), deslocamento=c.get("offset")))
        b = sc.find("cartesianBounds")
        bounds = None
        if b is not None:
            v = [_num(b, t) for t in ("xMinimum", "xMaximum", "yMinimum", "yMaximum", "zMinimum", "zMaximum")]
            bounds = v if None not in v else None
        nome = sc.find("name"); nome = nome.text if nome is not None else f"scan{i}"
        scans.append(dict(i=i, nome=nome, pose_rt=_pose(sc), n=int(pts.get("recordCount")), offset=int(pts.get("fileOffset")),
                          campos=campos, pose=sc.find("pose") is not None, bounds=bounds))
    return scans


def _pose(sc):
    """Matriz 3x3 e vetor de translacao da pose do scan (quaternio w,x,y,z), ou None se nao houver pose."""
    p = sc.find("pose")
    if p is None:
        return None
    R = np.eye(3); t = np.zeros(3)
    q = p.find("rotation")
    if q is not None:
        w, x, y, z = (_num(q, k) or 0.0 for k in ("w", "x", "y", "z"))
        n = math.sqrt(w * w + x * x + y * y + z * z) or 1.0; w, x, y, z = w / n, x / n, y / n, z / n
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    tr = p.find("translation")
    if tr is not None:
        t = np.array([_num(tr, k) or 0.0 for k in ("x", "y", "z")])
    return R, t


def escolher_scans(scans):
    """Indices dos scans a ler. So le o maior quando os outros cabem nos limites dele e ninguem tem pose."""
    if len(scans) <= 1 or any(s["pose"] for s in scans) or any(s["bounds"] is None for s in scans):
        return [s["i"] for s in scans]
    big = max(scans, key=lambda s: s["n"]); bb = big["bounds"]; tol = 0.01
    cabe = all(s["bounds"][0] >= bb[0] - tol and s["bounds"][1] <= bb[1] + tol and s["bounds"][2] >= bb[2] - tol and
               s["bounds"][3] <= bb[3] + tol and s["bounds"][4] >= bb[4] - tol and s["bounds"][5] <= bb[5] + tol for s in scans)
    return [big["i"]] if cabe else [s["i"] for s in scans]


def limite_minimo(path, scans, sel):
    """Minimo global x,y,z (referencial do arquivo, pose aplicada) dos scans escolhidos, sem reter os pontos.
    Se todos os scans escolhidos tem cartesianBounds, usa os 8 cantos da caixa com a pose (rapido, mas pode ser
    menor que o minimo dos pontos se os limites forem folgados); senao faz uma passada de leitura so para o minimo."""
    if all(scans[i]["bounds"] is not None for i in sel):
        mn = np.full(3, np.inf)
        for i in sel:
            b = scans[i]["bounds"]
            cantos = np.array([[b[a], b[2 + c], b[4 + d]] for a in (0, 1) for c in (0, 1) for d in (0, 1)])
            if scans[i].get("pose_rt") is not None:
                R, t = scans[i]["pose_rt"]; cantos = cantos @ R.T + t
            mn = np.minimum(mn, cantos.min(axis=0))
        return mn
    mn = np.full(3, np.inf)
    for i in sel:
        for B in ler_scan_xyz(path, scans[i]):
            B = B[np.isfinite(B).all(axis=1)]
            if len(B):
                mn = np.minimum(mn, B.min(axis=0))
    if not np.isfinite(mn).all():
        raise NotImplementedError("nenhum ponto valido")
    return mn


class _Decoder:
    """Decodifica um fluxo de bytes de um campo (continuo entre pacotes) em float64. Guarda o que sobra entre pacotes:
    bytes nas larguras 8/16/32/64 e Float (caminho rapido, np.frombuffer) ou bits nas demais larguras (1 a 64).
    Campo Integer/ScaledInteger com minimum == maximum tem 0 bits: `const` guarda o valor e nao ha bytes no fluxo.
    Com escalar=False devolve so o inteiro (raw + minimum), sem escala nem deslocamento."""
    def __init__(self, campo, escalar=True):
        t = campo["tipo"]; self.const = None; self.mn = 0; self.esc = 1.0; self.off = 0.0
        self.resto = b""; self.sobra = np.zeros(0, np.uint8)
        if t == "Float":
            self.dt = "<f4" if campo["precisao"] == "single" else "<f8"      # sem o atributo, o padrao do E57 e double
            self.w = np.dtype(self.dt).itemsize * 8
        elif t in ("Integer", "ScaledInteger"):
            mn, mx = int(campo["minimo"]), int(campo["maximo"])
            self.w = max(1, (mx - mn).bit_length()) if mx > mn else 0
            self.mn = mn
            if escalar and t == "ScaledInteger":
                self.esc = float(campo["escala"] or 1); self.off = float(campo["deslocamento"] or 0)
            self.dt = {8: "<u1", 16: "<u2", 32: "<u4", 64: "<u8"}.get(self.w)
            if self.w == 0:
                self.const = (mn * self.esc + self.off) if t != "Float" else None
        else:
            raise NotImplementedError(f"tipo {t}")
        self.t = t

    def _valores(self, raw):
        if self.t == "Float":
            return raw.astype(np.float64)
        return (raw.astype(np.float64) + self.mn) * self.esc + self.off

    def __call__(self, b):
        """Bytes novos do fluxo -> valores float64 completos ate aqui (os bits que sobram esperam o proximo pacote)."""
        if self.dt is not None:                                   # largura de 1, 2, 4 ou 8 bytes
            b = self.resto + b; k = self.w // 8; usa = len(b) // k * k; self.resto = b[usa:]
            return self._valores(np.frombuffer(b[:usa], dtype=self.dt)) if usa else np.zeros(0)
        w = self.w
        bits = np.unpackbits(np.frombuffer(b, np.uint8), bitorder="little")
        if len(self.sobra): bits = np.concatenate([self.sobra, bits])
        n = len(bits) // w; self.sobra = bits[n * w:].copy()
        if n == 0:
            return np.zeros(0)
        m = bits[:n * w].reshape(n, w)
        wb = 8 if w <= 8 else 16 if w <= 16 else 32 if w <= 32 else 64
        m = np.pad(m, ((0, 0), (0, wb - w)))
        raw = np.ascontiguousarray(np.packbits(m, axis=1, bitorder="little")).view(f"<u{wb // 8}").ravel()
        return self._valores(raw)


def _num_campo(campo, chave, padrao):
    v = campo.get(chave)
    return float(v) if v is not None else padrao


def _escala_cor(campo):
    """Funcao float64 -> uint8 (0..255) para um canal de cor, conforme o tipo e os limites do campo."""
    if campo["tipo"] == "Float":
        mx = _num_campo(campo, "maximo", None)
        k = 255.0 if (mx is None or mx <= 1) else 1.0
        return lambda v: np.clip(np.rint(v * k), 0, 255).astype(np.uint8)
    mn, mx = int(campo["minimo"]), int(campo["maximo"])
    return lambda v: np.clip(np.rint((v - mn) / (mx - mn) * 255) if mx > mn else np.zeros(len(v)), 0, 255).astype(np.uint8)


def _escala_intensidade(campo):
    """Funcao float64 -> uint16 (0..65535) para a intensidade, conforme o tipo e os limites do campo."""
    if campo["tipo"] == "Float":
        mn, mx = _num_campo(campo, "minimo", 0.0), _num_campo(campo, "maximo", 1.0)
    else:
        mn, mx = float(int(campo["minimo"])), float(int(campo["maximo"]))
    return lambda v: np.clip(np.rint((v - mn) / (mx - mn) * 65535) if mx > mn else np.zeros(len(v)), 0, 65535).astype(np.uint16)


_COR = ("colorRed", "colorGreen", "colorBlue")


def tem_cor(scan):
    """True se o scan tem os tres canais de cor."""
    nomes = {c["nome"] for c in scan["campos"]}
    return all(n in nomes for n in _COR)


def tem_intensidade(scan):
    """True se o scan tem o campo de intensidade."""
    return any(c["nome"] == "intensity" for c in scan["campos"])


def ler_scan(path, scan, bloco=2_000_000, atributos=True):
    """Gera (xyz, extras) por bloco: xyz (n,3) float64 na ordem do arquivo, com a pose do scan aplicada, e extras com
    "rgb" (uint8, n x 3, 0..255) e "intensidade" (uint16, n, 0..65535) quando o scan tem esses campos e atributos=True.
    Com atributos=False nao decodifica cor nem intensidade (extras vem vazio)."""
    for B, extras in _ler_scan_local(path, scan, bloco, atributos):
        if scan.get("pose_rt") is not None:
            R, t = scan["pose_rt"]; B = B @ R.T + t
        yield B, extras


def ler_scan_xyz(path, scan, bloco=2_000_000):
    """Gera blocos (n,3) float64 com x, y, z do scan, na ordem do arquivo, ja com a pose do scan aplicada."""
    for B, _ in ler_scan(path, scan, bloco, atributos=False):
        yield B


_CART = ("cartesianX", "cartesianY", "cartesianZ")
_ESF = ("sphericalRange", "sphericalAzimuth", "sphericalElevation")


def _ler_scan_local(path, scan, bloco, atributos=False):
    """Blocos (xyz (n,3) float64 no referencial do scan, extras) . Decodifica so os campos de coordenadas e, se
    `atributos`, cor e intensidade; os demais fluxos do pacote sao pulados pelo tamanho."""
    nomes = [c["nome"] for c in scan["campos"]]
    if all(n in nomes for n in _CART):
        alvo, esf = _CART, False
    elif all(n in nomes for n in _ESF):
        alvo, esf = _ESF, True
    else:
        raise NotImplementedError("sem coordenadas cartesianas nem esfericas")
    # fluxos: (indice do campo no pacote, decodificador, funcao de saida) ; coordenadas primeiro (floats), depois atributos
    fluxos = [(nomes.index(n), _Decoder(scan["campos"][nomes.index(n)]), None) for n in alvo]
    nomes_attr = []
    if atributos and tem_cor(scan):
        for n in _COR:
            c = scan["campos"][nomes.index(n)]; fluxos.append((nomes.index(n), _Decoder(c, escalar=False), _escala_cor(c)))
        nomes_attr.append("rgb")
    if atributos and tem_intensidade(scan):
        c = scan["campos"][nomes.index("intensity")]; fluxos.append((nomes.index("intensity"), _Decoder(c, escalar=False), _escala_intensidade(c)))
        nomes_attr.append("intensidade")
    ativos = [j for j, (_, d, _) in enumerate(fluxos) if d.const is None]
    if not any(j < 3 for j in ativos):
        raise NotImplementedError("coordenadas constantes")
    pend = [[] for _ in fluxos]; tot = [0] * len(fluxos); emitidos = 0   # listas de pedacos: concatena uma vez por bloco, nao por pacote

    def _coluna(j, n):
        if fluxos[j][1].const is not None:
            v = np.full(n, fluxos[j][1].const)
            return v if fluxos[j][2] is None else fluxos[j][2](v)
        v = np.concatenate(pend[j]) if len(pend[j]) > 1 else pend[j][0]
        pend[j] = [v[n:]] if len(v) > n else []
        return v[:n]

    def _junta(n):
        cols = [_coluna(j, n) for j in range(len(fluxos))]
        B = np.column_stack(cols[:3]); extras = {}
        if esf:
            r, az, el = B[:, 0], B[:, 1], B[:, 2]; ce = np.cos(el)
            B = np.column_stack([r * ce * np.cos(az), r * ce * np.sin(az), r * np.sin(el)])
        j = 3
        if "rgb" in nomes_attr:
            extras["rgb"] = np.column_stack(cols[j:j + 3]); j += 3
        if "intensidade" in nomes_attr:
            extras["intensidade"] = cols[j]
        return B, extras

    with open(path, "rb") as f:
        sec = _Logico(f, scan["offset"]).read(32)
        if sec[0] != 1:
            raise NotImplementedError("secao de dados inesperada")
        data_off = struct.unpack("<Q", sec[16:24])[0]
        lg = _Logico(f, data_off)
        while min(tot[j] for j in ativos) < scan["n"]:
            h = lg.read(4); tipo = h[0]; comp = struct.unpack("<H", h[2:4])[0] + 1
            corpo = lg.read(comp - 4)
            if tipo != 1:
                continue
            nstr = struct.unpack("<H", corpo[:2])[0]
            if nstr != len(nomes):
                raise NotImplementedError("pacote com numero de fluxos diferente do prototipo")
            tam = struct.unpack("<%dH" % nstr, corpo[2:2 + 2 * nstr])
            ini = np.concatenate([[0], np.cumsum(tam)]) + 2 + 2 * nstr
            for j in ativos:                                    # os outros fluxos sao ignorados (so o tamanho importa)
                k, dec, saida = fluxos[j]
                v = dec(corpo[ini[k]:ini[k] + tam[k]])
                if tot[j] + len(v) > scan["n"]:      # bits de enchimento do ultimo byte (fluxos de poucos bits) viram valores a mais
                    v = v[:max(scan["n"] - tot[j], 0)]
                if len(v):
                    pend[j].append(v if saida is None else saida(v)); tot[j] += len(v)
            n = min(tot[j] for j in ativos) - emitidos
            if n >= bloco:
                yield _junta(n); emitidos += n
        n = min(tot[j] for j in ativos) - emitidos
        if n > 0:
            yield _junta(n)
