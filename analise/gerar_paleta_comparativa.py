"""
Gera N donuts de paleta de cor lado a lado, numa imagem só — pra comparar dias entre si,
ou (mais pra frente) temporadas entre si. Quantidade flexível, não fixa em 4.

Cada entrada é um arquivo gerado por calcular_paleta_cor.py (com --dia, se for por dia),
mais um rótulo pra aparecer acima do donut correspondente.

USO:
    python gerar_paleta_comparativa.py \
        --entrada "Dia 1:paleta_dia1.xlsx" \
        --entrada "Dia 2:paleta_dia2.xlsx" \
        --entrada "Dia 3:paleta_dia3.xlsx" \
        --entrada "Dia 4:paleta_dia4.xlsx" \
        --titulo "CPHFW — paleta por dia" \
        --saida ./output/paleta_comparativa.png

Aceita qualquer quantidade de --entrada (1, 2, 3, 4, 5...), não só 4.
"""

import argparse
import math

import matplotlib.pyplot as plt
import pandas as pd

CREME = "#F3EDE1"
MARROM_CAFE = "#3C2A1E"
AZUL_JEANS = "#3D5A73"

# cor-padrão usada pra representar a fatia "outros" nas planilhas de paleta
HEX_OUTROS = "#CCCCCC"

# cores claras o suficiente pra sumir contra o fundo creme — recebem contorno extra
HEX_CLAROS = {"#FFFFFF", "#F5F5F0", "#F5F5DC", "#F5F5F5"}

# ordem fixa pra comparação visual entre dias/coleções: preto sempre às 12h,
# sentido horário, mesma sequência em todo painel. "outros" e qualquer cor
# fora dessa lista vão sempre por último.
ORDEM_CANONICA = [
    "PRETO", "BRANCO", "OFF WHITE", "AZUL CLARO", "MARROM", "VERDE MILITAR",
    "BEGE", "VERMELHO", "CINZA", "CINZA ESCURO", "ROSA CLARO", "AZUL MARINHO",
]

# nome da coluna com o nome da cor na planilha — ajuste se for diferente
# (ex: "cor_traduzida_normalizado")
COLUNA_NOME_COR = "cor"


def _luminancia_baixa(hex_cor):
    hex_cor = str(hex_cor).lstrip("#")
    if len(hex_cor) != 6:
        return False
    r, g, b = (int(hex_cor[i:i + 2], 16) for i in (0, 2, 4))
    return (0.299 * r + 0.587 * g + 0.114 * b) < 128


def parsear_entradas(lista_entradas):
    """Cada item chega como 'Rótulo:caminho/arquivo.xlsx' — separa no primeiro ':'."""
    entradas = []
    for item in lista_entradas:
        if ":" not in item:
            raise ValueError(f"Entrada inválida: '{item}'. Use o formato 'Rótulo:caminho.xlsx'.")
        rotulo, caminho = item.split(":", 1)
        entradas.append((rotulo.strip(), caminho.strip()))
    return entradas


def _reordenar(df):
    """Aplica a ordem canônica de cor, pra comparação visual consistente entre painéis."""
    def chave(cor):
        cor_upper = str(cor).upper()
        if cor_upper in ORDEM_CANONICA:
            return ORDEM_CANONICA.index(cor_upper)
        return len(ORDEM_CANONICA)  # cores fora da lista (incl. "outros") vão pro fim

    if COLUNA_NOME_COR not in df.columns:
        # se a coluna de nome não existir com esse nome, não reordena (evita quebrar o script)
        return df

    return (
        df.assign(_ordem=df[COLUNA_NOME_COR].map(chave))
        .sort_values("_ordem")
        .drop(columns="_ordem")
        .reset_index(drop=True)
    )


def desenhar_donut(ax, paleta_path, rotulo):
    df = pd.read_excel(paleta_path, sheet_name="paleta_cor")
    df = _reordenar(df)

    cores = df["hex_representativo"].tolist()
    wedges, _ = ax.pie(
        df["percentual"], colors=cores, startangle=90, counterclock=False,
        wedgeprops=dict(width=0.42, edgecolor=CREME, linewidth=2),
    )

    # contorno extra pra fatias claras (branco, off white), que somem no fundo creme
    for wedge, (_, row) in zip(wedges, df.iterrows()):
        hex_cor = str(row["hex_representativo"]).upper()
        if hex_cor in HEX_CLAROS:
            wedge.set_edgecolor(MARROM_CAFE)
            wedge.set_linewidth(1.2)

    for wedge, (_, row) in zip(wedges, df.iterrows()):
        # só mostra o número se a fatia for grande o suficiente pra não virar poluição visual
        if row["percentual"] < 4:
            continue
        ang = math.radians((wedge.theta2 + wedge.theta1) / 2)
        x = 0.79 * math.cos(ang)
        y = 0.79 * math.sin(ang)
        cor_texto = CREME if _luminancia_baixa(row["hex_representativo"]) else MARROM_CAFE

        eh_outros = str(row["hex_representativo"]).upper() == HEX_OUTROS
        texto = f"outros\n{row['percentual']:.0f}%" if eh_outros else f"{row['percentual']:.0f}%"
        ax.text(x, y, texto, ha="center", va="center",
                fontsize=9.5 if eh_outros else 11, color=cor_texto,
                fontweight="bold", linespacing=1.3)

    ax.set_title(rotulo, fontsize=15, color=MARROM_CAFE, fontweight="bold", pad=12)
    ax.set_aspect("equal")


def gerar_comparativo(entradas, titulo, saida):
    n = len(entradas)
    fig, axes = plt.subplots(1, n, figsize=(4.6 * n, 5.4), dpi=100)
    fig.patch.set_facecolor(CREME)

    if n == 1:
        axes = [axes]  # matplotlib não devolve lista quando só tem 1 subplot

    for ax, (rotulo, caminho) in zip(axes, entradas):
        ax.set_facecolor(CREME)
        desenhar_donut(ax, caminho, rotulo)

    fig.suptitle(titulo, fontsize=20, color=MARROM_CAFE, fontweight="bold", y=1.04)
    fig.text(0.02, -0.02, "café, roupa e dados", fontsize=12, color=AZUL_JEANS, style="italic")

    plt.tight_layout()
    plt.savefig(saida, facecolor=CREME, bbox_inches="tight")
    plt.close()
    print(f"[ok] gráfico comparativo ({n} painéis) salvo em: {saida}")


def main():
    parser = argparse.ArgumentParser(description="Gera N donuts de paleta de cor lado a lado.")
    parser.add_argument("--entrada", action="append", required=True,
                          help="formato 'Rótulo:caminho.xlsx' — repita pra cada painel (qualquer quantidade)")
    parser.add_argument("--titulo", default="paleta de cor — comparativo")
    parser.add_argument("--saida", default="./output/paleta_comparativa.png")
    args = parser.parse_args()

    entradas = parsear_entradas(args.entrada)
    gerar_comparativo(entradas, args.titulo, args.saida)


if __name__ == "__main__":
    main()