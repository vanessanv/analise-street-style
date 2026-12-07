"""
Calcula co-ocorrência entre dois tipos de atributo (ex: trend + textura, peça + peça) —
responde "quando aparece X, o que costuma vir junto?", em vez de olhar cada atributo isolado.

Métrica usada: LIFT
    lift(A, B) = P(A e B no mesmo look) / (P(A) * P(B))
    lift = 1   -> A e B são independentes (não têm relação especial)
    lift > 1   -> A e B aparecem juntos MAIS do que o esperado ao acaso (associação real)
    lift < 1   -> A e B se evitam (raramente aparecem no mesmo look)

Só pares com suporte mínimo (--min-looks) entram no resultado, pra não destacar uma
"associação" que na verdade é só 1 ou 2 looks isolados.

USO:
    python calcular_coocorrencia.py --base ./resultado_final.xlsx --tipo-a trend --tipo-b textura --saida ./coocorrencia.xlsx

    # agrupado por âncora (ex: "com o que o Preto/Branco/Bege aparecem"), só pra tipo_a == tipo_b:
    python calcular_coocorrencia.py --base ./resultado_final.xlsx --tipo-a cor --tipo-b cor --ancoras "Preto,Branco,Bege" --saida ./coocorrencia_cor.xlsx
"""

import argparse
import itertools
import sys
from collections import defaultdict

import pandas as pd

COLUNAS_POR_TIPO = {
    "peca": "peca_normalizado",
    "cor": "cor_traduzida_normalizado",
    "textura": "textura_normalizado",
    "silhueta": "silhueta_normalizado",
}
VALOR_VAZIO = {"NAO_IDENTIFICADO", "nan", "none", ""}


def valores_por_look(base, tipo):
    """Devolve um dict {pessoa_id: set(valores distintos daquele tipo presentes no look)}."""
    resultado = defaultdict(set)

    if tipo == "trend":
        colunas_trend = [c for c in ["trend_1", "trend_2", "trend_3"] if c in base.columns]
        if not colunas_trend:
            sys.exit("Nenhuma coluna trend_1/2/3 encontrada na base.")
        for col in colunas_trend:
            sub = base[["pessoa_id", col]].dropna()
            for pid, valor in zip(sub["pessoa_id"], sub[col]):
                valor = str(valor).strip()
                if valor and valor.lower() not in VALOR_VAZIO:
                    resultado[pid].add(valor)
    else:
        if tipo not in COLUNAS_POR_TIPO:
            sys.exit(f"Tipo '{tipo}' inválido. Use um de: {list(COLUNAS_POR_TIPO) + ['trend']}")
        coluna = COLUNAS_POR_TIPO[tipo]
        sub = base[["pessoa_id", coluna]].dropna()
        for pid, valor in zip(sub["pessoa_id"], sub[coluna]):
            valor = str(valor).strip()
            if valor and valor.upper() not in VALOR_VAZIO:
                resultado[pid].add(valor)

    return resultado


def calcular_coocorrencia(base, tipo_a, tipo_b, min_looks=3):
    mapa_a = valores_por_look(base, tipo_a)
    mapa_b = valores_por_look(base, tipo_b)

    todos_looks = set(mapa_a) | set(mapa_b)
    total_looks = len(todos_looks)
    if total_looks == 0:
        sys.exit("Nenhum look com dado válido pros dois tipos escolhidos.")

    # conta looks por valor (denominador de P(A) e P(B))
    contagem_a = defaultdict(int)
    for valores in mapa_a.values():
        for v in valores:
            contagem_a[v] += 1
    contagem_b = defaultdict(int)
    for valores in mapa_b.values():
        for v in valores:
            contagem_b[v] += 1

    # conta co-ocorrências por par (valor_a, valor_b) no mesmo look
    contagem_par = defaultdict(int)
    for pid in todos_looks:
        va = mapa_a.get(pid, set())
        vb = mapa_b.get(pid, set())
        if tipo_a == tipo_b:
            # evita parear um valor consigo mesmo, e não conta o par (X,Y) e (Y,X) separadamente
            for x, y in itertools.combinations(sorted(va | vb), 2):
                contagem_par[(x, y)] += 1
        else:
            for x in va:
                for y in vb:
                    contagem_par[(x, y)] += 1

    linhas = []
    for (valor_a, valor_b), n_ambos in contagem_par.items():
        if n_ambos < min_looks:
            continue
        p_a = contagem_a[valor_a] / total_looks
        p_b = contagem_b[valor_b] / total_looks
        p_ambos = n_ambos / total_looks
        lift = round(p_ambos / (p_a * p_b), 2) if p_a > 0 and p_b > 0 else None

        linhas.append({
            "valor_a": valor_a,
            "valor_b": valor_b,
            "n_looks_com_ambos": n_ambos,
            "pct_looks_com_ambos": round(p_ambos * 100, 1),
            "lift": lift,
        })

    resultado = pd.DataFrame(linhas)
    if resultado.empty:
        print(f"[aviso] nenhum par passou do suporte mínimo de {min_looks} looks. "
              f"Tente reduzir --min-looks ou confira se os tipos escolhidos têm dado suficiente.")
        return resultado

    return resultado.sort_values("lift", ascending=False).reset_index(drop=True)


def agrupar_por_ancora(resultado, ancoras):
    """Reorganiza o resultado de coocorrência do mesmo tipo (ex: cor+cor) em torno de
    valores "âncora" (ex: Preto, Branco, Bege) — responde "com o que o Preto aparece",
    "com o que o Branco aparece" etc, em vez de uma lista solta de pares.

    Só funciona em cima de um resultado onde tipo_a == tipo_b (mesma coluna dos dois lados),
    já que aqui os pares foram gerados sem repetição (X,Y) e não (Y,X) — por isso checamos
    os dois lados do par pra cada âncora.
    """
    ancoras_norm = {a.strip().lower(): a.strip() for a in ancoras}
    linhas = []

    for _, row in resultado.iterrows():
        a_lower = str(row["valor_a"]).strip().lower()
        b_lower = str(row["valor_b"]).strip().lower()

        if a_lower in ancoras_norm:
            linhas.append({
                "ancora": ancoras_norm[a_lower],
                "combinado_com": row["valor_b"],
                "n_looks_com_ambos": row["n_looks_com_ambos"],
                "pct_looks_com_ambos": row["pct_looks_com_ambos"],
                "lift": row["lift"],
            })
        if b_lower in ancoras_norm and b_lower != a_lower:
            linhas.append({
                "ancora": ancoras_norm[b_lower],
                "combinado_com": row["valor_a"],
                "n_looks_com_ambos": row["n_looks_com_ambos"],
                "pct_looks_com_ambos": row["pct_looks_com_ambos"],
                "lift": row["lift"],
            })

    agrupado = pd.DataFrame(linhas)
    if agrupado.empty:
        print(f"[aviso] nenhuma das âncoras {list(ancoras_norm.values())} apareceu no resultado "
              f"acima do suporte mínimo. Confira a grafia exata (deve bater com o valor "
              f"normalizado, ex: 'Preto', não 'preto solido').")
        return agrupado

    return agrupado.sort_values(["ancora", "lift"], ascending=[True, False]).reset_index(drop=True)


def main():
    parser = argparse.ArgumentParser(description="Calcula co-ocorrência (lift) entre dois tipos de atributo.")
    parser.add_argument("--base", required=True, help="arquivo .xlsx com a aba dados_consolidados")
    parser.add_argument("--tipo-a", required=True, choices=["peca", "cor", "textura", "silhueta", "trend"])
    parser.add_argument("--tipo-b", required=True, choices=["peca", "cor", "textura", "silhueta", "trend"])
    parser.add_argument("--min-looks", type=int, default=3,
                          help="suporte mínimo (nº de looks) pra um par entrar no resultado (padrão: 3)")
    parser.add_argument("--ancoras", default=None,
                          help="lista de valores âncora separados por vírgula (ex: 'Preto,Branco,Bege'). "
                               "Só faz sentido quando --tipo-a e --tipo-b são iguais (ex: cor+cor). "
                               "Gera uma aba extra agrupando o resultado por âncora.")
    parser.add_argument("--saida", default="coocorrencia.xlsx")
    parser.add_argument("--dia", type=int, default=None,
                          help="filtra por dia_evento antes de calcular (ex: 2). Sem esse argumento, "
                               "calcula com TODOS os dias juntos (comportamento padrão, igual sempre foi).")
    args = parser.parse_args()

    base = pd.read_excel(args.base, sheet_name="dados_consolidados")
    if args.dia is not None:
        if "dia_evento" not in base.columns:
            sys.exit("Coluna 'dia_evento' não encontrada na base.")
        base = base[base["dia_evento"] == args.dia]
        if base.empty:
            sys.exit(f"Nenhuma linha encontrada para dia_evento={args.dia} — confira o número do dia.")
    resultado = calcular_coocorrencia(base, args.tipo_a, args.tipo_b, args.min_looks)

    with pd.ExcelWriter(args.saida, engine="openpyxl") as writer:
        resultado.to_excel(writer, sheet_name="coocorrencia", index=False)
        print(resultado.head(15).to_string(index=False))

        if args.ancoras:
            if args.tipo_a != args.tipo_b:
                print("[aviso] --ancoras foi passado mas --tipo-a e --tipo-b são diferentes — "
                      "agrupamento por âncora só faz sentido para pares do mesmo tipo (ex: cor+cor). "
                      "Pulando essa parte.")
            else:
                lista_ancoras = [a for a in args.ancoras.split(",") if a.strip()]
                agrupado = agrupar_por_ancora(resultado, lista_ancoras)
                if not agrupado.empty:
                    agrupado.to_excel(writer, sheet_name="por_ancora", index=False)
                    print(agrupado.to_string(index=False))

    print(f"\n[ok] salvo em: {args.saida}")


if __name__ == "__main__":
    main()