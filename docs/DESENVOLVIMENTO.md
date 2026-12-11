# Para desenvolvedores

## Rodar pelo código-fonte

Precisa de Python 3.11 ou 3.12. Funciona em Windows, Mac (Intel ou Apple) e Linux.

```bash
git clone https://github.com/luq317/MangueTLS.git
cd MangueTLS
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt reportlab Pillow openpyxl
python -m mangue_app             # abre o app no navegador
python -m mangue_app parcela.e57 # já abre uma nuvem
```

Quem não usa terminal pode dar duplo clique em `instalar/instalar_e_abrir.bat` (Windows) ou `instalar/instalar_e_abrir.command` (Mac). Esses scripts criam um ambiente Python na pasta do usuário e abrem o app; veja o [LEIA-ME](../LEIA-ME.md). Eles precisam do Python instalado; os instaladores da página Releases, não.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `tls_mangue/` | motor: leitura das nuvens, solo, detecção de fustes, DAP, métricas da parcela, validação e relatório |
| `mangue_app/` | servidor local (FastAPI) e interface web (`web/`, com three.js local, sem internet) |
| `packaging/` | empacotamento: ponto de entrada do executável, instalador do Windows (Inno Setup), lançador do Mac, ícone e teste do executável |
| `tests/` | testes automáticos (pytest) |
| `docs/` | manual, limitações e esta página |

O formato da pasta de projeto está em [`mangue_app/FORMATO.md`](../mangue_app/FORMATO.md).

## Linha de comando (sem interface)

```bash
python -m tls_mangue.pipeline --input parcela.laz --out saidas/P1 --plot-id P1 --plot-area 225
python -m tls_mangue.validation --field campo.csv --tls saidas/P1/plot_summary.csv --names MANGUETLS --out validacao
```

O modelo da planilha de campo está em `examples/campo_modelo.csv`, os parâmetros de exemplo em `params_exemplo.json` e os parâmetros a calibrar em `tls_mangue/config.py`.

## Testes

```bash
pip install pytest httpx anyio
python -m pytest -q
```

Os testes com nuvens reais ficam desligados sem a variável `MANGUE_BANCADA` (as nuvens não estão no repositório).

## Gerar uma versão nova

1. Atualize `version` em `pyproject.toml` e `CITATION.cff` e escreva as novidades em `packaging/NOTAS_VERSAO.md`.
2. Crie e envie uma tag `v*`:

   ```bash
   git tag v0.3.1
   git push origin v0.3.1
   ```

3. O workflow `.github/workflows/release.yml` roda no GitHub Actions, no Windows e no Mac: instala as dependências, roda os testes, empacota com PyInstaller, abre uma nuvem sintética com o executável (`packaging/smoke_test.py`: abrir, solo, detecção e relatório), monta o instalador `.exe` (Inno Setup) e o `.dmg`, e anexa os dois à release.

Para testar o empacotamento sem publicar, rode o workflow pela aba Actions (*Run workflow*): os instaladores ficam como artefatos da execução.

## Dados

Nunca envie nuvens (`.e57`, `.las`, `.laz`), planilhas de campo ou resultados para o repositório. O `.gitignore` já bloqueia os formatos comuns.
