"""Parametros criticos do pipeline. Todos precisam ser calibrados com dados de manguezal."""
from dataclasses import dataclass, asdict, fields
import json


@dataclass
class Params:
    # ---- 1. Pre-processamento ----
    voxel_size: float = 0.01        # m. Subamostragem por voxel (1 a 2 cm para parcelas de 200 a 300 m2).
    sor_k: int = 8                  # vizinhos do SOR
    sor_std: float = 2.0            # desvios-padrao do SOR (menor remove mais)
    ror_radius: float = 0.10        # m. Raio do ROR
    ror_min_neighbors: int = 3      # vizinhos minimos dentro do raio do ROR

    # ---- 2. Solo e normalizacao de altura ----
    ground_cell: float = 0.5        # m. Celula da grade do solo
    ground_percentile: float = 5.0  # percentil baixo de z por celula (evita pneumatoforos e raizes)
    ground_min_points: int = 5      # pontos minimos por celula para a celula contar
    ground_spike_tol: float = 0.25  # m. Celulas que desviam da mediana local alem disso viram lacuna
    ground_regional_tol: float = 0.6  # m. Filtro regional do solo (0 = desligado)
    ground_regional_cells: int = 9    # janela (celulas) da mediana regional
    ground_base_radius: float = 0.5  # m. Raio em torno da base da arvore onde precisa haver solo medido (senao GROUND_UNMEASURED)
    ground_smooth_cells: int = 3    # suavizacao (em celulas) aplicada so as celulas preenchidas
    below_ground_cut: float = -0.30 # m. Pontos abaixo disso (reflexo na agua) sao descartados

    # ---- 3. Deteccao de fustes em varias fatias ----
    slice_min: float = 0.5          # m. Primeira fatia (altura acima do solo)
    slice_max: float = 4.0          # m. Ultima fatia
    slice_step: float = 0.25        # m. Passo entre fatias
    slice_thickness: float = 0.12   # m. Espessura de cada fatia
    cluster_eps: float = 0.05       # m. DBSCAN dentro da fatia
    cluster_min_samples: int = 8
    max_circles_per_cluster: int = 3
    r_min: float = 0.015            # m. Raio minimo do fuste (DAP minimo = 2 * r_min)
    r_max: float = 0.40             # m. Raio maximo
    ransac_iterations: int = 200
    ransac_tolerance: float = 0.010 # m. Distancia maxima ao circulo para ser inlier
    min_inliers: int = 12
    min_arc_deg: float = 120.0      # arco minimo visto do circulo (bins de 10 graus)
    max_circle_rmse: float = 0.015  # m
    max_inner_fraction: float = 0.25  # fracao maxima de pontos dentro de 0,6 r (rejeita blocos densos)
    edge_buffer: float = 2.0        # m. Faixa alem do recorte em que se detecta (so conta a arvore com centro dentro)
    sparse_min_points: int = 40     # aglomerados com menos pontos que isso na fatia sao "esparsos"
    min_arc_sparse_deg: float = 60.0  # arco minimo para circulos de aglomerados esparsos

    # ---- 4. Ligacao entre fatias e raizes-escora ----
    link_dist: float = 0.15         # m. Deslocamento horizontal maximo entre fatias
    max_gap_slices: int = 2         # fatias consecutivas sem circulo toleradas
    min_chain_slices: int = 6       # fatias minimas por fuste
    min_chain_slices_sparse: int = 4  # fatias minimas quando a maioria dos circulos da cadeia e esparsa (LOW_DENSITY)
    max_lean_deg: float = 40.0      # inclinacao maxima do eixo (60 ainda nao e suportado pelos dados: ver docs/VALIDACAO_PACOTES.md)
    tilt_link_max_deg: float = 40.0  # graus. Limite do elo da 2a passada de cadeias inclinadas: usa min(max_lean_deg, este); max_lean_deg segue como filtro de aceitacao
    tilt_min_deg: float = 10.0      # graus. A partir daqui o DAP e medido perpendicular ao eixo (abaixo: horizontal, como antes)
    root_attach_margin: float = 0.12  # m. Margem para considerar que uma cadeia encosta no tronco
    root_radius_ratio: float = 1.5  # o tronco precisa ter raio >= esta razao x o da cadeia candidata a raiz
    root_extrapolate: float = 1.5   # m. Quanto o eixo da cadeia candidata a raiz e prolongado para cima
    root_assign_dist: float = 1.0   # m. Rizoforo mais longe que isso de qualquer fuste nao e atribuido
    root_suggest_min: int = 3       # rizoforos por arvore a partir dos quais se sugere Rhizophora (Rh?)
    class_ground_tol: float = 0.10  # m. Pontos ate esta altura sao solo
    class_radius_factor: float = 1.15  # raio do cilindro de tronco = fator x raio do fuste
    class_margin: float = 0.03      # m. Folga somada ao raio do cilindro de tronco
    root_search_radius: float = 2.5  # m. Detector de rizoforos: distancia horizontal maxima ao eixo do fuste
    root_zmax: float = 3.0          # m. Detector de rizoforos: altura maxima das fatias
    root_r_max: float = 0.10        # m. Raio maximo do circulo de rizoforo
    root_link_dist: float = 0.35    # m. Deslocamento horizontal maximo entre fatias consecutivas de um rizoforo
    root_link_gate: float = 0.20    # m. Desvio maximo da posicao prevista (extrapolacao do ultimo deslocamento)
    rizo_min_slices: int = 3        # fatias minimas de um rizoforo (root_min_slices e outro parametro, do DAP)
    rizo_min_converge: float = 0.04  # m. O topo do rizoforo precisa estar tanto mais perto do eixo que a base
    rizo_zmin_max: float = 1.3      # m. A base do rizoforo precisa chegar ate esta altura
    rizo_arc_deg: float = 60.0      # graus. Arco minimo dos circulos de rizoforo
    rizo_slice_min: float = 0.3     # m. Primeira fatia do detector de rizoforos (a raiz em arco e fina e chega ao chao)
    rizo_slice_thickness: float = 0.06  # m. Espessura das fatias (fina: raiz inclinada vira elipse numa fatia grossa)
    rizo_r_min: float = 0.008       # m. Raio minimo do circulo de rizoforo
    rizo_min_inliers: int = 6       # pontos minimos do circulo (raiz fina tem poucos pontos por fatia)
    rizo_cluster_eps: float = 0.04  # m. DBSCAN da fatia
    rizo_cluster_min: int = 5       # pontos minimos do aglomerado
    multi_stem_dist: float = 0.5    # m. Fustes com bases mais proximas que isso formam uma arvore
    merge_radius: float = 0.12      # m. Cadeias mais proximas que isso sao duplicatas
    twin_radius: float = 0.30       # m. Gemeos paralelos (eixos a <= isso, DAP parecido, mesma direcao): fica o menos inclinado. 0 desliga

    # ---- 5. DAP (altura de medicao adaptativa) ----
    dbh_height: float = 1.3         # m. Altura padrao de medicao
    adaptive_dbh: bool = True       # True: mede acima da raiz mais alta quando ela passa de dbh_height
    stable_window: int = 4          # fatias do topo usadas como referencia de raio estavel
    root_ratio: float = 1.25        # raio > root_ratio x raio de referencia indica zona de raiz
    root_margin: float = 0.30       # m. Folga acima da zona de raiz
    root_min_slices: int = 2        # fatias consecutivas, a partir da base, com raio alargado para valer como raiz
    root_flag_tol: float = 0.05     # m. So marca ROOT_ADJUSTED se a medicao subiu mais que isso acima de dbh_height
    max_dbh_height: float = 2.5     # m. Acima disso a medicao e marcada HIGH_DBH_HEIGHT
    dbh_halfwindow: float = 0.20    # m. Janela em torno de dbh_height quando nao ha raiz (cilindro de varias fatias)
    min_arc_dbh: float = 120.0      # graus. Arco minimo das fatias usadas no DAP (deteccao aceita min_arc_deg, medida exige mais)
    dbh_outlier_frac: float = 0.25  # fatias com raio fora desta fracao da mediana sao descartadas do DAP
    max_dbh_offset: float = 0.40    # m. Distancia maxima da fatia mais proxima quando nao ha fatia na janela
    dbh_window: float = 0.50        # m. Janela acima da altura de medicao para a mediana do raio
    stable_cv: float = 0.15         # coeficiente de variacao maximo do raio na janela (qualidade)

    # ---- 6. Altura total ----
    height_radius: float = 0.60     # m. Raio horizontal em torno do eixo para procurar o topo
    height_bin: float = 0.10        # m
    height_gap: float = 0.6         # m. Lacuna vertical maxima tolerada ao subir pelo fuste
    height_from_base: bool = True   # altura medida do solo sob a base do eixo (False: z normalizado ponto a ponto)
    height_crown_max: float = 0.0   # m. Opcional, desligado (0): maximo acima do ultimo degrau rastreado onde a copa estima a altura (HEIGHT_ESTIMATED)
    height_min_points: int = 3      # pontos minimos por bin (altura antiga, por ocupacao)
    track_step: float = 0.25        # m. Degrau do rastreamento do fuste para cima
    track_radius: float = 0.30      # m. Raio em torno do eixo previsto para aceitar pontos do degrau
    track_min_points: int = 6       # pontos minimos por degrau
    track_box: float = 3.0          # m. Caixa horizontal em torno da base para buscar pontos
    height_pct: float = 99.0        # percentil de z dos pontos do ultimo degrau ocupado

    # ---- 7. Qualidade e parcela ----
    min_quality: float = 0.50       # abaixo disso o fuste vai para a lista de revisao
    min_dbh_cm: float = 0.0         # DAP minimo de inclusao na agregacao
    label_radius_factor: float = 2.5  # raio de rotulagem dos pontos = fator x raio do fuste (minimo 0,15 m)

    def to_json(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2, ensure_ascii=False)

    @classmethod
    def from_json(cls, path):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        valid = {f.name for f in fields(cls)}
        unknown = set(d) - valid
        if unknown:
            raise ValueError(f"Parametros desconhecidos no JSON: {sorted(unknown)}")
        return cls(**d)
