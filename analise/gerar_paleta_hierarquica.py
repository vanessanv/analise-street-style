"""
Gera o gráfico de "história da cor" em 3 camadas (base / apoio / destaques),
no estilo do formato "colour story" — mas usando as cores REAIS extraídas dos seus
dados (hex vindo direto do que a IA leu, não inventado).

Espera que o arquivo de entrada (gerado por calcular_paleta_cor.py) já tenha a coluna
'camada' preenchida com 'base', 'secundaria' ou 'destaque' em cada linha — 'base' já
vem automática, mas 'secundaria'/'destaque' são curadoria manual seguindo o passo
anterior.

USO:
    python gerar_paleta_hierarquica.py --paleta ./paleta_cor.xlsx --titulo "CPHFW — a paleta da semana" --saida ./output/cphfw_paleta_hierarquica.png
"""

import argparse

import matplotlib.pyplot as plt
import pandas as pd

CREME = "#F3EDE1"
MARROM_CAFE = "#3C2A1E"
AZUL_JEANS = "#3D5A73"

ORDEM_CAMADAS = [
    ("destaque", "os destaques"),
    ("secundaria", "as de apoio"),
    ("base", "a base"),
]


def _luminancia_baixa(hex_cor):
    hex_cor = str(hex_cor).lstrip("#")
    if len(hex_cor) != 6:
        return False
    r, g, b = (int(hex_cor[i:i + 2], 16) for i in (0, 2, 4))
    return (0.299 * r + 0.587 * g + 0.114 * b) < 128


def gerar_grafico(paleta_path, titulo, saida):
    df = pd.read_excel(paleta_path, sheet_name="paleta_cor")
    df["camada"] = df["camada"].fillna("").astype(str).str.strip().str.lower()

    faltando = df[(df["cor"] != "outros") & (~df["camada"].isin([c for c, _ in ORDEM_CAMADAS]))]
    if not faltando.empty:
        print(f"[aviso] {len(faltando)} cor(es) sem camada definida (vão ficar de fora do gráfico): "
              f"{', '.join(faltando['cor'].tolist())}")
        print("        Edite a coluna 'camada' no arquivo de entrada com 'secundaria' ou 'destaque'.")

    fig, ax = plt.subplots(figsize=(10.8, 10.8), dpi=100)
    fig.patch.set_facecolor(CREME)
    ax.set_facecolor(CREME)
    ax.axis("off")
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)

    ax.text(0.3, 9.5, titulo, fontsize=24, color=MARROM_CAFE, fontweight="bold", ha="left", va="top")

    y_atual = 8.5
    tamanho_quadrado = 1.15
    espaco_entre = 0.35

    for chave_camada, rotulo in ORDEM_CAMADAS:
        subset = df[df["camada"] == chave_camada].sort_values("percentual", ascending=False)
        if subset.empty:
            continue

        ax.text(0.3, y_atual, rotulo, fontsize=17, color=MARROM_CAFE, fontweight="bold", ha="left", va="top")
        y_atual -= 0.55

        x_atual = 0.3
        for _, row in subset.iterrows():
            hex_cor = row["hex_representativo"]
            ax.add_patch(plt.Rectangle((x_atual, y_atual - tamanho_quadrado), tamanho_quadrado,
                                         tamanho_quadrado, facecolor=hex_cor, edgecolor=CREME, linewidth=1))
            ax.text(x_atual + tamanho_quadrado / 2, y_atual - tamanho_quadrado - 0.18,
                    f"{row['cor']}", fontsize=10, color=MARROM_CAFE, ha="center", va="top", fontweight="bold")
            ax.text(x_atual + tamanho_quadrado / 2, y_atual - tamanho_quadrado - 0.40,
                    f"{row['percentual']:.0f}%", fontsize=9, color=MARROM_CAFE, ha="center", va="top")
            ax.text(x_atual + tamanho_quadrado / 2, y_atual - tamanho_quadrado - 0.58,
                    f"{hex_cor}", fontsize=8, color=MARROM_CAFE, ha="center", va="top", alpha=0.7)

            x_atual += tamanho_quadrado + espaco_entre
            if x_atual > 9.3:  # quebra linha se passar da largura
                x_atual = 0.3
                y_atual -= (tamanho_quadrado + 0.85)

        y_atual -= (tamanho_quadrado + 1.1)

    fig.text(0.02, 0.02, "café, roupa e dados", fontsize=13, color=AZUL_JEANS, style="italic")
    fig.text(0.98, 0.02, "% é a participação de cada cor no total de peças", fontsize=10,
              color=MARROM_CAFE, ha="right", alpha=0.7)

    plt.savefig(saida, facecolor=CREME, bbox_inches="tight")
    plt.close()
    print(f"[ok] gráfico salvo em: {saida}")


def main():
    parser = argparse.ArgumentParser(description="Gera o gráfico de paleta de cor em 3 camadas.")
    parser.add_argument("--paleta", required=True, help="arquivo .xlsx gerado por calcular_paleta_cor.py, com a coluna 'camada' preenchida")
    parser.add_argument("--titulo", default="a paleta da semana")
    parser.add_argument("--saida", default="./output/paleta_hierarquica.png")
    args = parser.parse_args()

    gerar_grafico(args.paleta, args.titulo, args.saida)


if __name__ == "__main__":
    main()