"""params_exemplo.json tem de refletir os padroes atuais de Params (nao pode ficar para tras)."""
import json
from dataclasses import asdict
from pathlib import Path

from tls_mangue.config import Params

ARQ = Path(__file__).resolve().parent.parent / "params_exemplo.json"


def test_params_exemplo_igual_aos_padroes():
    ex = json.loads(ARQ.read_text(encoding="utf-8"))
    pad = asdict(Params())
    faltam = set(pad) - set(ex)
    assert not faltam, f"faltam no params_exemplo.json: {sorted(faltam)}"
    dif = {k: (ex[k], pad[k]) for k in ex if ex[k] != pad[k]}
    assert not dif, f"diferem do padrao: {dif}"
    assert ex["max_lean_deg"] == 40.0 and ex["tilt_link_max_deg"] == 40.0
