"""
Análise de Tendência por Frequência e Comparação — pipeline reutilizável
---------------------------------------------------------------------------
Pensado para desfiles, coleções e eventos de moda — onde a pergunta
certa NÃO é "quais grupos escondidos existem" (isso é problema de
clustering, ver segmentacao_estilo.py), e sim: "esse atributo está
em alta, e o quanto disso é real vs. ruído estatístico?"

Cobre:
  1. Share of collection: % de looks com cada atributo (peça, cor,
     silhueta, textura)
  2. Intervalo de confiança para essa proporção (Wilson score) —
     essencial quando a base é pequena (coleções costumam ter só
     30-60 looks), pra não afirmar um % com falsa precisão
  3. Comparação entre dois períodos/coleções/marcas (delta % e teste
     estatístico de diferença de proporção)

Formato de entrada esperado: base longa (uma linha por peça), com
uma coluna identificando o look e uma coluna categórica por atributo
— o mesmo formato usado no restante do projeto.
"""

from __future__ import annotations

import pandas as pd
import numpy as np
from scipy.stats import norm, chi2_contingency


def share_of_collection(
    df: pd.DataFrame,
    coluna_look: str,
    coluna_atributo: str,
) -> pd.DataFrame:
    """
    Calcula o "share of collection" de cada valor de um atributo:
    a % de LOOKS (não de peças) que contém aquele valor pelo menos
    uma vez.

    Isso é diferente de simplesmente contar ocorrências de peça —
    um look com 2 blusas pretas conta 1 vez para "Preto", não 2.
    """
    total_looks = df[coluna_look].nunique()
    presenca_por_look = (
        df.groupby([coluna_look, coluna_atributo]).size().reset_index()
        .groupby(coluna_atributo)[coluna_look].nunique()
    )
    resultado = presenca_por_look.reset_index()
    resultado.columns = [coluna_atributo, "Looks_Com_Atributo"]
    resultado["Total_Looks"] = total_looks
    resultado["Share_Pct"] = round(resultado["Looks_Com_Atributo"] / total_looks * 100, 1)
    return resultado.sort_values("Share_Pct", ascending=False).reset_index(drop=True)


def intervalo_confianca_wilson(
    contagem: int,
    total: int,
    confianca: float = 0.95,
) -> tuple[float, float]:
    """
    Intervalo de confiança de Wilson para uma proporção — mais
    confiável que o intervalo normal simples quando a amostra é
    pequena ou a proporção está perto de 0% ou 100% (comum em
    coleções de desfile, que costumam ter poucos looks).

    Retorna (limite_inferior, limite_superior), em %.
    """
    if total == 0:
        return (0.0, 0.0)

    z = norm.ppf(1 - (1 - confianca) / 2)
    p = contagem / total
    denominador = 1 + z**2 / total
    centro = p + z**2 / (2 * total)
    margem = z * np.sqrt((p * (1 - p) / total) + (z**2 / (4 * total**2)))

    limite_inf = (centro - margem) / denominador
    limite_sup = (centro + margem) / denominador
    return (round(limite_inf * 100, 1), round(limite_sup * 100, 1))


def share_com_intervalo(
    df: pd.DataFrame,
    coluna_look: str,
    coluna_atributo: str,
    confianca: float = 0.95,
) -> pd.DataFrame:
    """Junta o share_of_collection com o intervalo de confiança de cada linha."""
    resultado = share_of_collection(df, coluna_look, coluna_atributo)
    intervalos = resultado.apply(
        lambda linha: intervalo_confianca_wilson(
            linha["Looks_Com_Atributo"], linha["Total_Looks"], confianca
        ),
        axis=1,
    )
    resultado["IC_Inferior"] = intervalos.apply(lambda x: x[0])
    resultado["IC_Superior"] = intervalos.apply(lambda x: x[1])
    return resultado


def comparar_dois_periodos(
    df_a: pd.DataFrame,
    df_b: pd.DataFrame,
    coluna_look: str,
    coluna_atributo: str,
    nome_a: str = "Período A",
    nome_b: str = "Período B",
) -> pd.DataFrame:
    """
    Compara o share_of_collection de um mesmo atributo entre duas
    bases (duas temporadas, duas marcas, dois desfiles).

    Para cada valor do atributo, calcula:
      - share em A, share em B
      - delta percentual (B - A)
      - se a diferença é estatisticamente significativa (qui-quadrado
        2x2: presença/ausência do atributo x período A/B)

    Isso é o que permite afirmar "X cresceu Y%" com uma base real de
    significância, em vez de comparar dois números soltos.
    """
    share_a = share_of_collection(df_a, coluna_look, coluna_atributo)
    share_b = share_of_collection(df_b, coluna_look, coluna_atributo)

    total_a = df_a[coluna_look].nunique()
    total_b = df_b[coluna_look].nunique()

    valores = set(share_a[coluna_atributo]) | set(share_b[coluna_atributo])
    linhas = []

    for valor in valores:
        cont_a = share_a.loc[share_a[coluna_atributo] == valor, "Looks_Com_Atributo"]
        cont_a = int(cont_a.iloc[0]) if len(cont_a) else 0
        cont_b = share_b.loc[share_b[coluna_atributo] == valor, "Looks_Com_Atributo"]
        cont_b = int(cont_b.iloc[0]) if len(cont_b) else 0

        pct_a = round(cont_a / total_a * 100, 1) if total_a else 0.0
        pct_b = round(cont_b / total_b * 100, 1) if total_b else 0.0
        delta = round(pct_b - pct_a, 1)

        # Tabela de contingência 2x2: [presente, ausente] x [A, B]
        tabela = [
            [cont_a, total_a - cont_a],
            [cont_b, total_b - cont_b],
        ]
        try:
            _, p_valor, _, _ = chi2_contingency(tabela, correction=True)
        except ValueError:
            p_valor = float("nan")

        linhas.append({
            "Atributo": valor,
            f"Share_{nome_a}_Pct": pct_a,
            f"Share_{nome_b}_Pct": pct_b,
            "Delta_Pct": delta,
            "P_Valor_Qui2": round(p_valor, 4) if p_valor == p_valor else None,
            "Estatisticamente_Significativo_95pct": (
                p_valor < 0.05 if p_valor == p_valor else None
            ),
        })

    resultado = pd.DataFrame(linhas).sort_values("Delta_Pct", ascending=False, key=abs)
    return resultado.reset_index(drop=True)


if __name__ == "__main__":
    # ------------------------------------------------------------------
    # Exemplo de uso: comparar duas "coleções" fictícias a partir da
    # mesma base tratada (na prática, df_a e df_b viriam de dois
    # arquivos/temporadas/marcas diferentes)
    # ------------------------------------------------------------------
    INPUT_PATH = "./output/resultado_final.xlsx"
    df = pd.read_excel(INPUT_PATH)

    if "Categoria" in df.columns:
        df = df[df["Categoria"].isin(["parte de cima", "parte de baixo", "peca unica"])]

    print("=== Share of collection: cor (com intervalo de confiança) ===")
    resultado_cor = share_com_intervalo(df, "arquivo_origem", "cor_traduzida_normalizado")
    print(resultado_cor.head(10).to_string(index=False))
    print()
    print("Nota: quando o intervalo de confiança é largo (ex: 20% a 45%),")
    print("isso sinaliza que a amostra é pequena demais pra afirmar o % com")
    print("precisão — é exatamente esse tipo de honestidade estatística que")
    print("falta na maioria do conteúdo de 'dado de moda' que circula por aí.")