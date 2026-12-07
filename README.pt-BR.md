# CPHFW Street Style — Pipeline de Dados de Tendência

Pipeline de dados que transforma fotos de street style da Copenhagen Fashion Week
(CPHFW) em números de tendência: qual peça, cor, textura e silhueta aparece em
quantos looks, o que costuma aparecer junto, e como a paleta evolui dia a dia.

Documentação completa em inglês: [README.md](README.md).

## Estrutura do projeto

```
coleta/              chama o modelo de visão sobre as fotos e salva uma planilha
                      por dia do evento
limpeza/              consolida as planilhas por dia numa base só, normaliza texto
                      (acento, plural, grafia) contra uma whitelist, e diagnostica
                      linhas que a IA não conseguiu identificar
analise/              trend score, paleta de cor, co-ocorrência (lift), evolução por
                      dia, segmentação por cluster, gráficos
dados_processados/    só saída agregada — contagens, percentuais, planilhas,
                      gráficos. Nenhuma foto. É isso que vai pro git.
notebooks/            notebook exploratório sobre dados_processados/
docs/                 o template de coleta (streetstyle_template_por_sessao.xlsx),
                      com a whitelist de vocabulário fechado
tests/                checagens pytest que formalizam as regras abaixo
run_pipeline.py       comando único que roda limpeza + análise do início ao fim
```

Fotos brutas (`cphfw/`) nunca são commitadas — ver "Dados e privacidade" abaixo.

## Correções de qualidade que essa pipeline garante

Foram erros reais encontrados e corrigidos em rodadas anteriores. Agora são código,
não conhecimento tribal — `tests/test_validacao.py` checa as três:

1. **Vocabulário fechado.** `coleta/coletar_dados.py` só aceita valores de `CAMADA`
   e `POSICAO` de uma lista fixa — uma linha em que o modelo ecoou o prompt ou vazou
   raciocínio em vez de responder é descartada, não gravada como lixo.
2. **Normalização de grafia.** `limpeza/consolidar_dados.py` remove acento,
   maiúscula, hífen e plural simples antes de bater contra a whitelist, então
   "Off-White", "off white" e "OFF_WHITE" colapsam no mesmo valor.
3. **Acessórios fora da paleta de roupas.** Bolsa, calçado e acessório têm paleta de
   cor/material própria (metal, couro, pedraria) que enviesa os números de "roupas"
   se entrar no cálculo. `analise/calcular_paleta_cor.py` expõe isso como
   `filtrar_apenas_roupas()` / `--apenas-roupas`, e
   `analise/etapa_4_2_analise_dados.py` aplica isso antes de todo relatório de roupas.

## Configuração

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Copie `.env.example` para `.env` e preencha com sua chave real:

```
OPENROUTER_API_KEY=sua_chave_aqui
```

Gere uma chave grátis em https://openrouter.ai/keys (não precisa cartão pros
modelos `:free`). **Nunca faça commit do `.env`** — já está no `.gitignore`.

## Rodando a pipeline

**Coleta** (precisa das fotos do evento em `cphfw/dia 1/`, `cphfw/dia 2/` etc. e
chama uma API externa com limite de taxa — por isso fica fora do comando único):

```
cd coleta
python processar_todos_os_dias.py --base ../cphfw
```

**Limpeza + análise**, a partir dos dados já coletados em
`dados_processados/coleta_bruta/` — o comando único reprodutível:

```
python run_pipeline.py
```

Isso roda consolidação + normalização, a paleta de cor geral, o relatório só de
roupas e a segmentação por cluster, salvando tudo em `dados_processados/analise/`.
Co-ocorrência, evolução por dia e gráficos dependem de um par de atributos ou de uma
escolha editorial, então ficam listados como comandos de acompanhamento no final da
rodada em vez de entrar automaticamente — veja o `--help` de cada script em `analise/`.

## Testes

```
pip install -r requirements.txt
pytest
```

## Dados e privacidade

- Nenhuma chave de API mora no código — os dois scripts leem `OPENROUTER_API_KEY`
  do ambiente via `.env` (ver Configuração).
- Fotos brutas (`cphfw/`) e tudo em `_archive/` são excluídos pelo `.gitignore` e
  nunca são commitados. Só planilhas e gráficos agregados em `dados_processados/`
  são publicados.
