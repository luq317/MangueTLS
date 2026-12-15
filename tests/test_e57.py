"""Leitura de E57: leitor em blocos com campos extras de largura incomum (estado de 2 bits, cor, intensidade),
pose por estacao e ausencia de fallback para o pacote `e57` (que carrega tudo na RAM)."""
import os
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).parent))
from e57_sintetico import escreve_e57, _empacota_bits  # noqa: E402

from tls_mangue import io_clouds  # noqa: E402
from tls_mangue.e57_stream import ler_scan, ler_scan_xyz, listar_scans, tem_cor, tem_intensidade  # noqa: E402


@pytest.fixture
def sem_pacote_e57(monkeypatch):
    """Se a leitura cair no pacote `e57`, o import falha e o teste quebra (prova que nao houve fallback)."""
    monkeypatch.setitem(sys.modules, "e57", None)


def _verdade():
    rng = np.random.default_rng(3)
    a = rng.uniform(0, 20, (6000, 3)); b = rng.uniform(0, 20, (3000, 3))
    return a, b


@pytest.mark.parametrize("extras", [("estado2bits",), ("bit1",), ("estado2bits", "bit1", "intensidade", "cor"), ()])
def test_campo_extra_nao_derruba(tmp_path, sem_pacote_e57, extras):
    a, b = _verdade()
    f = tmp_path / "s.e57"
    escreve_e57(f, [dict(nome="a", xyz=a), dict(nome="b", xyz=b, pose=(1, 0, 0, 0, 100.0, 0, 0))], extras=extras)
    X = io_clouds.read_cloud(f)                     # sem thin: devolve tudo, em blocos
    esperado = np.vstack([a, b + [100.0, 0, 0]])
    assert len(X) == len(esperado)
    d, _ = cKDTree(esperado).query(X)
    assert d.max() < 1e-4                           # float32 do arquivo


def test_ler_scan_xyz_ignora_campos_extras(tmp_path):
    a, _ = _verdade()
    f = tmp_path / "s.e57"
    escreve_e57(f, [dict(nome="a", xyz=a)], extras=("estado2bits", "bit1", "cor"), bloco=1000)
    sc = listar_scans(str(f))
    B = np.concatenate(list(ler_scan_xyz(str(f), sc[0], bloco=2000)))
    assert np.abs(B - a).max() < 1e-4


def test_double_e_pose_com_rotacao(tmp_path, sem_pacote_e57):
    a, _ = _verdade()
    f = tmp_path / "s.e57"
    s = np.sqrt(0.5)                                  # rotacao de 90 graus em z + translacao
    escreve_e57(f, [dict(nome="a", xyz=a, pose=(s, 0, 0, s, 5.0, 6.0, 7.0))], extras=("estado2bits",), precisao="double")
    X = io_clouds.read_cloud(f)
    esperado = np.column_stack([-a[:, 1] + 5.0, a[:, 0] + 6.0, a[:, 2] + 7.0])
    assert np.abs(X - esperado).max() < 5e-4           # leitura relativa em float32 (~0,1 mm)


def test_thin_com_campo_extra(tmp_path, sem_pacote_e57):
    a, b = _verdade()
    f = tmp_path / "s.e57"
    escreve_e57(f, [dict(nome="a", xyz=a), dict(nome="b", xyz=b)], extras=("estado2bits", "cor"))
    X = io_clouds.read_cloud(f, thin=1.0)
    assert 0 < len(X) <= 21 ** 3 and len(X) < len(a)


def test_esferico_com_indices_12_e_14_bits(tmp_path, sem_pacote_e57):
    """E57 estruturado (Faro): so coordenadas esfericas e indices de linha/coluna de 12 e 14 bits (como F2_RECORTE.e57)."""
    a, b = _verdade()
    a = a + 1.0                                       # evita o ponto na origem (distancia 0)
    f = tmp_path / "s.e57"
    escreve_e57(f, [dict(nome="a", xyz=a), dict(nome="b", xyz=b + 1.0, pose=(1, 0, 0, 0, 100.0, 0, 0))],
                extras=("linhacoluna", "cor"), esferico=True)
    X = io_clouds.read_cloud(f)
    esperado = np.vstack([a, b + 1.0 + [100.0, 0, 0]])
    assert len(X) == len(esperado)
    d, _ = cKDTree(esperado).query(X)
    assert d.max() < 5e-4


def test_sem_coordenadas_levanta_not_implemented(tmp_path):
    """Sem coordenadas (nem cartesianas nem esfericas) o leitor em blocos desiste de forma explicita."""
    a, _ = _verdade()
    f = tmp_path / "s.e57"
    escreve_e57(f, [dict(nome="a", xyz=a)], extras=())
    sc = listar_scans(str(f))
    sc[0]["campos"] = [c for c in sc[0]["campos"] if c["nome"] != "cartesianZ"]
    with pytest.raises(NotImplementedError):
        next(ler_scan_xyz(str(f), sc[0]))


def _le_tudo(f, **kw):
    """Concatena xyz e extras de `ler_scan` em todos os scans do arquivo."""
    sc = listar_scans(str(f)); xs = []; ex = {}
    for s in sc:
        for B, e in ler_scan(str(f), s, bloco=1500, **kw):
            xs.append(B)
            for k, v in e.items(): ex.setdefault(k, []).append(v)
    return np.concatenate(xs), {k: np.concatenate(v) for k, v in ex.items()}


@pytest.mark.parametrize("largura", [11, 13, 23])
def test_inteiro_empacotado_igual_ao_pacote_e57(tmp_path, largura):
    """ScaledInteger de 11, 13 e 23 bits (valores que atravessam pacotes) bate com o pacote `e57`, o oraculo do formato."""
    import e57
    rng = np.random.default_rng(5)
    a = rng.uniform(0, 2.0, (3000, 3)); b = rng.uniform(0, 2.0, (2500, 3))
    f = tmp_path / "s.e57"
    escreve_e57(f, [dict(nome="a", xyz=a), dict(nome="b", xyz=b)], extras=("cor",), coord_bits=largura)
    sc = listar_scans(str(f))
    X = np.concatenate([B for s in sc for B in ler_scan_xyz(str(f), s, bloco=1700)])
    ref = e57.read_points(str(f)).points[:, :3]
    assert X.shape == ref.shape and np.allclose(X, ref, atol=1e-9)


def test_empacota_bits_continuo():
    """Valores de 11 bits ficam colados: o 2o valor comeca no bit 11 do fluxo, no meio do 2o byte."""
    assert _empacota_bits([0x7FF, 0x001], 11) == bytes([0xFF, 0x0F, 0x00])


@pytest.mark.parametrize("w", [1, 3, 7, 9, 12, 14, 17, 31, 33, 53, 64])
def test_decoder_qualquer_largura_em_pedacos(w):
    """O decodificador devolve os mesmos inteiros quando os bytes chegam em pedacos de tamanho qualquer."""
    from tls_mangue.e57_stream import _Decoder
    v = np.random.default_rng(w).integers(0, 2 ** min(w, 63), 777, dtype=np.uint64)
    dados = _empacota_bits(v, w); mx = 2 ** w - 1
    d = _Decoder(dict(nome="x", tipo="Integer", precisao=None, minimo="0", maximo=str(mx), escala=None, deslocamento=None))
    saida = [d(dados[a:a + 5]) for a in range(0, len(dados), 5)]
    got = np.concatenate(saida)[:len(v)]            # o ultimo byte do fluxo e completado com zeros
    assert len(got) == len(v) and np.array_equal(got, v.astype(np.float64))


def test_decoder_campo_constante_nao_consome_bytes():
    from tls_mangue.e57_stream import _Decoder
    d = _Decoder(dict(nome="x", tipo="ScaledInteger", precisao=None, minimo="5", maximo="5", escala="0.5", deslocamento="1"))
    assert d.const == 3.5 and d.w == 0


def test_cor_0_255_lida(tmp_path):
    a, _ = _verdade(); rgb = np.random.default_rng(1).integers(0, 256, (len(a), 3)).astype(np.uint8)
    f = tmp_path / "s.e57"
    escreve_e57(f, [dict(nome="a", xyz=a, rgb=rgb)], extras=("cor",))
    sc = listar_scans(str(f))[0]
    assert tem_cor(sc) and not tem_intensidade(sc)
    X, ex = _le_tudo(f)
    assert ex["rgb"].dtype == np.uint8 and np.array_equal(ex["rgb"], rgb) and "intensidade" not in ex


def test_cor_float_0_1_e_cor16_escaladas(tmp_path):
    """Review Focus 1: cor fora de 0..255 (Float 0..1, Integer 0..65535) volta em 0..255, sem ficar preta nem estourada."""
    a, _ = _verdade(); rgb = np.random.default_rng(2).integers(0, 256, (len(a), 3)).astype(np.uint8)
    for extra in ("cor_float", "cor16"):
        f = tmp_path / f"{extra}.e57"
        escreve_e57(f, [dict(nome="a", xyz=a, rgb=rgb)], extras=(extra,))
        X, ex = _le_tudo(f)
        assert ex["rgb"].dtype == np.uint8
        assert np.abs(ex["rgb"].astype(int) - rgb.astype(int)).max() <= (1 if extra == "cor_float" else 0), extra


def test_intensidade_float_vira_uint16(tmp_path):
    a, _ = _verdade(); v = np.random.default_rng(4).uniform(0, 255, len(a))
    f = tmp_path / "s.e57"
    escreve_e57(f, [dict(nome="a", xyz=a, intensidade=v)], extras=("intensidade_float",))
    assert tem_intensidade(listar_scans(str(f))[0])
    X, ex = _le_tudo(f)
    esperado = np.round(v.astype(np.float32) / 255 * 65535)
    assert ex["intensidade"].dtype == np.uint16 and np.abs(ex["intensidade"].astype(float) - esperado).max() <= 1


def test_xyz_igual_com_e_sem_atributos(tmp_path):
    a, b = _verdade()
    f = tmp_path / "s.e57"
    escreve_e57(f, [dict(nome="a", xyz=a), dict(nome="b", xyz=b, pose=(1, 0, 0, 0, 10.0, 0, 0))], extras=("estado2bits", "intensidade", "cor"))
    X1, ex1 = _le_tudo(f, atributos=True); X0, ex0 = _le_tudo(f, atributos=False)
    assert np.array_equal(X1, X0) and set(ex1) == {"rgb", "intensidade"} and ex0 == {}
    assert np.array_equal(X0, np.concatenate([B for s in listar_scans(str(f)) for B in ler_scan_xyz(str(f), s, bloco=1500)]))


# ---- dados reais (ignorados sem MANGUE_BANCADA; nenhum dado entra no repositorio) ----
BANCADA = os.environ.get("MANGUE_BANCADA")
dados_reais = pytest.mark.skipif(not BANCADA, reason="defina MANGUE_BANCADA (ex.: ~/MangueTLS_bancada)")

_LE = ("import sys, resource, numpy as np\n"
       "from tls_mangue.io_clouds import read_cloud\n"
       "X = read_cloud(sys.argv[1], thin=0.02)\n"
       "pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == 'darwin' else 1024)\n"
       "print('RESULT', len(X), pico)\n")


@dados_reais
@pytest.mark.parametrize("parcela", ["F3", "H2"])
def test_real_le_em_blocos_com_pouca_memoria(parcela):
    """A leitura em blocos nao cai no pacote `e57`, o pico fica abaixo de 3 GB e a nuvem a 2 cm tem numero de
    pontos igual ao do LAZ de dados/<P>/ (gerado com a grade antiga) a +-1,5%: a grade de voxel (agora ancorada no minimo
    global) muda a contagem em ate ~1%."""
    import subprocess
    import laspy
    b = Path(BANCADA).expanduser() / "dados" / parcela
    raiz = Path(__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, "-c", _LE, str(b / f"{parcela}.e57")], capture_output=True, text=True, cwd=raiz,
                       env={**os.environ, "PYTHONPATH": str(raiz)}, timeout=600)
    assert r.returncode == 0, r.stderr[-500:]
    assert "leitura em blocos nao se aplica" not in r.stdout, r.stdout
    linha = [x for x in r.stdout.splitlines() if x.startswith("RESULT")][0].split()
    n, pico = int(linha[1]), int(linha[2])
    assert pico < 3 * 1024 ** 3, f"pico {pico / 1024 ** 3:.2f} GB"
    n_laz = laspy.open(str(b / f"{parcela}_2cm.laz")).header.point_count
    assert abs(n - n_laz) <= 0.015 * n_laz, (n, n_laz)


def test_grade_independe_da_ordem_dos_scans(tmp_path, sem_pacote_e57):
    """A origem da grade de voxel e o minimo global dos pontos: a nuvem reduzida nao depende da ordem dos scans/blocos."""
    a, b = _verdade()
    sa = dict(nome="a", xyz=a); sb = dict(nome="b", xyz=b, pose=(1, 0, 0, 0, 100.0, 0, 0))
    f1, f2 = tmp_path / "ab.e57", tmp_path / "ba.e57"
    escreve_e57(f1, [sa, sb]); escreve_e57(f2, [sb, sa])
    X1 = io_clouds.read_cloud(f1, thin=0.5); X2 = io_clouds.read_cloud(f2, thin=0.5)
    # ordem de saida difere; o conjunto de voxels ocupados (relativo ao minimo global) e igual
    mn = np.vstack([a, b + [100.0, 0, 0]]).min(axis=0)
    v = lambda X: set(map(tuple, np.floor((X - mn) / 0.5 + 1e-6).astype(int)))
    assert v(X1) == v(X2)
    assert len(X1) == len(X2)


def test_decoder_largura_pelo_bit_length_sem_erro_de_float():
    """2**60 valores: log2(2**60 + 1) arredonda para 60 em float64 e perderia um bit; bit_length e exato."""
    from tls_mangue.e57_stream import _Decoder
    d = _Decoder(dict(nome="x", tipo="Integer", precisao=None, minimo="0", maximo=str(2 ** 60), escala=None, deslocamento=None))
    assert d.w == 61


def test_fluxo_de_poucos_bits_nao_passa_de_n_pontos(tmp_path):
    """Com 2 bits por coordenada o ultimo byte do fluxo traz bits de enchimento que valem como valores extras: o leitor corta em scan['n']."""
    f = tmp_path / "p.e57"
    xyz = np.array([[0.0, 0.0, 0.0], [0.001, 0.002, 0.003], [0.003, 0.001, 0.0]])
    escreve_e57(f, [dict(nome="a", xyz=xyz)], extras=("estado2bits",), coord_bits=2)
    sc = listar_scans(str(f))[0]
    total = sum(len(B) for B, _ in ler_scan(str(f), sc, atributos=False))
    assert total == 3
