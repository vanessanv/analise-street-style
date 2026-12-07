"""
Concatena as planilhas de coleta (uma por dia de street style), normaliza os campos brutos
usando a whitelist, e calcula o trend_score por atributo (peça, cor, textura).

trend_score(atributo) = nº de looks distintos com o atributo
                         / nº total de looks documentados no evento

Cada aparição de pessoa numa foto é tratada como um look independente (mesmo que seja a
mesma pessoa em dias diferentes) — a métrica mede prevalência entre looks, não entre
indivíduos únicos.

USO:
    python consolidar_dados.py --pasta ../dados_processados/coleta_bruta --whitelist ../docs/streetstyle_template_por_sessao.xlsx --saida ../dados_processados/analise/resultado_final.xlsx

Espera que cada arquivo .xlsx dentro de --pasta siga o modelo
"streetstyle_template_por_sessao.xlsx" (aba "dados", mesmas colunas).
"""

import argparse
import glob
import os
import re
import sys
import unicodedata

import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

COLUNAS_ATRIBUTO = {
    "peca": ("peca_bruto", "peca_normalizado"),
    "cor": ("cor_traduzida_bruto", "cor_traduzida_normalizado"),
    "textura": ("textura_bruto", "textura_normalizado"),
    "silhueta": ("silhueta_bruto", "silhueta_normalizado"),
}

LINHA_EXEMPLO_OBSERVACAO = "exemplo — apagar antes de coletar dados reais"


def _singularizar_token(token):
    """Simplifica plurais básicos sem depender de bibliotecas extras."""
    if not token:
        return token

    token = token.strip().lower()
    if len(token) <= 3:
        return token

    regras = [
        ("sses", "s"),
        ("oes", "ao"),
        ("aes", "ao"),
        ("eis", "el"),
        ("ais", "al"),
        ("ies", "y"),
        ("es", ""),
    ]

    if token.endswith("is") or token.endswith("us") or token.endswith("ss"):
        return token

    for sufixo, substituicao in regras:
        if token.endswith(sufixo) and len(token) > len(sufixo):
            novo = token[:-len(sufixo)] + substituicao
            if len(novo) >= 2:
                return novo
    return token


def _normalizar_texto(valor):
    """Padroniza strings para comparação: remove acentos, plurais, hífens e caracteres especiais."""
    if pd.isna(valor):
        return ""

    texto = str(valor).strip().lower()
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    texto = texto.replace("-", " ").replace("–", " ").replace("—", " ").replace("_", " ")
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()

    if not texto:
        return texto

    tokens = [_singularizar_token(token) for token in texto.split()]
    return " ".join(tokens)


def carregar_sessoes(pasta):
    """Lê a aba 'dados' de cada .xlsx da pasta e concatena tudo num DataFrame só."""
    arquivos = sorted(glob.glob(os.path.join(pasta, "*.xlsx")))
    if not arquivos:
        sys.exit(f"Nenhum .xlsx encontrado em: {pasta}")

    dfs = []
    for caminho in arquivos:
        try:
            df = pd.read_excel(caminho, sheet_name="dados")
        except ValueError:
            print(f"[aviso] '{os.path.basename(caminho)}' não tem aba 'dados' — pulando.")
            continue
        df = df[df["observacoes"] != LINHA_EXEMPLO_OBSERVACAO]  # descarta a linha de exemplo, se sobrou
        df["arquivo_origem_planilha"] = os.path.basename(caminho)
        dfs.append(df)

    base = pd.concat(dfs, ignore_index=True)
    base = gerar_pessoa_id_automatico(base)
    print(f"[ok] {len(arquivos)} planilha(s) lida(s), {len(base)} linhas concatenadas, "
          f"{base['pessoa_id'].nunique()} pessoas distintas.")
    return base


def gerar_pessoa_id_automatico(base):
    """Preenche pessoa_id como dia{X}_foto{NNN}_p{Y}. Cada aparição é tratada como um look
    independente por padrão — mesmo que seja a mesma pessoa em dias diferentes — porque a
    métrica aqui mede % de LOOKS documentados com um atributo, não % de indivíduos únicos.
    Se algum dia você quiser a versão por indivíduo, aí sim precisaria reidentificar manualmente."""

    def montar_id(row):
        if pd.notna(row.get("pessoa_id")) and str(row["pessoa_id"]).strip():
            return str(row["pessoa_id"]).strip()
        dia = int(row["dia_evento"])
        foto = int(row["numero_foto"])
        indice = str(row["indice_pessoa_na_foto"]).strip()
        return f"dia{dia}_foto{foto:03d}_p{indice}"

    faltantes = base["pessoa_id"].isna().sum() if "pessoa_id" in base.columns else len(base)
    if faltantes:
        print(f"[info] {faltantes} linha(s) sem pessoa_id preenchido — gerando automaticamente "
              f"a partir de dia_evento + numero_foto + indice_pessoa_na_foto.")
    base["pessoa_id"] = base.apply(montar_id, axis=1)
    return base


def carregar_whitelist(caminho_whitelist):
    """Lê a aba 'whitelist_referencia' e devolve um dict por campo: {chave_limpa: valor_limpo}."""
    df = pd.read_excel(caminho_whitelist, sheet_name="whitelist_referencia", header=3)
    df.columns = ["campo", "valor_bruto", "valor_normalizado"]
    df = df.dropna(subset=["campo", "valor_bruto", "valor_normalizado"])

    whitelist = {}
    for campo, grupo in df.groupby("campo"):
        mapeamento = {}
        for bruto, normalizado in zip(grupo["valor_bruto"], grupo["valor_normalizado"]):
            chave = _normalizar_texto(bruto)
            if not chave:
                continue
            mapeamento[chave] = _normalizar_texto(normalizado)
        whitelist[str(campo).strip().lower()] = mapeamento
    return whitelist


def normalizar(base, whitelist):
    """Preenche as colunas *_normalizado vazias usando a whitelist. O que não bate na whitelist
    usa o valor bruto já limpo, para revisão depois — nunca vira NaN silencioso."""
    mapa_campo_whitelist = {"peca": "peca", "cor": "cor", "textura": "textura", "silhueta": "silhueta"}

    for atributo, (col_bruto, col_normalizado) in COLUNAS_ATRIBUTO.items():
        dicionario = whitelist.get(mapa_campo_whitelist[atributo], {})

        def aplicar(row, col_bruto=col_bruto, col_normalizado=col_normalizado, dicionario=dicionario):
            valor_existente = row.get(col_normalizado)
            if pd.notna(valor_existente) and str(valor_existente).strip():
                return _normalizar_texto(valor_existente)

            bruto = row.get(col_bruto)
            if pd.isna(bruto) or str(bruto).strip().upper() == "NAO_IDENTIFICADO":
                return "NAO_IDENTIFICADO"

            chave = _normalizar_texto(bruto)
            if chave in dicionario:
                return dicionario[chave]

            return _normalizar_texto(bruto)

        base[col_normalizado] = base.apply(aplicar, axis=1)

    return base


def calcular_trend_score(base):
    """Gera uma tabela: atributo | tipo | n_pessoas_distintas | n_total_pessoas | trend_score."""
    total_pessoas = base["pessoa_id"].nunique()
    linhas = []

    for tipo, (_, col_normalizado) in COLUNAS_ATRIBUTO.items():
        subset = base[base[col_normalizado] != "NAO_IDENTIFICADO"]
        contagem = subset.groupby(col_normalizado)["pessoa_id"].nunique()
        for valor, n_pessoas in contagem.items():
            linhas.append({
                "atributo": valor,
                "tipo": tipo,
                "n_pessoas_distintas": n_pessoas,
                "n_total_pessoas": total_pessoas,
                "trend_score": round(n_pessoas / total_pessoas, 4),
            })

    # trend_1/2/3 são tags de LOOK, não de peça — várias linhas (peças) do mesmo pessoa_id
    # podem repetir o mesmo valor. Por isso deduplicamos por (pessoa_id, valor) antes de contar,
    # senão um look com 3 peças infla a contagem 3x pro mesmo trend.
    colunas_trend = [c for c in ["trend_1", "trend_2", "trend_3"] if c in base.columns]
    if colunas_trend:
        pares = []
        for col in colunas_trend:
            sub = base[["pessoa_id", col]].dropna()
            sub = sub[sub[col].astype(str).str.strip() != ""]
            sub.columns = ["pessoa_id", "valor"]
            pares.append(sub)
        trends_long = pd.concat(pares, ignore_index=True).drop_duplicates(subset=["pessoa_id", "valor"])
        contagem_trend = trends_long.groupby("valor")["pessoa_id"].nunique()
        for valor, n_pessoas in contagem_trend.items():
            linhas.append({
                "atributo": valor,
                "tipo": "trend",
                "n_pessoas_distintas": n_pessoas,
                "n_total_pessoas": total_pessoas,
                "trend_score": round(n_pessoas / total_pessoas, 4),
            })

    resultado = pd.DataFrame(linhas).sort_values(
        ["tipo", "trend_score"], ascending=[True, False]
    ).reset_index(drop=True)
    return resultado


def salvar_resultado(base, trend_score, caminho_saida):
    with pd.ExcelWriter(caminho_saida, engine="openpyxl") as writer:
        base.to_excel(writer, sheet_name="dados_consolidados", index=False)
        trend_score.to_excel(writer, sheet_name="trend_score", index=False)

    # formatação leve pra ficar apresentável
    from openpyxl import load_workbook
    wb = load_workbook(caminho_saida)
    header_fill = PatternFill(start_color="1F2933", end_color="1F2933", fill_type="solid")
    header_font = Font(name="Arial", bold=True, color="FFFFFF", size=10)

    for nome_aba in ["dados_consolidados", "trend_score"]:
        ws = wb[nome_aba]
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for col_cells in ws.columns:
            largura = max(len(str(c.value)) if c.value is not None else 0 for c in col_cells)
            ws.column_dimensions[get_column_letter(col_cells[0].column)].width = min(largura + 3, 40)
        ws.freeze_panes = "A2"

    wb["trend_score"].auto_filter.ref = wb["trend_score"].dimensions
    wb.save(caminho_saida)
    print(f"[ok] resultado salvo em: {caminho_saida}")


def main():
    parser = argparse.ArgumentParser(description="Concatena sessões de street style e calcula trend_score.")
    parser.add_argument("--pasta", required=True, help="pasta com as planilhas por sessão (.xlsx)")
    parser.add_argument("--whitelist", required=True, help="arquivo .xlsx com a aba whitelist_referencia")
    parser.add_argument("--saida", default="resultado_final.xlsx", help="caminho do arquivo de saída")
    args = parser.parse_args()

    base = carregar_sessoes(args.pasta)
    whitelist = carregar_whitelist(args.whitelist)
    base = normalizar(base, whitelist)
    trend_score = calcular_trend_score(base)
    salvar_resultado(base, trend_score, args.saida)


if __name__ == "__main__":
    main()