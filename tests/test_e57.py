"""Leitura de E57: leitor em blocos com campos extras de largura incomum (estado de 2 bits, cor, intensidade),
pose por estacao e ausencia de fallback para o pacote `e57` (que carrega tudo na RAM)."""
import os
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).parent))
from e57_sintetico import escreve_e57  # noqa: E402

from tls_mangue import io_clouds  # noqa: E402
from tls_mangue.e57_stream import ler_scan_xyz, listar_scans  # noqa: E402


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
