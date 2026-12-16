"""Exportacao da parcela (passo 6): relatorio PDF e HTML, CSV por arvore, resumo da parcela, correcoes e LAZ com tree_id e classe por ponto.

Reaproveita o motor: tls_mangue.relatorio (figuras e PDF), tls_mangue.stems.label_points e tls_mangue.io_clouds.write_labeled_las.
A planilha de campo e opcional: com ela o relatorio traz a comparacao parcela a parcela (densidade, area basal, DAP e altura).
Planilha aceita: .xlsx do laboratorio (aba da parcela, ex. "H2-L") ou .csv com colunas dap (cm), e opcionalmente altura (m) e cond (v/m)."""
import html
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .sessao import ErroSessao

PASTA_EXPORTACAO = "exportacao"
MSG_SEM_ARVORES = ("Nao ha arvores para exportar. Rode a deteccao de troncos no passo 5 (Arvores) e confira a revisao "
                   "antes de gerar o relatorio.")


def arvores_ativas(sess):
    return [s for s in sess.stems if not s.get("deleted")]


def nome_seguro(nome):
    """Nome de arquivo sem espaco nem acento (a pasta pode ter, o nome dos arquivos de saida nao precisa)."""
    n = re.sub(r"[^A-Za-z0-9_-]+", "_", str(nome)).strip("_")
    return n or "parcela"


# ---------------------------------------------------------------- planilha de campo

def _col(df, *nomes):
    baixo = {str(c).strip().lower(): c for c in df.columns}
    for n in nomes:
        if n in baixo:
            return baixo[n]
    return None


def ler_campo(planilha, aba=None):
    """Le a planilha de campo. Retorna (DataFrame com dap, altura, cond; area_m2 ou None)."""
    arq = Path(planilha).expanduser()
    if not arq.exists():
        raise ErroSessao(f"Planilha de campo nao encontrada: {arq}", 404)
    ext = arq.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        from tls_mangue.avalia_parcela import ler_planilha
        import openpyxl
        try:
            nomes = [aba] if aba else openpyxl.load_workbook(str(arq), read_only=True).sheetnames
        except Exception:
            raise ErroSessao("Nao foi possivel abrir a planilha de campo (arquivo danificado ou nao e um Excel).", 422)
        for nm in nomes:
            try:
                d, area = ler_planilha(str(arq), nm)
            except Exception:
                continue
            if len(d):
                return pd.DataFrame(dict(dap=d.dap.values, altura=d.altc.values, cond=d.cond.values)), (area if area and math.isfinite(area) and area > 0 else None)
        raise ErroSessao("Nao achei a aba da parcela na planilha de campo (esperado: colunas Individuo, Especie, DAP ... Condicao, como em \"H2-L\"). "
                         "Informe o nome da aba." if not aba else f"A aba \"{aba}\" da planilha de campo nao tem arvores com DAP.", 422)
    if ext in (".csv", ".txt"):
        try:
            d = pd.read_csv(arq, sep=None, engine="python")
        except Exception:
            raise ErroSessao("Nao foi possivel ler a planilha de campo (CSV).", 422)
        c = _col(d, "dap", "dap_cm", "dbh_cm", "dbh")
        if c is None:
            raise ErroSessao("A planilha de campo em CSV precisa de uma coluna com o DAP em cm (dap, dap_cm ou dbh_cm).", 422)
        ca, cc = _col(d, "altura", "alt", "altura_m", "height_m", "altc"), _col(d, "cond", "condicao")
        out = pd.DataFrame(dict(dap=pd.to_numeric(d[c], errors="coerce"),
                                altura=pd.to_numeric(d[ca], errors="coerce") if ca else np.nan,
                                cond=d[cc].astype(str).str.lower().str.strip().str[:1] if cc else "v"))
        out = out[out.dap.notna()].reset_index(drop=True)
        if not len(out):
            raise ErroSessao("A coluna de DAP da planilha de campo nao tem numeros.", 422)
        return out, None
    raise ErroSessao(f"Formato de planilha nao suportado: {ext or '(sem extensao)'}. Use .xlsx ou .csv.", 422)


def _totais(dap, alt, area):
    n = len(dap)
    ab = float(np.sum(0.00007854 * np.asarray(dap, float) ** 2)) if n else 0.0
    return dict(n=n, dens=n * 1e4 / area, ab=ab * 1e4 / area, dap=math.sqrt(ab * 12732.39 / n) if n else float("nan"),
                h=float(np.nanmean(alt)) if n and np.isfinite(np.asarray(alt, float)).any() else float("nan"), area=area)


def comparar_campo(sess, planilha, aba=None):
    """Compara os totais da parcela no app (vivas e nao classificadas, sem as removidas) com a planilha de campo (vivas)."""
    campo, area_campo = ler_campo(planilha, aba)
    vivos = campo[campo.cond == "v"]
    nota = ""
    if not len(vivos):
        vivos, nota = campo, " (a planilha nao marca condicao: todas as arvores)"
    area_app = sess.area()
    A = area_campo or area_app
    c = _totais(vivos.dap.values, vivos.altura.values, A)
    df = sess.tabela()
    df = df[~df.deleted.astype(bool) & (df.cond != "m")]
    a = _totais(df.dbh_cm.values, df.height_m.values, area_app)

    def linha(nome, vc, va, un, fmt):
        ok = math.isfinite(vc) and math.isfinite(va)
        dif = "" if not ok else (f"{100 * (va - vc) / vc:+.0f}%" if vc else f"{va - vc:+{fmt}}")
        f = lambda v: format(v, fmt) if math.isfinite(v) else ""
        return dict(metrica=nome + (f" ({un})" if un else ""), campo=vc, app=va, campo_txt=f(vc), app_txt=f(va), diferenca=dif)

    return [linha("Arvores vivas" + nota, c["n"], a["n"], "", ".0f"),
            linha("Area da parcela", c["area"], a["area"], "m2", ".1f"),
            linha("Densidade", c["dens"], a["dens"], "arv/ha", ".0f"),
            linha("Area basal", c["ab"], a["ab"], "m2/ha", ".1f"),
            linha("DAP quadratico medio", c["dap"], a["dap"], "cm", ".1f"),
            linha("Altura media", c["h"], a["h"], "m", ".1f")]


# ---------------------------------------------------------------- relatorio HTML

CSS = ("body{font-family:Segoe UI,Helvetica,Arial,sans-serif;max-width:980px;margin:24px auto;padding:0 16px;color:#1f2a37}"
       "h1{color:#1F3B57}h2{color:#2A9D8F;margin-top:28px}table{border-collapse:collapse;margin:8px 0}"
       "td,th{border:1px solid #cfd6dd;padding:4px 9px;font-size:13px}th{background:#1F3B57;color:#fff}"
       ".aviso{background:#FFF4E0;border:1px solid #E08E0B;padding:8px 12px;border-radius:4px}img{max-width:100%;margin:8px 0}")


def _tabela_html(cab, linhas):
    e = html.escape
    t = "<table><tr>" + "".join(f"<th>{e(str(c))}</th>" for c in cab) + "</tr>"
    for r in linhas:
        t += "<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>"
    return t + "</table>"


def _fmt(v, f=".2f"):
    return "" if v is None or (isinstance(v, float) and not math.isfinite(v)) else (format(v, f) if isinstance(v, (int, float, np.floating)) else str(v))


def relatorio_html(destino, nome, df, resumo, area, comparacao, figuras, versao):
    cols = ["stem_id", "sp", "cond", "dbh_cm", "height_m", "basal_area_m2", "quality", "flags"]
    corpo = [f"<h1>Parcela {html.escape(nome)}: relatório</h1>",
             "<p class='aviso'><b>Leia antes de usar os números.</b> Densidade e área basal incluem todas as árvores não removidas na revisão; "
             "as classes de espécie e condição (viva/morta) valem só para o que foi marcado no passo 5.</p>",
             "<h2>Resumo da parcela</h2>", f"<p>Área do recorte: {area:.1f} m². Árvores exportadas: {len(df)}.</p>",
             _tabela_html(["Conjunto", "Árvores", "Densidade (arv/ha)", "Área basal (m²/ha)", "DAP (cm)", "Altura (m)"],
                          [[k, v["n"], _fmt(v["dens_ha"], ".0f"), _fmt(v["ab_m2ha"], ".1f"), _fmt(v["dap_cm"], ".1f"), _fmt(v["h_m"], ".1f")] for k, v in resumo.items()])]
    if comparacao:
        corpo += ["<h2>Comparação com a planilha de campo</h2>",
                  _tabela_html(["Métrica", "Campo", "App", "Diferença"], [[r["metrica"], r["campo_txt"], r["app_txt"], r["diferenca"]] for r in comparacao])]
    corpo += ["<h2>Árvores</h2>", _tabela_html(cols, [[_fmt(r[c]) if c != "flags" else (r[c] or "") for c in cols] for _, r in df[cols].iterrows()])]
    if figuras:
        corpo += ["<h2>Figuras</h2>"] + [f"<img src='figuras/{html.escape(f)}' alt='{html.escape(f)}'>" for f in figuras]
    corpo += [f"<p><small>tls_mangue {html.escape(versao)}</small></p>"]
    Path(destino).write_text(f"<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'><title>Relatório {html.escape(nome)}</title>"
                             f"<style>{CSS}</style></head><body>{''.join(corpo)}</body></html>", encoding="utf-8")


# ---------------------------------------------------------------- exportacao

def exportar(sess, pasta, nome, planilha=None, aba=None, progresso=None, classe=None):
    """Gera os arquivos na pasta. classe: vetor de classes por ponto (1 outro, 2 solo, 3 tronco, 4 raiz); None = usa sess.classe
    ou classifica na hora.
    Retorna dict(pasta, arquivos, n_arvores, area_m2, comparacao, avisos)."""
    progresso = progresso or (lambda f, msg="": None)
    from tls_mangue import relatorio as rel, __version__
    from tls_mangue.io_clouds import write_labeled_las
    from tls_mangue.stems import label_points

    ativas = arvores_ativas(sess)
    if not ativas:
        raise ErroSessao(MSG_SEM_ARVORES, 409)
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    nome = nome_seguro(nome)
    avisos = []

    comparacao = None
    if planilha:  # le antes do trabalho pesado: planilha errada falha logo, com mensagem clara
        progresso(0.02, "Lendo a planilha de campo")
        comparacao = comparar_campo(sess, planilha, aba)

    progresso(0.05, "Preparando o solo e a altura")
    sess.garantir_solo()

    progresso(0.10, "Gravando tabelas (CSV)")
    sess.exportar(pasta)  # correcoes.json e resumo_parcela.csv; o CSV de arvores e regravado abaixo sem as removidas
    tab = sess.tabela()
    tab = tab[~tab.deleted.astype(bool)].reset_index(drop=True)
    tab.to_csv(pasta / "arvores_corrigidas.csv", index=False, float_format="%.4f")
    sess.tabela_arvores().to_csv(pasta / "arvores_por_arvore.csv", index=False, float_format="%.4f")  # uma linha por arvore (varios fustes)
    if comparacao:
        pd.DataFrame(comparacao)[["metrica", "campo", "app", "diferenca"]].to_csv(pasta / "comparacao_campo.csv", index=False, float_format="%.4f")

    sess.tabela_raizes().to_csv(pasta / "raizes.csv", index=False, float_format="%.4f")  # exploratorio (coluna exploratorio = sim)

    progresso(0.15, "Classificando os pontos (solo, tronco, raiz)")
    if classe is None:
        classe = sess.garantir_classe()
    progresso(0.20, "Gravando a nuvem rotulada (LAZ)")
    zn = sess.xyz_n[:, 2]
    lab = label_points(sess.xyz_n, ativas, sess.p)
    laz = pasta / "nuvem_rotulada.laz"
    write_labeled_las(laz, sess.xyz_ground + sess.origin, lab, zn)
    cls = np.asarray(classe, np.uint8)
    import laspy
    las = laspy.read(str(laz))
    las.classification = cls
    las.write(str(laz))
    n_rot = int((lab > 0).sum())
    if n_rot == 0:
        avisos.append("Nenhum ponto da nuvem ficou ligado a uma arvore no LAZ (as arvores sao so as adicionadas na mao, sem eixo medido na nuvem).")

    progresso(0.35, "Montando as figuras do relatorio (pode levar alguns minutos)")
    df = pd.DataFrame([{k: v for k, v in s.items() if not str(k).startswith("_")} for s in ativas])
    df["plot"] = nome
    df["x_utm"] = df["x"] + sess.origin[0]
    df["y_utm"] = df["y"] + sess.origin[1]
    df["flags"] = df["flags"].fillna("").astype(str)
    poly = sess.corners() + sess.origin[:2]
    area = float(sess.area())
    rel.salvar_dados(pasta, sess.xyz_ground, zn, sess.origin)
    resumo = sess.resumo()
    rows = [[r["metrica"], r["campo_txt"], r["app_txt"], r["diferenca"]] for r in comparacao] if comparacao else None
    progresso(0.55, "Gerando o PDF")
    pdf = rel.gerar(pasta, nome, df, poly=poly, params=sess.p.__dict__, area=area, area_origem="recorte do app", versao=__version__,
                    comando="MangueTLS (app)", comparacao=rows)
    # o PDF fica com nome simples; os arquivos de trabalho do relatorio (npz) ficam na pasta de exportacao
    progresso(0.90, "Gerando o relatorio em HTML")
    figs = sorted(p.name for p in (pasta / "figuras").glob("*.png"))
    html_p = pasta / f"relatorio_{nome}.html"
    relatorio_html(html_p, nome, tab, resumo, area, comparacao, figs, __version__)
    progresso(1.0, "Pronto")
    return dict(pasta=str(pasta), n_arvores=len(ativas), area_m2=area, n_pontos_rotulados=n_rot, avisos=avisos,
                comparacao=[dict(metrica=r["metrica"], campo=r["campo_txt"], app=r["app_txt"], diferenca=r["diferenca"]) for r in comparacao] if comparacao else None,
                arquivos=dict(relatorio_pdf=str(pdf), relatorio_html=str(html_p), arvores_csv=str(pasta / "arvores_corrigidas.csv"), arvores_por_arvore_csv=str(pasta / "arvores_por_arvore.csv"), raizes_csv=str(pasta / "raizes.csv"),
                              resumo_csv=str(pasta / "resumo_parcela.csv"), laz=str(laz), correcoes_json=str(pasta / "correcoes.json"),
                              **({"comparacao_csv": str(pasta / "comparacao_campo.csv")} if comparacao else {})))
