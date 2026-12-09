"""O dbscan (scipy) de tls_mangue.stems deve dar a mesma particao do sklearn DBSCAN.
Referencias geradas com sklearn (tests/data/gerar_dbscan_ref.py) e guardadas em tests/data/dbscan_ref.json."""
import json
from pathlib import Path
import numpy as np
import pytest
from tls_mangue.stems import dbscan

REF = json.loads((Path(__file__).parent / "data" / "dbscan_ref.json").read_text())


def _particao(lab):
    """Particao independente da numeracao: ruido a parte e conjunto de grupos."""
    lab = np.asarray(lab)
    ruido = frozenset(np.flatnonzero(lab < 0).tolist())
    grupos = frozenset(frozenset(np.flatnonzero(lab == c).tolist()) for c in np.unique(lab[lab >= 0]))
    return ruido, grupos


@pytest.mark.parametrize("caso", REF["casos"], ids=lambda c: c["nome"])
def test_particao_igual_ao_sklearn(caso):
    lab = dbscan(np.array(caso["xy"]), caso["eps"], caso["min_samples"])
    assert _particao(lab) == _particao(caso["labels"])
    # alem da particao, a numeracao tambem coincide (nucleos em ordem de indice)
    assert lab.tolist() == caso["labels"]


def test_vazio_e_sem_nucleo():
    assert dbscan(np.zeros((0, 2)), .05, 8).tolist() == []
    assert (dbscan(np.array([[0., 0.], [5., 5.]]), .05, 3) == -1).all()


def test_nao_importa_sklearn():
    import sys
    assert "sklearn" not in sys.modules
