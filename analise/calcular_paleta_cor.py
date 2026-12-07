"""
Calcula a distribuição de paleta de cor a partir da base consolidada (aba
'dados_consolidados' gerada pelo calcular_trend_score.py).

Diferente do trend_score (que mede % de looks com um atributo, não-exclusivo,
pode somar mais de 100%), aqui cada PEÇA conta para uma única cor normalizada —
o resultado é uma distribuição mutuamente exclusiva que soma 100%, igual ao
donut "colour palette" da Data Fashion Brief.

Também classifica automaticamente cada cor como "base" (neutro: preto, branco,
off-white, bege, cinza, marrom) ou deixa em branco pra você decidir manualmente
entre "secundaria" e "destaque" — essa segunda parte é curadoria editorial, não
dá pra automatizar (qual cor "conta a história da temporada" é uma leitura sua).

USO:
    python calcular_paleta_cor.py --base ./resultado_final.xlsx --saida ./paleta_cor.xlsx --top 12
"""

import argparse
import sys

import pandas as pd

CORES_NEUTRAS = {
    "preto", "branco", "off-white", "off white", "bege", "nude", "cru"}

# posicao_peca que NÃO conta como "roupa" — bolsa, calçado e acessório têm paletas de
# cor/material próprias (metal, couro, pedraria) que não devem entrar na paleta de
# cor das peças de vestuário, senão enviesam o resultado da categoria "roupas".
POSICOES_FORA_DE_ROUPAS = {"bolsa", "calçado", "acessório"}


def classificar_camada(nome_cor):
    return "base" if nome_cor.strip().lower() in CORES_NEUTRAS else ""  # "" = decidir manualmente


def filtrar_apenas_roupas(base):
    """Remove bolsa/calçado/acessório da base, mantendo só peças de vestuário
    (parte de cima, parte de baixo, peça única) — usar antes de calcular a paleta
    de cor da categoria "roupas", para não misturar material de acessório nela."""
    if "posicao_peca" not in base.columns:
        sys.exit("Coluna 'posicao_peca' não encontrada na base.")
    posicao_normalizada = (base["posicao_peca"].astype(str).str.lower().str.strip()
                            .str.replace("ç", "c").str.replace("á", "a"))
    fora_normalizado = {p.replace("ç", "c").replace("á", "a") for p in POSICOES_FORA_DE_ROUPAS}
    return base[~posicao_normalizada.isin(fora_normalizado)].copy()


def calcular_paleta(base, top_n, posicao=None, dia=None, apenas_roupas=False):

    if apenas_roupas:
        base = filtrar_apenas_roupas(base)

    if dia is not None:
        if "dia_evento" not in base.columns:
            sys.exit("Coluna 'dia_evento' não encontrada na base.")
        base = base[base["dia_evento"] == dia]
        if base.empty:
            sys.exit(f"Nenhuma linha encontrada para dia_evento={dia} — confira o número do dia.")

    if posicao:
        if "posicao_peca" not in base.columns:
            sys.exit("Coluna 'posicao_peca' não encontrada na base.")
        base = base[base["posicao_peca"].astype(str).str.lower().str.strip()
                     .str.replace("ç", "c").str.replace("á", "a") == posicao.lower().strip()]

    cor_normalizada = (base["cor_traduzida_normalizado"].astype("string")
                       .str.strip().str.upper().str.replace(r"[\s-]+", "_", regex=True))
    validos = base[cor_normalizada != "NAO_IDENTIFICADO"].copy()
    
    if validos.empty:
        sys.exit("Nenhuma cor identificada na base — confira se a coluna cor_traduzida_normalizado está preenchida.")

    total_pecas = len(validos)
    contagem = validos.groupby("cor_traduzida_normalizado").size().sort_values(ascending=False)

    # hex representativo = o hex mais frequente daquela cor normalizada na base real
    # (não inventamos hex — usamos o que a própria IA já extraiu por peça)
    hex_representativo = (
        validos.groupby("cor_traduzida_normalizado")["cor_hex"].agg(lambda x: x.value_counts().idxmax())
    )

    top = contagem.head(top_n)
    outros = contagem.iloc[top_n:].sum()

    linhas = []
    for cor, n in top.items():
        linhas.append({
            "cor": cor,
            "hex_representativo": hex_representativo.get(cor, "#CCCCCC"),
            "n_pecas": int(n),
            "percentual": round(n / total_pecas * 100, 1),
            "camada": classificar_camada(cor),
        })
    if outros > 0:
        linhas.append({
            "cor": "outros",
            "hex_representativo": "#CCCCCC",
            "n_pecas": int(outros),
            "percentual": round(outros / total_pecas * 100, 1),
            "camada": "",
        })

    return pd.DataFrame(linhas)


def main():
    parser = argparse.ArgumentParser(description="Calcula a distribuição de paleta de cor (mutuamente exclusiva).")
    parser.add_argument("--base", required=True, help="arquivo .xlsx com a aba dados_consolidados")
    parser.add_argument("--saida", default="paleta_cor.xlsx", help="caminho do arquivo de saída")
    parser.add_argument("--top", type=int, default=6, help="quantas cores principais mostrar (resto vira 'outros')")
    parser.add_argument("--posicao", default=None,
                          help="filtra por posicao_peca antes de calcular (ex: calcado, acessorio)")
    parser.add_argument("--apenas-roupas", action="store_true",
                          help="exclui bolsa/calçado/acessório antes de calcular — usar pra gerar a "
                               "paleta da categoria 'roupas' sem a cor dos acessórios enviesando o resultado")
    parser.add_argument("--dia", type=int, default=None,
                          help="filtra por dia_evento antes de calcular (ex: 2). Sem esse argumento, "
                               "calcula com TODOS os dias juntos (comportamento padrão, igual sempre foi).")

    args = parser.parse_args()

    base = pd.read_excel(args.base, sheet_name="dados_consolidados")
    paleta = calcular_paleta(base, args.top, posicao=args.posicao, dia=args.dia, apenas_roupas=args.apenas_roupas)
    paleta.to_excel(args.saida, sheet_name="paleta_cor", index=False)
    print(paleta.to_string(index=False))
    print(f"\n[ok] salvo em: {args.saida}")
    print("\n[próximo passo manual] abra o arquivo e preencha a coluna 'camada' das linhas em "
          "branco com 'secundaria' ou 'destaque' — isso é curadoria sua (qual cor conta a "
          "história da temporada), não dá pra calcular sozinho. As linhas 'base' (neutros) "
          "já vieram classificadas automaticamente.")


if __name__ == "__main__":
    main()