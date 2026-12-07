from __future__ import annotations

import pandas as pd
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import MultiLabelBinarizer


def construir_matriz_multihot(
    df: pd.DataFrame,
    coluna_look: str,
    colunas_categoricas: list[str],
) -> tuple[pd.DataFrame, dict[str, MultiLabelBinarizer]]:
    """
    Constrói uma matriz multi-hot no nível de LOOK (não de peça).
    """
    blocos = []
    binarizadores = {}

    for coluna in colunas_categoricas:
        if coluna not in df.columns:
            continue
        
        agrupado = (
            df.groupby(coluna_look)[coluna]
            .apply(lambda serie: list(serie.dropna().unique()))
        )
        
        # Filtra apenas se houver elementos válidos
        agrupado = agrupado[agrupado.map(len) > 0]
        if agrupado.empty:
            continue

        prefixo = coluna.split("_")[0].lower()
        mlb = MultiLabelBinarizer()
        matriz = mlb.fit_transform(agrupado)
        
        colunas_nome = [f"{prefixo}__{classe}" for classe in mlb.classes_]
        bloco = pd.DataFrame(matriz, index=agrupado.index, columns=colunas_nome)
        blocos.append(bloco)
        binarizadores[coluna] = mlb

    if not blocos:
        raise ValueError("Nenhuma coluna categórica válida continha dados para gerar a matriz multi-hot.")

    matriz_final = pd.concat(blocos, axis=1).fillna(0)
    return matriz_final, binarizadores


def escolher_k_ideal(
    matriz: pd.DataFrame,
    k_min: int = 2,
    k_max: int = 8,
    random_state: int = 42,
) -> tuple[int, dict[int, float]]:
    scores = {}
    for k in range(k_min, k_max + 1):
        if k >= len(matriz):
            break  # Não podemos ter mais clusters do que amostras
        modelo = KMeans(n_clusters=k, random_state=random_state, n_init=10)
        labels = modelo.fit_predict(matriz)
        if len(set(labels)) < 2:
            continue
        score = silhouette_score(matriz, labels)
        scores[k] = round(score, 4)

    if not scores:
        raise ValueError("Não foi possível calcular silhouette score para nenhum k testado.")

    k_ideal = max(scores, key=scores.get)
    return k_ideal, scores


def ajustar_clusters(
    matriz: pd.DataFrame,
    k: int,
    random_state: int = 42,
) -> pd.Series:
    modelo = KMeans(n_clusters=k, random_state=random_state, n_init=10)
    labels = modelo.fit_predict(matriz)
    return pd.Series(labels, index=matriz.index, name="Cluster")


def perfil_dos_clusters(
    matriz: pd.DataFrame,
    labels: pd.Series,
    top_n: int = 6,
) -> pd.DataFrame:
    perfis = []
    for cluster_id in sorted(labels.unique()):
        indices = labels[labels == cluster_id].index
        subset = matriz.loc[indices]
        prevalencia = subset.mean().sort_values(ascending=False)
        top = prevalencia.head(top_n)
        for caracteristica, pct in top.items():
            perfis.append({
                "Cluster": cluster_id,
                "Tamanho_Cluster": len(indices),
                "Caracteristica": caracteristica,
                "Prevalencia_no_Cluster": round(pct * 100, 1),
            })
    return pd.DataFrame(perfis)


def segmentar_estilo(
    df: pd.DataFrame,
    coluna_look: str = "arquivo_origem",
    colunas_categoricas: list[str] | None = None,
    k_min: int = 2,
    k_max: int = 8,
    k_manual: int | None = None,
) -> dict:
    if colunas_categoricas is None:
        candidatas = [
            "peca_normalizado", 
            "cor_traduzida_normalizado", 
            "textura_normalizado", 
            "silhueta_normalizado"
        ]
        colunas_categoricas = [c for c in candidatas if c in df.columns]

    matriz, _ = construir_matriz_multihot(df, coluna_look, colunas_categoricas)

    if k_manual:
        k_escolhido = k_manual
        scores = {}
    else:
        k_escolhido, scores = escolher_k_ideal(matriz, k_min, k_max)

    labels = ajustar_clusters(matriz, k_escolhido)
    perfil = perfil_dos_clusters(matriz, labels)
    resumo_tamanho = labels.value_counts().sort_index()

    return {
        "matriz": matriz,
        "k_escolhido": k_escolhido,
        "scores_testados": scores,
        "labels": labels,
        "perfil": perfil,
        "resumo_tamanho": resumo_tamanho,
    }


if __name__ == "__main__":
    INPUT_PATH = "../dados_processados/analise/resultado_final.xlsx"
    df = pd.read_excel(INPUT_PATH, sheet_name="dados_consolidados")

    # Mantém só peças de vestuário (exclui bolsa/calçado/acessório) — mesma regra de
    # ../analise/calcular_paleta_cor.py::filtrar_apenas_roupas. O nome da coluna é
    # "posicao_peca" (sem cedilha) e os valores vêm em minúsculas, como gerados por
    # ../coleta/coletar_dados.py — um filtro com grafia diferente nunca bateria com
    # nenhuma linha real da base.
    if "posicao_peca" in df.columns:
        df = df[df["posicao_peca"].str.lower().isin(["parte de cima", "parte de baixo", "peça única"])]

    resultado = segmentar_estilo(df, coluna_look="arquivo_origem")

    print(f"k testado de 2 a 8. Scores de silhouette: {resultado['scores_testados']}")
    print(f"k escolhido automaticamente: {resultado['k_escolhido']}")
    print()
    print("=== Tamanho de cada cluster ===")
    print(resultado["resumo_tamanho"])
    print()
    print("=== Perfil de cada cluster (top características) ===")
    print(resultado["perfil"].to_string(index=False))

    # Salva o resultado
    resultado["labels"].reset_index().rename(
        columns={"index": "arquivo_origem", 0: "Cluster"}
    ).to_excel("../dados_processados/analise/roupas/Segmentacao_Clusters.xlsx", index=False)
    print("\nSalvo em Segmentacao_Clusters.xlsx")