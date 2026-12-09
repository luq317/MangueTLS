"""Leitor E57 em blocos para arquivos grandes (so x, y, z), sem carregar o arquivo inteiro na memoria.

Cobre o caso comum de exportacoes do CloudCompare e similares: campos cartesianX/Y/Z em Float (single ou double) ou
Integer/ScaledInteger de 8, 16, 32 ou 64 bits, sem pose por scan. Para qualquer outro caso levanta NotImplementedError
e o chamador usa o pacote `e57` (que le tudo na memoria).

Tambem escolhe o scan: se um scan contem os limites de todos os outros e nenhum tem pose, os demais sao so
recortes ou segmentos dele (ex.: "ground points", "off-ground points", "section") e le so o maior, evitando
reler os mesmos pontos varias vezes."""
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


def _decoder(campo):
    """Retorna (bytes por valor, funcao bytes->float64) para o campo, ou levanta NotImplementedError."""
    t = campo["tipo"]
    if t == "Float":
        dt = "<f4" if campo["precisao"] != "double" else "<f8"
        return np.dtype(dt).itemsize, lambda b: np.frombuffer(b, dtype=dt).astype(np.float64)
    if t in ("Integer", "ScaledInteger"):
        mn, mx = int(campo["minimo"]), int(campo["maximo"])
        bits = max(1, math.ceil(math.log2(mx - mn + 1))) if mx > mn else 0
        if bits not in (8, 16, 32, 64):
            raise NotImplementedError(f"campo {campo['nome']} com {bits} bits")
        dt = {8: "<u1", 16: "<u2", 32: "<u4", 64: "<u8"}[bits]
        esc = float(campo["escala"] or 1); off = float(campo["deslocamento"] or 0)
        if t == "Integer": esc, off = 1.0, 0.0
        return bits // 8, lambda b: (np.frombuffer(b, dtype=dt).astype(np.float64) + mn) * esc + off
    raise NotImplementedError(f"tipo {t}")


def ler_scan_xyz(path, scan, bloco=2_000_000):
    """Gera blocos (n,3) float64 com x, y, z do scan, na ordem do arquivo, ja com a pose do scan aplicada."""
    for B in _ler_scan_local(path, scan, bloco):
        if scan.get("pose_rt") is not None:
            R, t = scan["pose_rt"]; B = B @ R.T + t
        yield B


def _ler_scan_local(path, scan, bloco):
    nomes = [c["nome"] for c in scan["campos"]]
    for need in ("cartesianX", "cartesianY", "cartesianZ"):
        if need not in nomes:
            raise NotImplementedError("sem coordenadas cartesianas")
    decs = [_decoder(c) for c in scan["campos"]]
    ix = [nomes.index(n) for n in ("cartesianX", "cartesianY", "cartesianZ")]
    restos = [b"" for _ in nomes]; pend = [np.empty(0) for _ in ix]; feitos = 0
    with open(path, "rb") as f:
        sec = _Logico(f, scan["offset"]).read(32)
        if sec[0] != 1:
            raise NotImplementedError("secao de dados inesperada")
        data_off = struct.unpack("<Q", sec[16:24])[0]
        lg = _Logico(f, data_off)
        while feitos + min(len(c) for c in pend) < scan["n"]:
            h = lg.read(4); tipo = h[0]; comp = struct.unpack("<H", h[2:4])[0] + 1
            corpo = lg.read(comp - 4)
            if tipo != 1:
                continue
            nstr = struct.unpack("<H", corpo[:2])[0]
            if nstr != len(nomes):
                raise NotImplementedError("pacote com numero de fluxos diferente do prototipo")
            tam = struct.unpack("<%dH" % nstr, corpo[2:2 + 2 * nstr]); p = 2 + 2 * nstr
            for k in range(nstr):
                b = restos[k] + corpo[p:p + tam[k]]; p += tam[k]
                w = decs[k][0]; usa = len(b) // w * w
                restos[k] = b[usa:]
                if k in ix:
                    j = ix.index(k); pend[j] = np.concatenate([pend[j], decs[k][1](b[:usa])])
            n = min(len(c) for c in pend)
            if n >= bloco:
                yield np.column_stack([c[:n] for c in pend]); feitos += n; pend = [c[n:] for c in pend]
        n = min(len(c) for c in pend)
        if n:
            yield np.column_stack([c[:n] for c in pend])
