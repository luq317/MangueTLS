# Validação do pacote 2 com dados reais

Números agregados por parcela (sem coordenadas nem listas de árvores), gerados por `scripts/validar_pacotes.py`
(5 parcelas, `params_v3.json`, semente 0, avaliador da Etapa 2, pareamento por fuste a 0,4 m).
"Antes" = `main` (97297b1). "Depois" = ramo `pacotes2e3` com sobrescritas `root_margin`, `max_lean_deg`, `tilt_min_deg`.
Portão do plano: recall total >= antes - 0,01 (0,8161) e RMSE total do DAP <= antes + 0,2 cm (4,201 cm).

Colunas: recall das vivas, precisão (pareados/fustes), FP, RMSE e viés do DAP (cm), TILT = fustes com `TILT_CORRECTED`,
multi = árvores com mais de um fuste.

## Totais

| Cenário | Recall | Precisão | FP | RMSE DAP | Viés DAP | TILT | multi | Portão |
|---|---|---|---|---|---|---|---|---|
| antes (main) | 0,8261 | 0,637 | 94 | 4,001 | +1,143 | 0 | 0 | -- |
| depois, root_margin 0,30, lean 40, tilt 10 | 0,8315 | 0,629 | 98 | 4,036 | +0,889 | 80 | 34 | passa |
| depois, root_margin 0,30, lean 50, tilt 10 | 0,8207 | 0,611 | 104 | 4,041 | +0,865 | 84 | 34 | passa |
| depois, root_margin 0,30, lean 60, tilt 10 (novo padrão) | 0,8207 | 0,588 | 114 | 6,876 | +1,564 | 96 | 38 | falha (RMSE) |
| root_margin 0,20, lean 60, tilt 10 | 0,8207 | 0,588 | 114 | 6,850 | +1,655 | 96 | 38 | falha |
| root_margin 0,30, lean 60, tilt 15 | 0,8207 | 0,588 | 114 | 6,898 | +1,615 | 64 | 38 | falha |
| root_margin 0,20, lean 60, tilt 15 | 0,8207 | 0,588 | 114 | 6,873 | +1,710 | 64 | 38 | falha |

A falha vem do `max_lean_deg = 60`: só a I2 muda (RMSE do DAP 4,9 -> 17,2 cm, 11 FP contra 6), por uma cadeia inclinada
espúria. `root_margin` e `tilt_min_deg` não resolvem. Com `max_lean_deg = 40` o pacote passa o portão.

## Por parcela

Antes (main):

| Parcela | Vivas | Pareadas | Recall | Fustes | FP | Precisão | n DAP | RMSE | Viés |
|---|---|---|---|---|---|---|---|---|---|
| H2 | 26 | 20 | 0,7692 | 28 | 5 | 0,821 | 18 | 1,833 | +0,823 |
| I2 | 25 | 16 | 0,6400 | 26 | 6 | 0,769 | 15 | 5,145 | +2,368 |
| F3 | 46 | 43 | 0,9348 | 78 | 31 | 0,603 | 43 | 3,974 | +0,489 |
| F2_2023 | 37 | 35 | 0,9459 | 85 | 48 | 0,435 | 26 | 4,904 | +2,626 |
| F2_2024 | 50 | 38 | 0,7600 | 42 | 4 | 0,905 | 21 | 3,137 | +0,044 |

Depois, root_margin 0,30, max_lean_deg 40, tilt_min_deg 10:

| Parcela | Vivas | Pareadas | Recall | Fustes | FP | Precisão | n DAP | RMSE | Viés | TILT | multi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 26 | 20 | 0,7692 | 28 | 5 | 0,821 | 18 | 1,537 | +0,400 | 11 | 3 |
| I2 | 25 | 17 | 0,6800 | 27 | 6 | 0,778 | 16 | 4,864 | +2,096 | 13 | 3 |
| F3 | 46 | 43 | 0,9348 | 80 | 33 | 0,588 | 43 | 4,112 | +0,424 | 17 | 21 |
| F2_2023 | 37 | 35 | 0,9459 | 87 | 50 | 0,425 | 26 | 5,017 | +2,113 | 34 | 5 |
| F2_2024 | 50 | 38 | 0,7600 | 42 | 4 | 0,905 | 21 | 3,220 | -0,176 | 5 | 2 |

Depois, root_margin 0,30, max_lean_deg 60, tilt_min_deg 10 (novo padrão):

| Parcela | Vivas | Pareadas | Recall | Fustes | FP | Precisão | n DAP | RMSE | Viés | TILT | multi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 26 | 20 | 0,7692 | 30 | 7 | 0,767 | 18 | 1,537 | +0,400 | 13 | 3 |
| I2 | 25 | 15 | 0,6000 | 29 | 11 | 0,621 | 14 | 17,166 | +8,153 | 18 | 4 |
| F3 | 46 | 43 | 0,9348 | 81 | 34 | 0,580 | 43 | 4,112 | +0,424 | 18 | 21 |
| F2_2023 | 37 | 35 | 0,9459 | 95 | 58 | 0,390 | 26 | 5,017 | +2,113 | 42 | 8 |
| F2_2024 | 50 | 38 | 0,7600 | 42 | 4 | 0,905 | 21 | 3,220 | -0,176 | 5 | 2 |

## Desacoplando o elo da segunda passada (`tilt_link_max_deg`)

Novo campo `tilt_link_max_deg = 40`: a segunda passada de cadeias inclinadas usa `min(max_lean_deg, tilt_link_max_deg)` no
comprimento do elo; `max_lean_deg` continua sendo o filtro de aceitação.

| Cenário | Recall | Precisão | FP | RMSE DAP | Viés DAP | TILT | multi | Portão |
|---|---|---|---|---|---|---|---|---|
| root_margin 0,30, lean 60, link 40, tilt 10 | 0,8315 | 0,615 | 104 | 4,054 | +0,916 | 87 | 35 | recall e RMSE passam; precisão 0,014 abaixo do lean 40 (limite de 0,01) |

Por parcela (lean 60, link 40): H2 20/26, FP 5, RMSE 1,537; I2 17/25, FP 8, RMSE 4,973; F3 43/46, FP 33, RMSE 4,112;
F2_2023 35/37, FP 54, RMSE 5,017; F2_2024 38/50, FP 4, RMSE 3,220.

Decisão: a precisão cai mais de 0,01 em relação ao lean 40 (I2 ganha 2 FP e F2_2023 mais 4). O padrão fica em
`max_lean_deg = 40`; 60° ainda não é suportado pelos dados. `tilt_link_max_deg` fica no motor para novos testes.
Os testes de regressão aplicam `root_margin = 0,30`, `max_lean_deg = 40`, `tilt_min_deg = 10` sobre o `params_v3.json`
(padrões atuais) e os números esperados foram recongelados com o cenário "lean 40" acima.
