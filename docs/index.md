---
title: MangueTLS
---

<p align="center"><img src="img/icone.png" width="128" alt="Ícone do MangueTLS"></p>

**DAP, altura, densidade e área basal de parcelas de manguezal a partir de nuvens de laser scanner terrestre (TLS).** Abre no navegador, roda só no seu computador e deixa você conferir e corrigir cada árvore.

> **Versão de teste (0.4.0b3).** Toda árvore precisa ser conferida na tela. Leia as [limitações](LIMITACOES.md).

## Baixar

| Sistema | Instalador |
|---|---|
| **Windows 10 ou 11** | [**Baixar MangueTLS-Setup-Windows.exe**](https://github.com/luq317/MangueTLS/releases/latest/download/MangueTLS-Setup-Windows.exe) |
| **Mac com chip Apple (M1 ou mais novo)** | [**Baixar MangueTLS-macOS-AppleSilicon.dmg**](https://github.com/luq317/MangueTLS/releases/latest/download/MangueTLS-macOS-AppleSilicon.dmg) |

Não precisa de Python nem de administrador. Como instalar e o que fazer nos avisos de segurança: [Manual, seção 1](MANUAL.md#1-instalar). Versões anteriores: [Releases](https://github.com/luq317/MangueTLS/releases).

![Árvores detectadas e tabela de revisão](img/manual/08_arvores_detectadas.jpg)

## Como funciona

1. **Abrir** a nuvem (E57, LAS, LAZ, XYZ, PTS ou CSV).
2. **Recortar** a parcela.
3. **Solo:** modelo do terreno e altura acima do chão.
4. **Classes:** em construção.
5. **Árvores:** detectar troncos, medir o DAP e revisar cada árvore.
6. **Relatório:** PDF, tabelas CSV e nuvem LAZ com o número de cada árvore.

## Documentação

- [Manual com imagens](MANUAL.md)
- [Limitações e estado da validação](LIMITACOES.md)
- [Para desenvolvedores](DESENVOLVIMENTO.md)
- [Código no GitHub](https://github.com/luq317/MangueTLS) · [Problemas e sugestões](https://github.com/luq317/MangueTLS/issues)

Desenvolvido no Núcleo de Estudos em Manguezais (NEMA/UERJ). Licença GPL-3.0-or-later. Os dados de campo e as nuvens não são distribuídos.
