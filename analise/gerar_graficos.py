"""
Gera os dois gráficos no padrão visual do @caferoupaedados:
1. bar chart horizontal — "trend_score" (share of collection, estilo DFB)
2. donut chart — paleta de cor (mutuamente exclusiva, soma 100%)

USO:
    python gerar_graficos.py --trend-score ./output/resultado_final.xlsx --paleta ./output/paleta_cor.xlsx --titulo "CPHFW Day 1 — street style" --saida-prefixo ./output/cphfw_dia1
"""

import argparse

import math

import matplotlib.pyplot as plt
import pandas as pd

# paleta de marca @caferoupaedados
CREME = "#F3EDE1"
MARROM_CAFE = "#3C2A1E"
AZUL_JEANS = "#3D5A73"
VERDE_MUSGO = "#5C6B4F"


plt.rcParams["font.family"] = "DejaVu Sans"


def gerar_bar_chart(trend_score_path, titulo, saida, tipo, top_n=6):
    """tipo: 'peca', 'cor', 'textura' ou 'silhueta' — gera o ranking só daquele tipo de
    atributo. Misturar tipos diferentes no mesmo gráfico (peça + cor + silhueta juntos)
    confunde a leitura, então essa separação é obrigatória, não opcional."""
    df = pd.read_excel(trend_score_path, sheet_name="trend_score")
    df = df[df["tipo"] == tipo]
    if df.empty:
        raise ValueError(f"Nenhuma linha do tipo '{tipo}' encontrada na aba trend_score.")
    df = df.sort_values("trend_score", ascending=False).head(top_n)
    df = df.sort_values("trend_score", ascending=True)  # inverte pra barra maior ficar no topo

    fig, ax = plt.subplots(figsize=(10.8, 10.8), dpi=100)
    fig.patch.set_facecolor(CREME)
    ax.set_facecolor(CREME)

    barras = ax.barh(df["atributo"], df["trend_score"] * 100, color=MARROM_CAFE, height=0.55)

    for barra, valor in zip(barras, df["trend_score"] * 100):
        ax.text(valor + 1.5, barra.get_y() + barra.get_height() / 2, f"{valor:.0f}%",
                va="center", ha="left", fontsize=22, color=MARROM_CAFE, fontweight="bold")

    ax.set_xlim(0, max(df["trend_score"] * 100) * 1.25)
    ax.set_xticks([])
    ax.tick_params(axis="y", labelsize=20, colors=MARROM_CAFE, length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)

    ax.set_title(titulo, fontsize=26, color=MARROM_CAFE, loc="left", pad=30, fontweight="bold")
    fig.text(0.02, 0.02, "café, roupa e dados", fontsize=14, color=AZUL_JEANS, style="italic")
    fig.text(0.98, 0.02, "% de looks documentados com o atributo", fontsize=12, color=MARROM_CAFE,
              ha="right", alpha=0.7)

    plt.tight_layout(rect=[0, 0.04, 1, 1])
    plt.savefig(f"{saida}_trends_{tipo}.png", facecolor=CREME, bbox_inches="tight")
    plt.close()
    print(f"[ok] gráfico de trends ({tipo}) salvo em: {saida}_trends_{tipo}.png")


def gerar_donut_paleta(paleta_path, titulo, saida):
    df = pd.read_excel(paleta_path, sheet_name="paleta_cor")

    fig, ax = plt.subplots(figsize=(10.8, 10.8), dpi=100)
    fig.patch.set_facecolor(CREME)

    cores = df["hex_representativo"].tolist()
    wedges, _ = ax.pie(
        df["percentual"], colors=cores, startangle=90, counterclock=False,
        wedgeprops=dict(width=0.42, edgecolor=CREME, linewidth=3),
    )

    for wedge, (_, row) in zip(wedges, df.iterrows()):
        ang = math.radians((wedge.theta2 + wedge.theta1) / 2)
        x = 0.79 * math.cos(ang)
        y = 0.79 * math.sin(ang)
        cor_texto = CREME if _luminancia_baixa(row["hex_representativo"]) else MARROM_CAFE
        ax.text(x, y, f"{row['percentual']:.0f}%", ha="center", va="center",
                fontsize=20, color=cor_texto, fontweight="bold")

    ax.set_title(titulo, fontsize=26, color=MARROM_CAFE, loc="left", pad=30, fontweight="bold")
    fig.text(0.5, 0.5, "paleta\nde cor", ha="center", va="center", fontsize=18,
              color=MARROM_CAFE, fontweight="bold", transform=ax.transAxes)
    fig.text(0.02, 0.02, "café, roupa e dados", fontsize=14, color=AZUL_JEANS, style="italic")

    # legenda simples embaixo
    legenda = "   ".join(f"{row['cor']}" for _, row in df.iterrows())
    fig.text(0.5, 0.06, legenda, ha="center", fontsize=12, color=MARROM_CAFE, wrap=True)

    plt.tight_layout(rect=[0, 0.08, 1, 1])
    plt.savefig(f"{saida}_paleta.png", facecolor=CREME, bbox_inches="tight")
    plt.close()
    print(f"[ok] gráfico de paleta salvo em: {saida}_paleta.png")


def _luminancia_baixa(hex_cor):
    """Decide se o texto em cima da fatia deve ser claro ou escuro, baseado na luminância da cor."""
    hex_cor = hex_cor.lstrip("#")
    if len(hex_cor) != 6:
        return False
    r, g, b = (int(hex_cor[i:i + 2], 16) for i in (0, 2, 4))
    luminancia = 0.299 * r + 0.587 * g + 0.114 * b
    return luminancia < 128


def main():
    parser = argparse.ArgumentParser(description="Gera os gráficos de trend e paleta de cor.")
    parser.add_argument("--trend-score", required=True, help="arquivo .xlsx com a aba trend_score")
    parser.add_argument("--paleta", required=True, help="arquivo .xlsx com a aba paleta_cor")
    parser.add_argument("--titulo", default="street style — trend analysis")
    parser.add_argument("--saida-prefixo", default="./output/streetstyle")
    parser.add_argument("--tipo", default="silhueta", choices=["peca", "cor", "textura", "silhueta"],
                          help="qual tipo de atributo mostrar no bar chart (um por vez)")
    args = parser.parse_args()

    gerar_bar_chart(args.trend_score, args.titulo, args.saida_prefixo, args.tipo)
    gerar_donut_paleta(args.paleta, args.titulo, args.saida_prefixo)


if __name__ == "__main__":
    main()