"""leitura.ler_nuvem: nuvem reduzida com cor e intensidade, escolha de camadas e igualdade com o leitor atual."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from e57_sintetico import escreve_e57  # noqa: E402

from tls_mangue import e57_stream  # noqa: E402
from tls_mangue.io_clouds import read_cloud, thin_voxel, thin_voxel_idx  # noqa: E402
from tls_mangue.leitura import ler_nuvem  # noqa: E402


def _ler_antigo(src, thin):
    """Parte numerica de mangue_app.leitor.ler (sem as linhas de stdout): devolve (loc, origin)."""
    e57 = src.lower().endswith(".e57")
    raw = read_cloud(src, thin=thin if e57 else None)
    origin = raw.min(axis=0)
    loc = (raw - origin).astype(np.float32)
    del raw
    if not e57:
        loc = thin_voxel(loc, thin)
    return loc, origin


def test_thin_voxel_idx_igual_thin_voxel():
    xyz = np.random.default_rng(1).uniform(0, 3, (10_000, 3))
    idx = thin_voxel_idx(xyz, .02)
    assert idx.dtype == np.int64 and (np.diff(idx) > 0).all()
    assert np.array_equal(xyz[idx], thin_voxel(xyz, .02))


def test_e57_identico_ao_leitor_atual(tmp_path):
    rng = np.random.default_rng(2)
    a = rng.uniform(0, 4, (9000, 3)); b = rng.uniform(2, 6, (5000, 3))
    f = str(tmp_path / "s.e57")
    escreve_e57(f, [dict(nome="a", xyz=a), dict(nome="b", xyz=b)], extras=("estado2bits", "cor"), bloco=1024)
    loc, origin = _ler_antigo(f, .02)
    n = ler_nuvem(f, .02)
    assert np.array_equal(n.local, loc) and n.local.dtype == np.float32
    assert np.array_equal(n.origem, origin)
    assert n.rgb.shape == (len(loc), 3) and n.rgb.dtype == np.uint8
    assert n.info["leitor"] == "e57_blocos" and n.info["camadas"] == [0, 1]


def test_cor_alinhada_apos_reducao(tmp_path):
    ijk = np.random.default_rng(3).integers(0, 40, (3000, 3))
    ijk = np.unique(ijk, axis=0)
    ijk = np.vstack([ijk, ijk])                      # pontos repetidos: a reducao descarta metade
    xyz = ijk * 0.1 + [500.0, 7000.0, 3.0]
    rgb = (ijk % 256).astype(np.uint8)
    f = str(tmp_path / "c.e57")
    escreve_e57(f, [dict(nome="a", xyz=xyz, rgb=rgb)], extras=("cor",), precisao="double", bloco=1024)
    n = ler_nuvem(f, .02)
    assert len(n.local) == len(ijk) // 2
    abs_ = n.local.astype(np.float64) + n.origem
    pos = np.rint((abs_ - [500.0, 7000.0, 3.0]) / 0.1).astype(int)
    assert np.array_equal(n.rgb, (pos % 256).astype(np.uint8))


def test_intensidade_alinhada(tmp_path):
    ijk = np.unique(np.random.default_rng(4).integers(0, 30, (2000, 3)), axis=0)
    xyz = ijk * 0.1
    f = str(tmp_path / "i.e57")
    escreve_e57(f, [dict(nome="a", xyz=xyz, intensidade=ijk[:, 0] % 256)], extras=("intensidade",), precisao="double")
    n = ler_nuvem(f, .02)
    pos = np.rint((n.local.astype(np.float64) + n.origem) / 0.1).astype(int)
    assert n.intensidade.dtype == np.uint16 and n.rgb is None
    assert np.array_equal(n.intensidade, (pos[:, 0] % 256) * 257)


def _dois_scans(tmp_path):
    rng = np.random.default_rng(5)
    a = rng.uniform(-5, -1, (2000, 3)); b = rng.uniform(11, 15, (2000, 3))
    f = str(tmp_path / "d.e57")
    escreve_e57(f, [dict(nome="a", xyz=a), dict(nome="b", xyz=b)], extras=("cor",))
    return f


def test_camadas_escolhidas(tmp_path):
    f = _dois_scans(tmp_path)
    n = ler_nuvem(f, .02, camadas=[1])
    assert (n.local[:, 0] + n.origem[0] > 10).all() and n.info["camadas"] == [1]
    with pytest.raises(ValueError, match="Camada inexistente no arquivo: 5. O arquivo tem 2 camadas"):
        ler_nuvem(f, .02, camadas=[5])


def test_progresso_conta_so_camadas_escolhidas(tmp_path):
    f = _dois_scans(tmp_path)
    chamadas = []
    ler_nuvem(f, .02, camadas=[1], progresso=lambda fr, m: chamadas.append((fr, m)))
    assert chamadas and chamadas[-1][0] == 1.0
    assert all(0 <= fr <= 1 and m.startswith("Lendo") for fr, m in chamadas)


def test_e57_sem_cor(tmp_path):
    xyz = np.random.default_rng(6).uniform(0, 3, (3000, 3))
    f = str(tmp_path / "n.e57")
    escreve_e57(f, [dict(nome="a", xyz=xyz)], extras=("estado2bits",))
    n = ler_nuvem(f, .02)
    assert n.rgb is None and n.intensidade is None


def test_queda_para_pacote_e57(tmp_path, monkeypatch, caplog):
    f = _dois_scans(tmp_path)

    def falha(*a, **k):
        raise NotImplementedError("campo nao suportado")
    monkeypatch.setattr(e57_stream, "ler_scan", falha)
    with caplog.at_level("WARNING", logger="tls_mangue"):
        n = ler_nuvem(f, .02, camadas=[1])
    assert n.info["leitor"] == "e57_pacote" and n.rgb is None and n.intensidade is None
    assert n.info["camadas"] is None
    assert "leitor lento (pacote e57): NotImplementedError: campo nao suportado" in caplog.text
    assert "camadas" in caplog.text and "ignorad" in caplog.text


def test_texto_identico_ao_leitor_atual(tmp_path):
    xyz = np.random.default_rng(7).uniform(0, 5, (4000, 3)) + [300000.0, 9000000.0, 0]
    f = str(tmp_path / "t.xyz")
    np.savetxt(f, xyz, fmt="%.4f")
    loc, origin = _ler_antigo(f, .05)
    n = ler_nuvem(f, .05)
    assert np.array_equal(n.local, loc) and np.array_equal(n.origem, origin)
    assert n.rgb is None and n.intensidade is None
    assert n.info["leitor"] == "texto" and n.info["camadas"] is None


def test_las_ainda_nao(tmp_path):
    with pytest.raises(NotImplementedError):
        ler_nuvem(str(tmp_path / "x.las"), .02)


def test_queda_para_pacote_em_qualquer_falha_dos_blocos(tmp_path, monkeypatch, caplog):
    f = _dois_scans(tmp_path)

    def falha(*a, **k):
        raise RuntimeError("xml estranho")
    monkeypatch.setattr(e57_stream, "listar_scans", falha)
    with caplog.at_level("WARNING", logger="tls_mangue"):
        n = ler_nuvem(f, .02)
    assert n.info["leitor"] == "e57_pacote" and len(n.local)
    assert "leitor lento (pacote e57): RuntimeError: xml estranho" in caplog.text
