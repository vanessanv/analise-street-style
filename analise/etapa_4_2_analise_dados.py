import pandas as pd

# 1. Carrega o arquivo Excel atualizado (saída de ../limpeza/consolidar_dados.py)
arquivo_entrada = "../dados_processados/analise/resultado_final.xlsx"

try:
    df = pd.read_excel(arquivo_entrada, sheet_name="dados_consolidados")
    print(f"Base de dados '{arquivo_entrada}' carregada com sucesso!")
except FileNotFoundError:
    print(f"Erro: O arquivo {arquivo_entrada} não foi encontrado. Rode consolidar_dados.py primeiro.")
    exit()

# Esse relatório é a versão "roupas" (sem acessório/bolsa/calçado) — bolsa, calçado e
# acessório têm paleta de cor/material própria (metal, couro, pedraria) que, incluída
# aqui, enviesa a leitura de cor das peças de vestuário (ver mesma regra em
# ../analise/calcular_paleta_cor.py::filtrar_apenas_roupas).
POSICOES_FORA_DE_ROUPAS = {"bolsa", "calçado", "acessório"}
if "posicao_peca" in df.columns:
    df = df[~df["posicao_peca"].astype(str).str.lower().str.strip().isin(POSICOES_FORA_DE_ROUPAS)]

# Padroniza apenas o conteúdo das colunas de texto para maiúsculas (mantém os nomes das colunas originais)
colunas_texto = [
    'peca_normalizado', 'cor_traduzida_normalizado', 
    'textura_normalizado', 'posicao_peca', 'arquivo_origem'
]
for col in colunas_texto:
    if col in df.columns:
        df[col] = df[col].astype(str).str.upper()

# 2. Agrupamento utilizando os nomes exatos das colunas originais
df_pecas_encontradas = df.groupby([
    'peca_normalizado', 
    'cor_traduzida_normalizado', 
    'textura_normalizado', 
    'posicao_peca'
]).size().reset_index(name='Total_Looks_Peca')

# 3. Preparação das Tabelas Resumo para as Abas do Excel
totais_categoria = df_pecas_encontradas['posicao_peca'].value_counts().reset_index()
totais_categoria.columns = ['posicao_peca', 'Total_Encontrado']

totais_tipo_peca = df_pecas_encontradas.groupby('peca_normalizado')['Total_Looks_Peca'].sum().reset_index()
totais_tipo_peca.columns = ['peca_normalizado', 'Total_Encontrado']

totais_cores = df_pecas_encontradas.groupby('cor_traduzida_normalizado')['Total_Looks_Peca'].sum().reset_index() 
totais_cores.columns = ['cor_traduzida_normalizado', 'Total_Encontrado']

totais_texturas = df_pecas_encontradas.groupby('textura_normalizado')['Total_Looks_Peca'].sum().reset_index()
totais_texturas.columns = ['textura_normalizado', 'Total_Encontrado']

totais_peca_texturas = df_pecas_encontradas.groupby(['peca_normalizado', 'textura_normalizado'])['Total_Looks_Peca'].sum().reset_index()
totais_peca_texturas.columns = ['peca_normalizado', 'textura_normalizado', 'Total_Encontrado']

totais_peca_cor = df_pecas_encontradas.groupby(['peca_normalizado', 'cor_traduzida_normalizado'])['Total_Looks_Peca'].sum().reset_index()
totais_peca_cor.columns = ['peca_normalizado', 'cor_traduzida_normalizado', 'Total_Encontrado']

totais_texturas_cor = df_pecas_encontradas.groupby(['textura_normalizado', 'cor_traduzida_normalizado'])['Total_Looks_Peca'].sum().reset_index()
totais_texturas_cor.columns = ['textura_normalizado', 'cor_traduzida_normalizado', 'Total_Encontrado']

# Frequência de cada tipo de peça específica
frequencia_pecas = df_pecas_encontradas

# Cores cruzadas por categoria
cores_por_categoria = df_pecas_encontradas.groupby(['posicao_peca', 'cor_traduzida_normalizado']).size().reset_index(name='Quantidade')

# Mapeamento de looks com 3 peças ou mais
contagem_por_look = df.groupby('arquivo_origem').size().reset_index(name='Total_Pecas_No_Look')
looks_complexos = contagem_por_look[contagem_por_look['Total_Pecas_No_Look'] >= 3]

# Combinação de cores por look
df_combinacoes = df.groupby(['arquivo_origem'])['cor_traduzida_normalizado'].apply(list).reset_index()
df_combinacoes.rename(columns={'cor_traduzida_normalizado': 'combinacao_cores'}, inplace=True)

# Combinação de peças por look
df_combinacoes_pecas = df.groupby(['arquivo_origem'])['peca_normalizado'].apply(list).reset_index()
df_combinacoes_pecas.rename(columns={'peca_normalizado': 'combinacao_pecas_look'}, inplace=True)

# --------------------------------------------------------------------
# Análise de looks MONOCROMÁTICOS
# --------------------------------------------------------------------
def classificar_monocromia(lista_cores):
    n_total = len(lista_cores)
    n_unicas = len(set(lista_cores))
    monocromatico = n_unicas == 1
    repeticao_parcial = (n_total > n_unicas) and not monocromatico
    return pd.Series({
        'n_pecas': n_total,
        'n_cores_unicas': n_unicas,
        'Monocromatico': monocromatico,
        'Repeticao_Parcial': repeticao_parcial,
        'Cor_Unica': lista_cores[0] if monocromatico else None,
    })

df_monocromatico = df_combinacoes.join(
    df_combinacoes['combinacao_cores'].apply(classificar_monocromia)
)

total_looks_avaliados = len(df_monocromatico)
qtd_monocromaticos = int(df_monocromatico['Monocromatico'].sum())
qtd_repeticao_parcial = int(df_monocromatico['Repeticao_Parcial'].sum())
pct_monocromatico = round(qtd_monocromaticos / total_looks_avaliados * 100, 1) if total_looks_avaliados else 0

resumo_monocromatico = pd.DataFrame([{
    'Total_Looks_Avaliados': total_looks_avaliados,
    'Looks_Monocromaticos': qtd_monocromaticos,
    'Pct_Monocromatico': pct_monocromatico,
    'Looks_Repeticao_Parcial': qtd_repeticao_parcial,
}])

cores_mais_comuns_monocromatico = (
    df_monocromatico[df_monocromatico['Monocromatico']]['Cor_Unica']
    .value_counts()
    .reset_index()
)
cores_mais_comuns_monocromatico.columns = ['Cor', 'Quantidade_Looks_Monocromaticos']

print(f"\n{qtd_monocromaticos} de {total_looks_avaliados} looks são monocromáticos ({pct_monocromatico}%)")
print(f"{qtd_repeticao_parcial} looks têm repetição parcial de cor")

# 4. Exportação para Excel com Múltiplas Abas
output_excel = "../dados_processados/analise/roupas/Relatorio_Analise_DataDriven_Fashion_Atualizado.xlsx"

with pd.ExcelWriter(output_excel, engine='openpyxl') as writer:
    totais_categoria.to_excel(writer, sheet_name='Totais_por_Categoria', index=False)
    totais_cores.to_excel(writer, sheet_name='cores', index=False)
    totais_tipo_peca.to_excel(writer, sheet_name='Totais_por_Tipo_Peca', index=False)
    totais_peca_texturas.to_excel(writer, sheet_name='textura_peca', index=False)
    totais_peca_cor.to_excel(writer, sheet_name='Cores_por_peca', index=False)
    totais_texturas_cor.to_excel(writer, sheet_name='Cores_por_textura', index=False)
    totais_texturas.to_excel(writer, sheet_name='Texturas_por_peca', index=False)

    frequencia_pecas.to_excel(writer, sheet_name='Frequencia_por_Peca', index=False)
    cores_por_categoria.to_excel(writer, sheet_name='Cores_por_Categoria', index=False)
    looks_complexos.to_excel(writer, sheet_name='Looks_3_ou_Mais_Pecas', index=False)

    df_combinacoes.to_excel(writer, sheet_name='Paleta_Cores_Look', index=False)
    df_combinacoes['combinacao_cores'].astype(str).value_counts().reset_index(name='Quantidade').to_excel(writer, sheet_name='Cores_combo_mais_repetidas', index=False)

    df_combinacoes_pecas.to_excel(writer, sheet_name='Combinacao_Pecas_Look', index=False)
    df_combinacoes_pecas['combinacao_pecas_look'].astype(str).value_counts().reset_index(name='Quantidade').to_excel(writer, sheet_name='Combinacao_Pecas_mais_repetida', index=False)

    df_monocromatico.to_excel(writer, sheet_name='Looks_Monocromaticos', index=False)
    resumo_monocromatico.to_excel(writer, sheet_name='Resumo_Monocromatico', index=False)
    cores_mais_comuns_monocromatico.to_excel(writer, sheet_name='Cores_no_Monocromatico', index=False)

print(f"\nRelatório analítico completo salvo com sucesso em: {output_excel}")