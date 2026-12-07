"""
Calcula o trend_score por dia do evento (não agregado), pra mostrar a EVOLUÇÃO de uma
tendência ao longo da semana — "começou em 12% no dia 1 e fechou em 61% no dia 4" — em
vez de só o número final agregado.

USO:
    python calcular_evolucao_dias.py --base ./resultado_final.xlsx --saida ./evolucao_dias.xlsx

Gera duas abas:
- evolucao_longa: dia_evento | tipo | atributo | trend_score_dia | n_pessoas_dia | n_total_dia
  (formato longo, bom pra gráfico de linha)
- variacao_resumo: atributo | tipo | score_dia_inicial | score_dia_final | variacao_pp
  (ranking de quem mais subiu/desceu do primeiro ao último dia coletado)
"""

import argparse
import sys

import pandas as pd

COLUNAS_POR_TIPO = {
    "peca": "peca_normalizado",
    "cor": "cor_traduzida_normalizado",
    "textura": "textura_normalizado",
    "silhueta": "silhueta_normalizado",
}
VALOR_VAZIO = {"NAO_IDENTIFICADO", "nan", "none", ""}


def calcular_trend_score_por_dia(base):
    dias = sorted(base["dia_evento"].dropna().unique())
    linhas = []

    for dia in dias:
        base_dia = base[base["dia_evento"] == dia]
        total_pessoas_dia = base_dia["pessoa_id"].nunique()
        if total_pessoas_dia == 0:
            continue

        for tipo, coluna in COLUNAS_POR_TIPO.items():
            subset = base_dia[~base_dia[coluna].astype(str).str.upper().isin(VALOR_VAZIO)]
            contagem = subset.groupby(coluna)["pessoa_id"].nunique()
            for valor, n_pessoas in contagem.items():
                linhas.append({
                    "dia_evento": dia,
                    "tipo": tipo,
                    "atributo": valor,
                    "n_pessoas_dia": n_pessoas,
                    "n_total_dia": total_pessoas_dia,
                    "trend_score_dia": round(n_pessoas / total_pessoas_dia, 4),
                })

        colunas_trend = [c for c in ["trend_1", "trend_2", "trend_3"] if c in base.columns]
        if colunas_trend:
            pares = []
            for col in colunas_trend:
                sub = base_dia[["pessoa_id", col]].dropna()
                sub = sub[sub[col].astype(str).str.strip() != ""]
                sub.columns = ["pessoa_id", "valor"]
                pares.append(sub)
            if pares:
                trends_long = pd.concat(pares, ignore_index=True).drop_duplicates(subset=["pessoa_id", "valor"])
                contagem_trend = trends_long.groupby("valor")["pessoa_id"].nunique()
                for valor, n_pessoas in contagem_trend.items():
                    linhas.append({
                        "dia_evento": dia,
                        "tipo": "trend",
                        "atributo": valor,
                        "n_pessoas_dia": n_pessoas,
                        "n_total_dia": total_pessoas_dia,
                        "trend_score_dia": round(n_pessoas / total_pessoas_dia, 4),
                    })

    if not linhas:
        sys.exit("Nenhum dado encontrado — confira se a coluna dia_evento está preenchida na base.")

    return pd.DataFrame(linhas).sort_values(["tipo", "atributo", "dia_evento"]).reset_index(drop=True)


def calcular_variacao(evolucao_longa):
    """Pra cada atributo, compara o score do primeiro dia em que apareceu com o do último —
    não necessariamente dia 1 e dia 4, caso o atributo só tenha surgido depois (ex: uma
    tendência que só nasceu no dia 2)."""
    linhas = []
    for (tipo, atributo), grupo in evolucao_longa.groupby(["tipo", "atributo"]):
        grupo = grupo.sort_values("dia_evento")
        se_apenas_um_dia = len(grupo) == 1
        primeiro = grupo.iloc[0]
        ultimo = grupo.iloc[-1]

        linhas.append({
            "tipo": tipo,
            "atributo": atributo,
            "dia_inicial": int(primeiro["dia_evento"]),
            "score_dia_inicial": primeiro["trend_score_dia"],
            "dia_final": int(ultimo["dia_evento"]),
            "score_dia_final": ultimo["trend_score_dia"],
            "variacao_pp": round((ultimo["trend_score_dia"] - primeiro["trend_score_dia"]) * 100, 1),
            "apareceu_em_1_dia_so": se_apenas_um_dia,
        })

    return pd.DataFrame(linhas).sort_values("variacao_pp", ascending=False).reset_index(drop=True)


def main():
    parser = argparse.ArgumentParser(description="Calcula a evolução do trend_score dia a dia.")
    parser.add_argument("--base", required=True, help="arquivo .xlsx com a aba dados_consolidados")
    parser.add_argument("--saida", default="evolucao_dias.xlsx")
    args = parser.parse_args()

    base = pd.read_excel(args.base, sheet_name="dados_consolidados")
    if base["dia_evento"].nunique() < 2:
        print("[aviso] só há 1 dia de dado na base — evolução entre dias não faz sentido ainda, "
              "mas vou gerar mesmo assim pra você conferir a estrutura.")

    evolucao_longa = calcular_trend_score_por_dia(base)
    variacao_resumo = calcular_variacao(evolucao_longa)

    with pd.ExcelWriter(args.saida, engine="openpyxl") as writer:
        evolucao_longa.to_excel(writer, sheet_name="evolucao_longa", index=False)
        variacao_resumo.to_excel(writer, sheet_name="variacao_resumo", index=False)

    print("Maiores altas (dia inicial -> dia final):")
    print(variacao_resumo.head(10).to_string(index=False))
    print(f"\n[ok] salvo em: {args.saida}")


if __name__ == "__main__":
    main()