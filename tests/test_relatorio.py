"""Pipeline na nuvem sintetica com relatorio: o PDF e as figuras tem de ser gerados (precisa de reportlab e Pillow)."""
import pytest
pytest.importorskip("reportlab")
pytest.importorskip("PIL")
from tls_mangue.synthetic import make_plot
from tls_mangue.pipeline import run


def test_relatorio_pdf_e_figuras(tmp_path):
    d = tmp_path
    cloud, truth, area = make_plot(seed=1, out_las=d / "s.laz")
    run(d / "s.laz", d / "out", "SINT", plot_area=area, verbose=False, write_cloud=False)
    pdf = d / "out" / "relatorio_SINT.pdf"
    figs = sorted(p.name for p in (d / "out" / "figuras").glob("*.png"))
    assert pdf.exists() and pdf.stat().st_size > 50_000, "PDF nao gerado"
    assert len(figs) >= 12, figs
