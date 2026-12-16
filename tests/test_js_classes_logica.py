"""Parte pura do passo Classes e dos rizoforos na tela (cores, contagem, segmentos): roda no node, como test_js_recorte_campos."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
MODULO = RAIZ / "mangue_app" / "web" / "passos" / "classes_logica.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nao instalado")


def _node(expr):
    script = f'import("{MODULO.as_uri()}").then((m) => console.log(JSON.stringify({expr}))).catch((e) => {{ console.error(e); process.exit(1); }});'
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_contagem_por_classe_ordem_cores_e_percentual():
    linhas = _node('m.linhasContagem({solo: 50, tronco: 25, raiz: 5, outro: 20})')
    assert [l["chave"] for l in linhas] == ["solo", "tronco", "raiz", "outro"]
    assert [l["pct"] for l in linhas] == [50, 25, 5, 20]
    assert len({l["cor"] for l in linhas}) == 4
    assert linhas[0]["texto"] == "50 (50,0%)"
    assert "exploratório" in linhas[2]["nome"]


def test_contagem_vazia_nao_divide_por_zero():
    assert [l["n"] for l in _node("m.linhasContagem({})")] == [0, 0, 0, 0]
    assert all(l["pct"] == 0 for l in _node("m.linhasContagem(null)"))


def test_cor_da_raiz_difere_do_laranja_de_baixa_confianca():
    assert _node("m.COR_RAIZ_3D") != 0xFFA000
    assert _node("m.CLASSES.find((c) => c.chave === 'raiz').cor") != "#ffa000"


def test_segmentos_do_rizoforo_somam_a_cota_do_chao_e_tem_raio_minimo():
    geom = dict(z=[0.1, 0.3, 0.6], x=[1, 1.1, 1.2], y=[2, 2, 2], r=[0.0, 0.03, 0.05])
    seg = _node(f"m.segmentosRizoforo({json.dumps(geom)}, 10)")
    assert len(seg) == 2
    assert seg[0]["a"] == [1, 2, 10.1] and seg[1]["b"] == [1.2, 2, 10.6]
    assert seg[0]["r"] == 0.015 and seg[1]["r"] == 0.04
    assert _node(f"m.indiceTopo({json.dumps(geom)})") == 2


def test_fustes_ativos_ignora_removidos():
    assert _node('m.fustesAtivos([{deleted: false}, {deleted: true}, {}])') == 2
    assert _node("m.fustesAtivos(undefined)") == 0
