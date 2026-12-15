"""Caixa de numeros do recorte (passo 2): girar o retangulo digitando o angulo nao pode apagar o centro, a largura e a altura que o usuario
acabou de digitar. (A tela e ES modules sem framework de teste: o trecho puro fica num modulo pequeno e roda no node.)"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
MODULO = RAIZ / "mangue_app" / "web" / "passos" / "recorte_numeros.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nao instalado")


def _node(expr):
    script = f'import("{MODULO.as_uri()}").then((m) => console.log(JSON.stringify({expr}))).catch((e) => {{ console.error(e); process.exit(1); }});'
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_angulo_digitado_mantem_os_outros_campos_digitados():
    antigo = dict(cx=71.96, cy=76.11, w=15, h=15)
    campos = dict(cx="72.90", cy="77.70", w="35.00", h="27.00")
    assert _node(f"m.retanguloDosCampos({json.dumps(campos)}, {json.dumps(antigo)}, 20)") == dict(cx=72.9, cy=77.7, w=35, h=27, ang=20)


def test_campo_vazio_ou_invalido_cai_no_recorte_anterior():
    antigo = dict(cx=71.96, cy=76.11, w=15, h=15)
    campos = dict(cx="", cy="abc", w="0", h="-3")
    assert _node(f"m.retanguloDosCampos({json.dumps(campos)}, {json.dumps(antigo)}, 5)") == dict(cx=71.96, cy=76.11, w=15, h=15, ang=5)
