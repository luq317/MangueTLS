"""recorte_arquivo.salvar_recorte_laz: grava o recorte em LAZ na resolucao original, com cor e intensidade."""
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest
from fastapi.testclient import TestClient
from matplotlib.path import Path as Poligono

sys.path.insert(0, str(Path(__file__).parent))
from e57_sintetico import escreve_e57  # noqa: E402
from test_servidor import abre, espera  # noqa: E402

from mangue_app.recorte_arquivo import salvar_recorte_laz  # noqa: E402
from mangue_app.servidor import criar_app  # noqa: E402
from mangue_app.sessao import ErroSessao  # noqa: E402

QUADRADO = np.array([[1.0, 1.0], [4.0, 1.0], [4.0, 4.0], [1.0, 4.0]])


def _e57(tmp_path, n=6000, nome="o.e57"):
    rng = np.random.default_rng(4)
    xyz = rng.uniform(0, 6, (n, 3)) + [500000.0, 7400000.0, 0.0]
    rgb = rng.integers(0, 256, (n, 3)).astype(np.uint8)
    f = str(tmp_path / nome)
    escreve_e57(f, [dict(nome="a", xyz=xyz, rgb=rgb)], extras=("cor", "intensidade"), precisao="double", bloco=1024)
    return f, xyz, rgb


def test_salvar_recorte_e57_so_pontos_dentro(tmp_path):
    f, xyz, rgb = _e57(tmp_path)
    origem = np.array([500000.0, 7400000.0, 0.0])
    r = salvar_recorte_laz(Path(f), tmp_path / "s.laz", QUADRADO, origem, None)
    esperado = Poligono(QUADRADO).contains_points(xyz[:, :2] - origem[:2])
    assert r["n"] == int(esperado.sum()) > 0 and r["aviso"] is None and r["caminho"] == str(tmp_path / "s.laz")
    las = laspy.read(str(tmp_path / "s.laz"))
    assert las.header.version.minor == 4 and las.header.point_format.id == 7 and las.header.point_count == r["n"]
    assert Poligono(QUADRADO).contains_points(np.column_stack([las.x, las.y]) - origem[:2]).all()
    # a ordem do arquivo e a mesma: a cor sai igual a original x 257
    assert np.array_equal(np.column_stack([las.red, las.green, las.blue]), rgb[esperado].astype(np.uint16) * 257)
    assert np.allclose(np.column_stack([las.x, las.y, las.z]), xyz[esperado], atol=1.5e-3)
    assert not (tmp_path / "s.laz.parcial").exists()


def test_e57_sem_cor_vira_formato_6(tmp_path):
    xyz = np.random.default_rng(1).uniform(0, 6, (3000, 3))
    f = str(tmp_path / "n.e57")
    escreve_e57(f, [dict(nome="a", xyz=xyz)], extras=("estado2bits",))
    r = salvar_recorte_laz(Path(f), tmp_path / "s.laz", QUADRADO, np.zeros(3), None)
    assert r["n"] > 0 and laspy.read(str(tmp_path / "s.laz")).header.point_format.id == 6


def _las(tmp_path, n=5000, cor=True):
    rng = np.random.default_rng(7)
    h = laspy.LasHeader(version="1.2", point_format=2 if cor else 1)
    h.scales = [0.01, 0.01, 0.01]; h.offsets = [500000.0, 7400000.0, 0.0]
    h.vlrs.append(laspy.vlrs.known.WktCoordinateSystemVlr("PROJCS[\"teste\"]"))
    las = laspy.LasData(h)
    las.x = 500000.0 + rng.uniform(0, 6, n); las.y = 7400000.0 + rng.uniform(0, 6, n); las.z = rng.uniform(0, 3, n)
    las.intensity = rng.integers(0, 65535, n).astype(np.uint16)
    if cor:
        las.red = rng.integers(0, 65536, n).astype(np.uint16); las.green = rng.integers(0, 65536, n).astype(np.uint16)
        las.blue = rng.integers(0, 65536, n).astype(np.uint16)
    p = tmp_path / "o.las"
    las.write(str(p))
    return p, laspy.read(str(p))


def test_salvar_recorte_las_mantem_escala_e_crs(tmp_path):
    p, orig = _las(tmp_path)
    origem = np.array([500000.0, 7400000.0, 0.0])
    r = salvar_recorte_laz(p, tmp_path / "s.laz", QUADRADO, origem, None)
    las = laspy.read(str(tmp_path / "s.laz"))
    assert np.allclose(las.header.scales, [0.01] * 3) and np.allclose(las.header.offsets, [500000.0, 7400000.0, 0.0])
    assert any(isinstance(v, laspy.vlrs.known.WktCoordinateSystemVlr) for v in las.header.vlrs)
    assert las.header.version.minor == 4 and las.header.point_format.id == 7 and len(las.points) == r["n"] > 0


def test_las_cor_16_bits_sai_igual(tmp_path):
    p, orig = _las(tmp_path)
    origem = np.array([500000.0, 7400000.0, 0.0])
    salvar_recorte_laz(p, tmp_path / "s.laz", QUADRADO, origem, None)
    las = laspy.read(str(tmp_path / "s.laz"))
    dentro = Poligono(QUADRADO).contains_points(np.column_stack([orig.x, orig.y]) - origem[:2])
    assert np.array_equal(las.red, orig.red[dentro]) and np.array_equal(las.blue, orig.blue[dentro])
    assert las.red.max() > 255   # nada de >> 8
    assert np.array_equal(las.intensity, orig.intensity[dentro])


def test_las_sem_cor_vira_formato_6(tmp_path):
    p, _ = _las(tmp_path, cor=False)
    salvar_recorte_laz(p, tmp_path / "s.laz", QUADRADO, np.array([500000.0, 7400000.0, 0.0]), None)
    assert laspy.read(str(tmp_path / "s.laz")).header.point_format.id == 6


def test_blocos_nao_mudam_resultado(tmp_path):
    p, _ = _las(tmp_path)
    origem = np.array([500000.0, 7400000.0, 0.0])
    salvar_recorte_laz(p, tmp_path / "a.laz", QUADRADO, origem, None, bloco=1000)
    salvar_recorte_laz(p, tmp_path / "b.laz", QUADRADO, origem, None, bloco=10**7)
    a, b = laspy.read(str(tmp_path / "a.laz")), laspy.read(str(tmp_path / "b.laz"))
    assert np.array_equal(a.x, b.x) and np.array_equal(a.red, b.red)
    f, _, _ = _e57(tmp_path)
    salvar_recorte_laz(Path(f), tmp_path / "c.laz", QUADRADO, origem, None, bloco=1000)
    salvar_recorte_laz(Path(f), tmp_path / "d.laz", QUADRADO, origem, None, bloco=10**7)
    c, d = laspy.read(str(tmp_path / "c.laz")), laspy.read(str(tmp_path / "d.laz"))
    assert len(c.points) > 0 and np.array_equal(c.x, d.x) and np.array_equal(c.green, d.green)


def test_vazio_levanta_erro_e_nao_deixa_arquivo(tmp_path):
    f, _, _ = _e57(tmp_path)
    with pytest.raises(ErroSessao, match="Nenhum ponto"):
        salvar_recorte_laz(Path(f), tmp_path / "s.laz", QUADRADO + 100, np.array([500000.0, 7400000.0, 0.0]), None)
    assert list(tmp_path.glob("s.laz*")) == []


def test_camadas_sobrepostas_geram_aviso_e_camada_escolhida(tmp_path):
    rng = np.random.default_rng(5)
    a = rng.uniform(0, 6, (3000, 3)); b = rng.uniform(1, 5, (2000, 3))
    f = str(tmp_path / "d.e57")
    escreve_e57(f, [dict(nome="a", xyz=a, limites=True), dict(nome="b", xyz=b, limites=True)], extras=("cor",))
    r = salvar_recorte_laz(Path(f), tmp_path / "s.laz", QUADRADO, np.zeros(3), [0, 1])
    assert r["aviso"] == "As camadas escolhidas se sobrepõem: o arquivo pode ter pontos repetidos."
    r1 = salvar_recorte_laz(Path(f), tmp_path / "t.laz", QUADRADO, np.zeros(3), [1])
    assert r1["aviso"] is None and r1["n"] < r["n"]


def test_queda_para_pacote_e57(tmp_path, monkeypatch, caplog):
    f, xyz, _ = _e57(tmp_path)
    from tls_mangue import e57_stream
    def quebra(*a, **k):
        raise RuntimeError("formato exotico")
        yield
    monkeypatch.setattr(e57_stream, "ler_scan", quebra)
    origem = np.array([500000.0, 7400000.0, 0.0])
    r = salvar_recorte_laz(Path(f), tmp_path / "s.laz", QUADRADO, origem, None)
    assert r["n"] == int(Poligono(QUADRADO).contains_points(xyz[:, :2] - origem[:2]).sum())
    assert laspy.read(str(tmp_path / "s.laz")).header.point_format.id == 6
    assert any("formato exotico" in m for m in caplog.messages)
    assert "sem cor" in r["aviso"] and "leitor lento" in r["aviso"]   # o leitor lento perde a cor (este arquivo tinha)


def test_api_salvar_recorte(tmp_path):
    from tls_mangue.synthetic import make_plot
    make_plot(seed=1, out_las=tmp_path / "sint.laz")
    app = criar_app(); cli = TestClient(app)
    abre(cli, tmp_path / "sint.laz", tmp_path / "p")
    s = app.state.estado.projeto.sessao
    c = s.origin[:2] + [3.0, 3.0]
    cli.post("/api/recorte", json=dict(poligono=[[c[0], c[1]], [c[0] + 8, c[1]], [c[0] + 8, c[1] + 8], [c[0], c[1] + 8]], coordenadas="utm")).raise_for_status()
    j = espera(cli, cli.post("/api/recorte/salvar"))
    assert j["estado"] == "concluida", j
    res = j["resultado"]
    assert res["n"] > 0 and Path(res["caminho"]).is_file() and res["caminho"].endswith("_recorte.laz")
    assert Path(res["caminho"]).parent == tmp_path / "p" / "exportacao"
    assert laspy.read(res["caminho"]).header.point_count == res["n"]


def test_camadas_none_vale_a_escolha_automatica(tmp_path):
    """Projeto antigo (sem info): camadas=None e a escolha automatica, a mesma de ler_nuvem. A camada contida nao entra de novo."""
    rng = np.random.default_rng(5)
    a = rng.uniform(0, 6, (3000, 3)); b = rng.uniform(1, 5, (2000, 3))
    f = str(tmp_path / "d.e57")
    escreve_e57(f, [dict(nome="grande", xyz=a, limites=True), dict(nome="contida", xyz=b, limites=True)], extras=("cor",))
    r = salvar_recorte_laz(Path(f), tmp_path / "s.laz", QUADRADO, np.zeros(3), None)
    so_a = int(Poligono(QUADRADO).contains_points(a[:, :2]).sum())
    assert r["n"] == so_a and r["aviso"] is None


def test_erro_de_gravacao_nao_cai_no_leitor_lento(tmp_path, monkeypatch):
    f, _, _ = _e57(tmp_path)

    def disco_cheio(self, *a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr("laspy.LasWriter.write_points", disco_cheio)
    monkeypatch.setattr("mangue_app.recorte_arquivo._grava_pacote", lambda *a, **k: pytest.fail("nao deve cair no leitor de memoria cheia"))
    with pytest.raises(ErroSessao, match="espaço no disco"):
        salvar_recorte_laz(Path(f), tmp_path / "s.laz", QUADRADO, np.array([500000.0, 7400000.0, 0.0]), None)
    assert list(tmp_path.glob("s.laz*")) == []


def test_falha_depois_de_gravar_pontos_nao_cai_no_leitor_lento(tmp_path, monkeypatch):
    f, _, _ = _e57(tmp_path)
    from tls_mangue import e57_stream
    original = e57_stream.ler_scan

    def quebra_no_3o_bloco(*a, **k):
        for i, item in enumerate(original(*a, **k)):
            if i == 2:
                raise RuntimeError("bug no meio")
            yield item
    monkeypatch.setattr(e57_stream, "ler_scan", quebra_no_3o_bloco)
    monkeypatch.setattr("mangue_app.recorte_arquivo._grava_pacote", lambda *a, **k: pytest.fail("ja havia pontos gravados"))
    # poligono que pega pontos ja nos 2 primeiros blocos
    with pytest.raises(RuntimeError, match="bug no meio"):
        salvar_recorte_laz(Path(f), tmp_path / "s.laz", np.array([[-1.0, -1.0], [7, -1], [7, 7], [-1, 7]]) + 0, np.array([500000.0, 7400000.0, 0.0]), None, bloco=1000)
    assert list(tmp_path.glob("s.laz*")) == []


def test_falta_de_memoria_ao_salvar_propaga(tmp_path, monkeypatch):
    f, _, _ = _e57(tmp_path)
    from tls_mangue import e57_stream

    def sem_memoria(*a, **k):
        raise MemoryError()
        yield
    monkeypatch.setattr(e57_stream, "ler_scan", sem_memoria)
    monkeypatch.setattr("mangue_app.recorte_arquivo._grava_pacote", lambda *a, **k: pytest.fail("nao deve cair no leitor de memoria cheia"))
    with pytest.raises(MemoryError):
        salvar_recorte_laz(Path(f), tmp_path / "s.laz", QUADRADO, np.array([500000.0, 7400000.0, 0.0]), None)
    assert list(tmp_path.glob("s.laz*")) == []
