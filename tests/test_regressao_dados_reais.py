"""Regressao do motor com nuvens reais (H2 e F3). Ignorado sem a variavel de ambiente MANGUE_BANCADA
(pasta da bancada, p.ex. ~/MangueTLS_bancada). Nenhum dado entra no repositorio.

Referencia atual: LEITOR CANONICO (leitor E57 em blocos, grade de voxel ancorada no minimo global dos pontos),
cinco parcelas (H2, I2, F3, F2 2023, F2 2024), params_v3.json + padroes dos pacotes 2 e 3 (recongelado em 15/12/2026; F3 re-congelado em 16/12/2026 com twin_radius: RMSE 3,573 -> 3,555), semente 0, avaliador avalia_unico.py da Etapa 2.
Dois portoes: (1) por parcela, igualdade exata (1e-3) com os numeros congelados enquanto o motor nao mudar de
proposito; (2) agregado das cinco: recall >= 0,815 e RMSE de DAP <= 4,4 cm (ruido medido: a grade de voxel sozinha
muda o RMSE de uma parcela em 2,5 a 3 cm e o recall agregado de 0,815 a 0,832). Os numeros da Etapa 2 (pacote `e57`,
mistura de leitores) ficam nos testes xfail no fim do arquivo, so como registro.
"""
import os
import sys
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

BANCADA = os.environ.get("MANGUE_BANCADA")
pytestmark = [pytest.mark.dados_reais,
              pytest.mark.skipif(not BANCADA, reason="defina MANGUE_BANCADA (ex.: ~/MangueTLS_bancada)")]

# (recall das vivas, RMSE do DAP em cm, vivas, pareadas, n do DAP), medidos em macOS/Python 3.11.
CANONICO = {
    "H2": (0.76923, 1.588, 26, 20, 18),
    "I2": (0.76, 4.471, 25, 19, 18),
    # F3 fora desde 18/12/2026 (fantasma de registro). Ultimo valor: (0.95652, 3.555, 46, 44, 44)
    "F2_2023": (0.91892, 4.248, 37, 34, 25),
    "F2_2024": (0.84, 3.041, 50, 42, 23),
}
PORTAO_RECALL, PORTAO_RMSE = 0.815, 4.4
# Padroes dos pacotes 2 e 3 (params_v3 fixa root_margin=0.10 e nao tem tilt_min_deg): valores atuais
# de Params. ground_regional_tol 0,6 e o filtro esparso (sparse_min_points 40 etc.) ja vem do padrao de Params.
NOVOS_PADROES = dict(root_margin=0.30, max_lean_deg=40.0, tilt_min_deg=10.0, tilt_link_max_deg=40.0)

# Linha de base da Etapa 2 com o pacote `e57` (H2 coincide; F3 coincide so no recall: 3,0948 veio de Linux/Python 3.10).
ESPERADO_ETAPA2 = {"H2": (0.7692, 2.5318)}


@pytest.fixture(scope="module")
def avaliador():
    b = Path(BANCADA).expanduser()
    sys.path.insert(0, str(b / "scripts" / "etapa2"))
    import avalia_unico
    from referencias import carrega_referencia
    yield b, avalia_unico, carrega_referencia
    sys.path.remove(str(b / "scripts" / "etapa2"))


def _roda(parcela, avaliador, tmp_path, forca_pacote=False):
    b, avalia_unico, carrega_referencia = avaliador
    from tls_mangue import io_clouds, pipeline
    from tls_mangue.config import Params

    orig = io_clouds._read_e57_blocos
    if forca_pacote:
        def _sem_blocos(*a, **k):
            raise NotImplementedError("usa o pacote e57, como a linha de base da Etapa 2")
        io_clouds._read_e57_blocos = _sem_blocos
    try:
        params = Params.from_json(b / "scripts" / "etapa2" / "config" / "params_v3.json")
        params = replace(params, **NOVOS_PADROES)  # params_v3 fixa root_margin 0,10; aqui valem os padroes novos
        pipeline.run(b / "dados" / parcela / f"{parcela}.e57", tmp_path, plot_id=parcela,
                     polygon=b / "referencias" / parcela / "poligono.csv", params=params, seed=0,
                     write_cloud=False, verbose=False, relatorio=False)
    finally:
        io_clouds._read_e57_blocos = orig
    return avalia_unico.avalia(pd.read_csv(tmp_path / "stems.csv"), carrega_referencia(b / "referencias" / parcela))


@pytest.fixture(scope="module")
def canonico(avaliador, tmp_path_factory):
    return {p: _roda(p, avaliador, tmp_path_factory.mktemp(p)) for p in CANONICO}


@pytest.mark.parametrize("parcela", list(CANONICO))
def test_canonico_por_parcela(parcela, canonico):
    recall, rmse, vivas, pareadas, n = CANONICO[parcela]
    res = canonico[parcela]
    assert res["n_anot_vivas_poligono"] == vivas and res["n_vivas_pareadas"] == pareadas
    assert res["recall_vivas"] == pytest.approx(recall, abs=1e-3)
    assert res["dap"]["rmse"] == pytest.approx(rmse, abs=1e-3)


def test_portao_agregado(canonico):
    vivas = sum(r["n_anot_vivas_poligono"] for r in canonico.values())
    par = sum(r["n_vivas_pareadas"] for r in canonico.values())
    n = sum(r["dap"]["n"] for r in canonico.values())
    rmse = (sum(r["dap"]["rmse"] ** 2 * r["dap"]["n"] for r in canonico.values()) / n) ** 0.5
    assert par / vivas >= PORTAO_RECALL
    assert rmse <= PORTAO_RMSE


# Testes antigos da Etapa 2 (leitor = pacote `e57`): mantidos como xfail documentado. A linha de base da Etapa 2 e mista
# (H2, I2, F3 com o pacote; F2 com o leitor em blocos) e depende da grade de voxel; nao e mais o arbitro.
@pytest.mark.xfail(reason="Referencia da Etapa 2 (pacote e57, Linux/Python 3.10): a grade de voxel muda o RMSE em ate 3 cm; "
                          "o arbitro agora e o leitor canonico.", strict=False)
@pytest.mark.parametrize("parcela", ["H2"])
def test_igual_a_etapa2_pacote_e57(parcela, avaliador, tmp_path):
    res = _roda(parcela, avaliador, tmp_path, forca_pacote=True)
    recall, rmse = ESPERADO_ETAPA2[parcela]
    assert res["recall_vivas"] == pytest.approx(recall, abs=1e-3)
    assert res["dap"]["rmse"] == pytest.approx(rmse, abs=1e-3)
