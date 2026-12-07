"""
Diagnóstico de taxa de 'nao_identificado' por categoria de peça e por modelo — roda
sobre a planilha já gerada pelo coletar_analises_dia.py (aba 'dados').

Objetivo: separar dois cenários que parecem iguais no total mas pedem correções diferentes:
  1. Concentrado numa posicao_peca específica -> provável vocabulário raso no prompt pra
     aquela categoria (mesmo padrão da armadilha #8, em textura/silhueta em vez de peça).
  2. Espalhado uniformemente entre categorias -> mais provável ser limitação genuína da
     imagem (ângulo, resolução, oclusão) do que problema de prompt.
  3. Concentrado num modelo específico -> problema do modelo, não do prompt — nesse caso
     vale rever se esse modelo continua na lista MODELOS_FALLBACK.

USO:
    python diagnostico_nao_identificado.py --planilha sessao_dia1.xlsx
"""

import argparse

import pandas as pd


def tabela_taxa_nao_identificado(df, coluna, contexto):
    """Taxa de 'nao_identificado' na coluna dada, cruzada por posicao_peca e por modelo.
    contexto é só o rótulo impresso (ex: 'TEXTURA', 'SILHUETA')."""
    print(f"\n{'=' * 60}")
    print(f"{contexto} — taxa de nao_identificado")
    print(f"{'=' * 60}")

    # exclui linhas de erro/sem-peça — essas já são tratadas à parte na aba nao_processadas
    # e contaminariam a taxa por categoria com denominador errado
    base = df[~df["peca_bruto"].isin(["ERRO_PROCESSAMENTO", "NENHUMA_PECA_IDENTIFICADA"])].copy()

    if base.empty:
        print("Sem linhas válidas pra analisar.")
        return

    base["_e_nao_identificado"] = base[coluna].astype(str).str.strip().str.lower().eq("nao_identificado")

    print("\nPor posicao_peca:")
    por_posicao = (
        base.groupby("posicao_peca")["_e_nao_identificado"]
        .agg(total="count", nao_identificadas="sum")
        .assign(taxa_pct=lambda t: (t["nao_identificadas"] / t["total"] * 100).round(1))
        .sort_values("taxa_pct", ascending=False)
    )
    print(por_posicao.to_string())

    print("\nPor modelo_ia_usado:")
    por_modelo = (
        base.groupby("modelo_ia_usado")["_e_nao_identificado"]
        .agg(total="count", nao_identificadas="sum")
        .assign(taxa_pct=lambda t: (t["nao_identificadas"] / t["total"] * 100).round(1))
        .sort_values("taxa_pct", ascending=False)
    )
    print(por_modelo.to_string())

    print("\nCruzado (posicao_peca x modelo_ia_usado) — só nao_identificado:")
    cruzado = (
        base[base["_e_nao_identificado"]]
        .groupby(["posicao_peca", "modelo_ia_usado"])
        .size()
        .rename("ocorrencias")
        .reset_index()
        .sort_values("ocorrencias", ascending=False)
    )
    if cruzado.empty:
        print("Nenhuma ocorrência.")
    else:
        print(cruzado.to_string(index=False))


def main():
    parser = argparse.ArgumentParser(description="Diagnóstico de nao_identificado por categoria e modelo.")
    parser.add_argument("--planilha", required=True, help="caminho da planilha gerada (ex: sessao_dia1.xlsx)")
    args = parser.parse_args()

    print(f"[info] lendo '{args.planilha}'...", flush=True)

    try:
        xls = pd.ExcelFile(args.planilha)
    except FileNotFoundError:
        raise SystemExit(f"[erro] arquivo não encontrado: '{args.planilha}' — confere o caminho "
                          f"(relativo à pasta onde você está rodando o script, não à pasta do script).")
    except Exception as erro:
        raise SystemExit(f"[erro] não consegui abrir '{args.planilha}': {erro}")

    if "dados" not in xls.sheet_names:
        raise SystemExit(f"[erro] a planilha não tem uma aba chamada 'dados'. "
                          f"Abas encontradas: {xls.sheet_names}")

    df = pd.read_excel(xls, sheet_name="dados")
    print(f"[info] {len(df)} linha(s) lida(s) da aba 'dados'.", flush=True)

    if df.empty:
        raise SystemExit("[erro] a aba 'dados' está vazia — nada pra diagnosticar.")

    colunas_esperadas = {"posicao_peca", "modelo_ia_usado", "peca_bruto", "textura_bruto", "silhueta_bruto"}
    faltando = colunas_esperadas - set(df.columns)
    if faltando:
        raise SystemExit(f"[erro] faltam colunas na planilha: {faltando}. Colunas encontradas: "
                          f"{list(df.columns)}. Confere se é a saída do coletar_analises_dia.py "
                          f"atual (com modelo_ia_usado).")

    tabela_taxa_nao_identificado(df, "textura_bruto", "TEXTURA")
    tabela_taxa_nao_identificado(df, "silhueta_bruto", "SILHUETA_OU_FORMATO")

    # checagem extra específica pra silhueta: quantas vezes veio nao_identificado em vez
    # de nao_aplicavel pra acessório-não-bolsa — isso indicaria a IA não aplicando a
    # distinção do prompt corretamente, não uma limitação genuína de visão
    print(f"\n{'=' * 60}")
    print("SILHUETA_OU_FORMATO em acessório (não-bolsa) — nao_identificado vs nao_aplicavel")
    print(f"{'=' * 60}")
    acessorio_nao_bolsa = df[
        (df["posicao_peca"].astype(str).str.strip().str.lower() == "acessório")
    ]
    if acessorio_nao_bolsa.empty:
        print("Nenhuma linha de acessório encontrada.")
    else:
        contagem = acessorio_nao_bolsa["silhueta_bruto"].astype(str).str.strip().str.lower().value_counts()
        print(contagem.to_string())
        print("\nSe 'nao_identificado' aparecer com frequência aqui, vale checar se a IA está "
              "confundindo 'não dá pra ver' com 'não se aplica' em itens como chapéu, cinto, "
              "óculos — que deveriam vir quase sempre como nao_aplicavel.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise  # SystemExit já tem mensagem própria, não precisa de traceback
    except Exception:
        import traceback
        print("[erro] o script quebrou com uma exceção não prevista:", flush=True)
        traceback.print_exc()
        raise SystemExit(1)