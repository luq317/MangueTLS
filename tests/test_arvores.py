import numpy as np
import pandas as pd
import pytest

from tls_mangue.arvores import agrupar_fustes, tabela_arvores
from tls_mangue.plot_metrics import aggregate


def _fuste(x, y, dbh=20.0, h=5.0, flags="", inclinado=None):
    if inclinado is None:
        bx, by = [0.0, x], [0.0, y]
    else:
        bx, by = [inclinado[0], x - 0.5 * inclinado[0]], [inclinado[1], y - 0.5 * inclinado[1]]
    return {"x": x, "y": y, "dbh_cm": dbh, "basal_area_m2": np.pi * (dbh / 200) ** 2,
            "height_m": h, "flags": flags, "z_min": 0.5, "quality": 1.0, "_bx": bx, "_by": by}


def _df(rows):
    return pd.DataFrame(rows)


def test_bases_proximas_mesma_arvore():
    s = agrupar_fustes(_df([_fuste(0, 0), _fuste(0.3, 0)]))
    assert s.name == "arvore_id"
    assert s.nunique() == 1 and s.iloc[0] == 1


def test_bases_distantes_arvores_diferentes():
    s = agrupar_fustes(_df([_fuste(0, 0), _fuste(0.8, 0)]))
    assert s.nunique() == 2


def test_cadeia_ligacao_simples():
    s = agrupar_fustes(_df([_fuste(0, 0), _fuste(0.4, 0), _fuste(0.8, 0)]))
    assert s.nunique() == 1


def test_base_pelo_eixo_inclinado():
    # topos distantes (1,2 m), bases (z=0.5) a 0,2 m
    a = _fuste(0, 0)
    b = {**_fuste(1.2, 0), "_bx": [2.0, 0.2 - 1.0], "_by": [0.0, 0.0]}  # x(0.5)=0.2
    s = agrupar_fustes(_df([a, b]))
    assert s.nunique() == 1


def test_ids_ordenados_por_xy_e_a_partir_de_1():
    s = agrupar_fustes(_df([_fuste(5, 0), _fuste(0, 0), _fuste(0.2, 0)]))
    assert list(s) == [2, 1, 1]


def test_sem_eixo_usa_xy():
    d = _df([_fuste(0, 0), _fuste(0.3, 0)]).drop(columns=["_bx", "_by"])
    assert agrupar_fustes(d).nunique() == 1


def test_vazio():
    assert len(agrupar_fustes(_df([_fuste(0, 0)]).iloc[0:0])) == 0


def test_tabela_arvores_dois_fustes():
    d = _df([_fuste(0, 0, 20, 5, "A"), _fuste(0.3, 0, 15, 6, "B"), _fuste(5, 5, 10, 3, "")])
    t = tabela_arvores(d)
    assert list(t.columns) == ["arvore_id", "x", "y", "n_fustes", "dbhs_cm", "dbh_eq_cm",
                               "basal_area_m2", "height_m", "flags"]
    assert len(t) == 2
    r = t.iloc[0]
    assert r["n_fustes"] == 2 and r["dbhs_cm"] == "20.0;15.0"
    assert r["dbh_eq_cm"] == pytest.approx(25.0)
    assert r["basal_area_m2"] == pytest.approx(d["basal_area_m2"].iloc[:2].sum())
    assert r["height_m"] == 6 and r["x"] == pytest.approx(0.15)
    assert set(r["flags"].split(";")) == {"A", "B"}


def test_arvore_id_existente_respeitado():
    d = _df([_fuste(0, 0), _fuste(0.3, 0)])
    d["arvore_id"] = [7, 9]
    assert list(agrupar_fustes(d)) == [7, 9]
    assert len(tabela_arvores(d)) == 2


def test_arvore_id_ausente_ganha_id_novo():
    d = _df([_fuste(0, 0), _fuste(0.3, 0), _fuste(5, 5)])
    d["arvore_id"] = [4.0, np.nan, np.nan]
    assert list(agrupar_fustes(d)) == [4, 5, 6]
    assert len(tabela_arvores(d)) == 3
    d["arvore_id"] = [np.nan] * 3
    assert list(agrupar_fustes(d)) == [1, 2, 3]


def test_aggregate_conta_arvores_e_fustes():
    d = _df([_fuste(0, 0, 20), _fuste(0.3, 0, 15), _fuste(5, 5, 10)])
    a = aggregate(d, 100.0)
    assert a["n_stems"] == 3 and a["n_trees"] == 2
    assert a["density_ha"] == pytest.approx(3 / 0.01)
    assert a["trees_ha"] == pytest.approx(2 / 0.01)
    assert a["basal_area_m2ha"] == pytest.approx(d["basal_area_m2"].sum() / 0.01)


def test_tabela_arvores_leva_x_utm_y_utm_medios():
    d = _df([_fuste(0, 0, 20, 5), _fuste(0.3, 0, 15, 6), _fuste(5, 5, 10, 3)])
    d["x_utm"] = d["x"] + 500000.0
    d["y_utm"] = d["y"] + 9000000.0
    t = tabela_arvores(d)
    assert list(t.columns)[:5] == ["arvore_id", "x", "y", "x_utm", "y_utm"]
    assert t["x_utm"].iloc[0] == pytest.approx(500000.15) and t["y_utm"].iloc[0] == pytest.approx(9000000.0)
    assert len(tabela_arvores(d.iloc[0:0])) == 0
