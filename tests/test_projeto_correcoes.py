"""Correcoes (recorte, arvores, historico) sobrevivem a reabrir o projeto: com cache, com reler, com outra escolha de camadas
e com a origem deslocada; quando sao descartadas (outra nuvem ou outro voxel) o arquivo e guardado de lado."""
import json

import numpy as np
import pytest

from mangue_app.projeto import Projeto
from mangue_app.sessao import Sessao
from tests.e57_sintetico import escreve_e57


def _las(caminho, semente=0, deslocamento=(500000.0, 9000000.0, 5.0), n=4000):
    import laspy
    h = laspy.LasHeader(version="1.4", point_format=3)
    h.scales = [0.001] * 3
    h.offsets = list(deslocamento)
    las = laspy.LasData(h)
    xyz = np.random.default_rng(semente).uniform(0, 20, (n, 3)) + np.asarray(deslocamento)
    las.x, las.y, las.z = xyz[:, 0], xyz[:, 1], xyz[:, 2]
    las.write(str(caminho))
    return caminho


@pytest.fixture
def e57_duas_camadas(tmp_path):
    rng = np.random.default_rng(1)
    a, b = rng.uniform(0, 10, (6000, 3)), rng.uniform(3, 6, (3000, 3)) + np.array([40.0, 0, 0])  # camada 1 longe: outra origem
    arq = tmp_path / "duas.e57"
    escreve_e57(arq, [dict(nome="a", xyz=a, limites=True), dict(nome="b", xyz=b, limites=True)], extras=("cor",))
    return arq


def _arvore(x, y):
    return dict(plot="", x=x, y=y, dbh_cm=20.0, dbh_height_m=1.3, height_m=5.0, basal_area_m2=0.03, quality=0.7, flags="MANUAL", stem_id=1,
                _bx=[x], _by=[y], _r=0.1, sp="Rh", cond="v", deleted=False, origem="manual")


def _trabalha(p):
    """Recorte retangular girado + uma arvore + uma linha de historico, salvos no projeto."""
    s = p.sessao
    s.definir_recorte(s.crop["cx"] + 1.5, s.crop["cy"] - 2.0, 8.0, 6.0, 10.0)
    s.stems.append(_arvore(s.crop["cx"] + 0.5, s.crop["cy"] + 0.5))
    s.log.append(dict(acao="adicionar", id=1, x=round(s.stems[0]["x"], 2), y=round(s.stems[0]["y"], 2)))
    p.salvar()
    return dict(crop=dict(s.crop), x=s.stems[0]["x"], y=s.stems[0]["y"], origin=s.origin.copy())


def _confere(p, antes, dx=0.0, dy=0.0):
    s = p.sessao
    assert s.crop["cx"] == pytest.approx(antes["crop"]["cx"] + dx, abs=1e-6) and s.crop["cy"] == pytest.approx(antes["crop"]["cy"] + dy, abs=1e-6)
    assert (s.crop["w"], s.crop["h"], s.crop["ang"]) == (antes["crop"]["w"], antes["crop"]["h"], antes["crop"]["ang"])
    assert len(s.stems) == 1
    t = s.stems[0]
    assert t["x"] == pytest.approx(antes["x"] + dx, abs=1e-6) and t["y"] == pytest.approx(antes["y"] + dy, abs=1e-6)
    assert float(np.polyval(t["_bx"], 1.3)) == pytest.approx(antes["x"] + dx, abs=1e-6) and float(np.polyval(t["_by"], 1.3)) == pytest.approx(antes["y"] + dy, abs=1e-6)
    assert t["sp"] == "Rh" and t["cond"] == "v"


def test_reler_mantem_recorte_e_arvore(tmp_path):
    las = _las(tmp_path / "a.las")
    p = Projeto(tmp_path / "proj"); p.abrir(las); antes = _trabalha(p); p.fechar()
    q = Projeto(tmp_path / "proj"); q.abrir(las, reler=True)
    _confere(q, antes)
    assert "aviso_correcoes" not in q.info_carga or not q.info_carga["aviso_correcoes"]
    q.fechar()


def test_reabrir_normal_continua_mantendo(tmp_path):
    las = _las(tmp_path / "a.las")
    p = Projeto(tmp_path / "proj"); p.abrir(las); antes = _trabalha(p); p.fechar()
    q = Projeto(tmp_path / "proj"); q.abrir(las); _confere(q, antes); q.fechar()


def test_chave_de_camadas_none_igual_a_escolha_automatica(tmp_path, e57_duas_camadas):
    """O projeto foi gravado com camadas=None (0.3) e a tela pede a escolha automatica explicitamente: e a mesma leitura."""
    from tls_mangue.e57_stream import escolher_scans, listar_scans
    auto = escolher_scans(listar_scans(str(e57_duas_camadas)))
    p = Projeto(tmp_path / "proj"); p.abrir(e57_duas_camadas); antes = _trabalha(p); p.fechar()
    assert json.loads((tmp_path / "proj" / "parametros.json").read_text(encoding="utf-8"))["camadas"] is None
    q = Projeto(tmp_path / "proj")
    q.sessao._ler_em_processo = staticmethod(lambda *a, **k: pytest.fail("o cache valia: mesma leitura"))
    q.abrir(e57_duas_camadas, camadas=list(reversed(auto)))  # ordem diferente: tambem e igual
    _confere(q, antes)
    q.fechar()


def test_outras_camadas_mantem_trabalho_com_origem_deslocada(tmp_path, e57_duas_camadas):
    """Trocar a camada muda a origem local: as coordenadas guardadas sao deslocadas, a posicao no mundo (UTM) fica."""
    p = Projeto(tmp_path / "proj"); p.abrir(e57_duas_camadas, camadas=[0]); antes = _trabalha(p); p.fechar()
    q = Projeto(tmp_path / "proj"); q.abrir(e57_duas_camadas, camadas=[1])
    dx, dy = (antes["origin"] - q.sessao.origin)[:2]
    assert abs(dx) > 10  # a origem mudou de fato
    _confere(q, antes, dx, dy)
    t = q.sessao.stems[0]
    assert t["x"] + q.sessao.origin[0] == pytest.approx(antes["x"] + antes["origin"][0], abs=1e-6)
    h = q.sessao.log[-1]
    assert h["x"] == pytest.approx(round(antes["x"] + dx, 2), abs=0.011)
    q.fechar()


def test_origem_deslocada_no_poligono(tmp_path):
    las = _las(tmp_path / "a.las")
    p = Projeto(tmp_path / "proj"); p.abrir(las)
    s = p.sessao
    s.definir_poligono([[2, 2], [9, 2], [9, 8], [2, 8]])
    p.salvar(); p.fechar()
    par = json.loads((tmp_path / "proj" / "parametros.json").read_text(encoding="utf-8"))
    par["origem_xyz"] = [par["origem_xyz"][0] + 7.0, par["origem_xyz"][1] - 3.0, par["origem_xyz"][2]]  # como se o projeto tivesse sido gravado com outra origem
    (tmp_path / "proj" / "parametros.json").write_text(json.dumps(par), encoding="utf-8")
    q = Projeto(tmp_path / "proj"); q.abrir(las)
    # origem antiga - nova = (+7, -3): cada vertice anda (+7, -3)
    assert np.allclose(q.sessao.crop["poligono"], [[9, -1], [16, -1], [16, 5], [9, 5]])
    q.fechar()


@pytest.mark.parametrize("muda", ["nuvem", "voxel"])
def test_descartar_deixa_copia_de_seguranca(tmp_path, muda):
    a, b = _las(tmp_path / "a.las"), _las(tmp_path / "b.las", semente=5)
    p = Projeto(tmp_path / "proj"); p.abrir(a); _trabalha(p); p.fechar()
    original = (tmp_path / "proj" / "correcoes.json").read_text(encoding="utf-8")
    q = Projeto(tmp_path / "proj")
    if muda == "nuvem":
        q.abrir(b)
    else:
        q.abrir(a, voxel=0.05)
    copias = list((tmp_path / "proj").glob("correcoes_*.json"))
    assert len(copias) == 1 and copias[0].read_text(encoding="utf-8") == original
    assert len(q.sessao.stems) == 0
    assert "correcoes_" in q.info_carga["aviso_correcoes"] and "descartad" in q.info_carga["aviso_correcoes"]
    assert copias[0].name in (tmp_path / "proj" / "log.txt").read_text(encoding="utf-8")
    q.fechar()


def test_abrir_existente_reusa_camadas_gravadas(tmp_path, e57_duas_camadas):
    p = Projeto(tmp_path / "proj"); p.abrir(e57_duas_camadas, camadas=[1]); antes = _trabalha(p); p.fechar()
    q = Projeto(tmp_path / "proj")
    q.sessao._ler_em_processo = staticmethod(lambda *a, **k: pytest.fail("deveria reaproveitar o cache"))
    q.abrir_existente()
    assert q.camadas == [1]
    _confere(q, antes)
    q.fechar()
