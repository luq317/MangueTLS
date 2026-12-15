"""Gerador minimo de E57 para testes (sem dependencias alem de numpy). Escreve scans com pontos x,y,z em Float
single/double e campos extras de largura incomum (inteiros de 1 e 2 bits, cor 0..255), com pose opcional.
O CRC32C de cada pagina e calculado, entao o arquivo tambem abre no pacote `e57`."""
import struct
import numpy as np

_TAB = []
for _i in range(256):
    _c = _i
    for _ in range(8):
        _c = (_c >> 1) ^ (0x82F63B78 if _c & 1 else 0)
    _TAB.append(_c)


def _crc32c(b):
    c = 0xFFFFFFFF
    for x in b:
        c = _TAB[(c ^ x) & 0xFF] ^ (c >> 8)
    return c ^ 0xFFFFFFFF


def _campo(nome, tipo, minimo=None, maximo=None):
    if tipo == "single":
        return f'<{nome} type="Float" precision="single"/>'
    if tipo == "double":
        return f'<{nome} type="Float"/>'
    return f'<{nome} type="Integer" minimum="{minimo}" maximum="{maximo}"/>'


def _bits(valores, largura):
    """Empacota inteiros de `largura` bits (1 ou 2) em bytes, bit menos significativo primeiro."""
    v = np.asarray(valores, dtype=np.uint8)
    n = len(v)
    por = 8 // largura
    pad = (-n) % por
    v = np.concatenate([v, np.zeros(pad, np.uint8)]).reshape(-1, por)
    out = np.zeros(len(v), np.uint8)
    for k in range(por):
        out |= (v[:, k] << (k * largura)).astype(np.uint8)
    return out.tobytes()


def _empacota_bits(valores, largura):
    """Empacota inteiros nao negativos de `largura` bits (1 a 64) num fluxo continuo, bit menos significativo primeiro,
    sem quebra entre pacotes: o ultimo byte so e completado com zeros no fim do fluxo."""
    v = np.asarray(valores).astype(np.uint64)
    bits = ((v[:, None] >> np.arange(largura, dtype=np.uint64)) & np.uint64(1)).astype(np.uint8).ravel()
    return np.packbits(bits, bitorder="little").tobytes()


def escreve_e57(path, scans, extras=("estado2bits", "cor"), precisao="single", bloco=1024, esferico=False, coord_bits=None):
    """scans: lista de dicts {nome, xyz (n,3), pose=(w,x,y,z,tx,ty,tz) ou None, rgb (n,3) uint8 e intensidade (n,)
    opcionais, e limites=True para gravar o cartesianBounds}. `bloco` deve ser multiplo de 8.
    extras: campos alem de x,y,z: 'estado2bits' (Integer 0..2), 'bit1' (Integer 0..1), 'cor' (R,G,B Integer 0..255),
    'cor16' (Integer 0..65535, gravada como c*257), 'cor_float' (Float 0..1, gravada como c/255), 'intensidade'
    (Integer 0..255), 'intensidade_float' (Float 0..255).
    coord_bits: grava x, y, z como ScaledInteger de escala 0,001 com essa largura (o minimo e o menor valor dos scans);
    cada campo e um fluxo de bits continuo cortado em bytes entre os pacotes, entao um valor atravessa dois pacotes."""
    dt = "<f4" if precisao == "single" else "<f8"
    nomes_xyz = ("sphericalRange", "sphericalAzimuth", "sphericalElevation") if esferico else ("cartesianX", "cartesianY", "cartesianZ")
    inteiros = None
    if coord_bits:
        todos = np.vstack([np.asarray(sc["xyz"]) for sc in scans])
        mins = np.round(todos.min(axis=0) / 0.001).astype(np.int64)
        assert (np.round(todos.max(axis=0) / 0.001) - mins).max() < 2 ** coord_bits, "coordenadas nao cabem em coord_bits"
        inteiros = lambda xyz: np.round(np.asarray(xyz) / 0.001).astype(np.int64) - mins
        campos = [f'<{c} type="ScaledInteger" minimum="{mins[k]}" maximum="{mins[k] + 2 ** coord_bits - 1}" scale="0.001" offset="0"/>'
                  for k, c in enumerate(nomes_xyz)]
    else:
        campos = [_campo(c, precisao) for c in nomes_xyz]
    if "linhacoluna" in extras:   # indices de 12 e 14 bits (largura incomum, como nos E57 estruturados da Faro)
        campos += [_campo("rowIndex", "int", 0, 3413), _campo("columnIndex", "int", 0, 8277)]
    if "estado2bits" in extras: campos.append(_campo("cartesianInvalidState", "int", 0, 2))
    if "bit1" in extras: campos.append(_campo("bitUm", "int", 0, 1))
    if "intensidade" in extras: campos.append(_campo("intensity", "int", 0, 255))
    if "intensidade_float" in extras: campos.append('<intensity type="Float" precision="single" minimum="0" maximum="255"/>')
    if "cor" in extras: campos += [_campo(c, "int", 0, 255) for c in ("colorRed", "colorGreen", "colorBlue")]
    if "cor16" in extras: campos += [_campo(c, "int", 0, 65535) for c in ("colorRed", "colorGreen", "colorBlue")]
    if "cor_float" in extras: campos += [f'<{c} type="Float" precision="single" minimum="0" maximum="1"/>' for c in ("colorRed", "colorGreen", "colorBlue")]
    proto = "".join(campos)
    logico = bytearray(b"\0" * 48)                      # cabecalho (preenchido no fim)
    secoes = []
    for sc in scans:
        xyz = np.asarray(sc["xyz"]); n = len(xyz)
        if esferico:
            r = np.linalg.norm(xyz, axis=1); xyz = np.column_stack([r, np.arctan2(xyz[:, 1], xyz[:, 0]), np.arcsin(xyz[:, 2] / r)])
        rng = np.random.default_rng(0)
        data_off = None
        pacotes = bytearray()
        rgb = np.asarray(sc["rgb"], np.uint8) if sc.get("rgb") is not None else rng.integers(0, 256, (n, 3)).astype(np.uint8)
        inten = np.asarray(sc["intensidade"]) if sc.get("intensidade") is not None else rng.integers(0, 256, n)
        if inteiros:
            ints = inteiros(xyz); fluxos = [_empacota_bits(ints[:, k], coord_bits) for k in range(3)]
            corte = lambda i: len(fluxos[0]) if i >= n else min(i * coord_bits // 8 + 1, len(fluxos[0])) if i else 0   # +1: o valor i atravessa o pacote
        for a in range(0, n, bloco):
            b = xyz[a:a + bloco]; m = len(b)
            if inteiros: streams = [fl[corte(a):corte(a + m)] for fl in fluxos]
            else: streams = [b[:, k].astype(dt).tobytes() for k in range(3)]
            if "linhacoluna" in extras:
                streams += [rng.integers(0, 256, -(-m * 12 // 8)).astype(np.uint8).tobytes(), rng.integers(0, 256, -(-m * 14 // 8)).astype(np.uint8).tobytes()]
            if "estado2bits" in extras: streams.append(_bits(np.zeros(m, np.uint8), 2))  # 0 = valido
            if "bit1" in extras: streams.append(_bits(rng.integers(0, 2, m), 1))
            c = rgb[a:a + m]; it = inten[a:a + m]
            if "intensidade" in extras: streams.append(it.astype(np.uint8).tobytes())
            if "intensidade_float" in extras: streams.append(it.astype("<f4").tobytes())
            if "cor" in extras: streams += [c[:, k].tobytes() for k in range(3)]
            if "cor16" in extras: streams += [(c[:, k].astype("<u2") * 257).astype("<u2").tobytes() for k in range(3)]
            if "cor_float" in extras: streams += [(c[:, k] / 255.0).astype("<f4").tobytes() for k in range(3)]
            corpo = struct.pack("<H", len(streams)) + struct.pack("<%dH" % len(streams), *[len(s) for s in streams]) + b"".join(streams)
            tam = 4 + len(corpo); pad = (-tam) % 4; tam += pad
            pacotes += struct.pack("<BBH", 1, 0, tam - 1) + corpo + b"\0" * pad
        secoes.append((sc, n, bytes(pacotes)))
    fis = lambda L: (L // 1020) * 1024 + L % 1020
    offs = []
    for sc, n, pac in secoes:
        ini = len(logico)
        hdr = struct.pack("<B7xQQQ", 1, 32 + len(pac), fis(ini + 32), 0)
        logico += hdr + pac
        if len(logico) % 4: logico += b"\0" * (4 - len(logico) % 4)
        offs.append(ini)
    xml_sc = ""
    for (sc, n, _), ini in zip(secoes, offs):
        pose = ""
        if sc.get("pose") is not None:
            w, x, y, z, tx, ty, tz = sc["pose"]
            pose = (f'<pose type="Structure"><rotation type="Structure"><w type="Float">{w}</w><x type="Float">{x}</x>'
                    f'<y type="Float">{y}</y><z type="Float">{z}</z></rotation><translation type="Structure">'
                    f'<x type="Float">{tx}</x><y type="Float">{ty}</y><z type="Float">{tz}</z></translation></pose>')
        limites = ""
        if sc.get("limites"):   # cartesianBounds (do xyz do scan, sem pose), como os E57 de scanners gravam
            xyz_l = np.asarray(sc["xyz"], float)
            lo, hi = xyz_l.min(axis=0), xyz_l.max(axis=0)
            limites = '<cartesianBounds type="Structure">' + "".join(
                f'<{e}{t} type="Float">{v!r}</{e}{t}>' for k, e in enumerate("xyz") for t, v in (("Minimum", float(lo[k])), ("Maximum", float(hi[k])))) + '</cartesianBounds>'
        xml_sc += (f'<vectorChild type="Structure"><name type="String"><![CDATA[{sc["nome"]}]]></name>'
                   f'<guid type="String"><![CDATA[{{00000000-0000-0000-0000-{ini:012d}}}]]></guid>{pose}{limites}'
                   f'<points type="CompressedVector" fileOffset="{fis(ini)}" recordCount="{n}">'
                   f'<prototype type="Structure">{proto}</prototype>'
                   f'<codecs type="Vector" allowHeterogeneousChildren="1"/></points></vectorChild>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?><e57Root type="Structure" xmlns="http://www.astm.org/COMMIT/E57/2010-e57-v1.0">'
           '<formatName type="String"><![CDATA[ASTM E57 3D Imaging Data File]]></formatName>'
           '<guid type="String"><![CDATA[{00000000-0000-0000-0000-000000000000}]]></guid>'
           '<versionMajor type="Integer">1</versionMajor><versionMinor type="Integer">0</versionMinor>'
           '<e57LibraryVersion type="String"><![CDATA[teste]]></e57LibraryVersion>'
           f'<data3D type="Vector" allowHeterogeneousChildren="1">{xml_sc}</data3D></e57Root>').encode()
    if len(logico) % 4: logico += b"\0" * (4 - len(logico) % 4)
    xml_ini = len(logico); logico += xml
    n_pag = -(-len(logico) // 1020)
    comp = n_pag * 1024
    logico[:48] = struct.pack("<8sIIQQQQ", b"ASTM-E57", 1, 0, comp, fis(xml_ini), len(xml), 1024)
    with open(path, "wb") as f:
        for a in range(0, len(logico), 1020):
            pg = bytes(logico[a:a + 1020]).ljust(1020, b"\0")
            f.write(pg + struct.pack(">I", _crc32c(pg)))
