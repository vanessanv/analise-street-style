"""
Roda a análise de IA sobre as fotos de street style de um dia do evento e salva os
resultados numa planilha no formato do "streetstyle_template_por_sessao.xlsx".

USO:
    1. Crie um arquivo .env na mesma pasta deste script com:
           OPENROUTER_API_KEY=sua_chave_aqui
       (gere em https://openrouter.ai/keys — não precisa cartão pra modelos :free)
    2. python coletar_dados.py --pasta ./dia1_fotos --dia 1 --saida ./sessao_dia1.xlsx

Lê TODAS as imagens da pasta (.jpg, .jpeg, .png, .webp), em qualquer nome de arquivo —
o número da foto vem da ordem de leitura, não do nome. O dia do evento vem sempre do
argumento --dia, não do nome do arquivo nem da pasta.

Toda imagem lida fica registrada na planilha de saída, mesmo que a análise falhe ou não
identifique nenhuma peça — assim nenhum arquivo "some" silenciosamente do resultado.
"""

import argparse
import base64
import glob
import io
import os
import sys
import time

import pandas as pd
from dotenv import load_dotenv
from PIL import Image
from openai import OpenAI, APIError, RateLimitError

from quota_logger import registrar_cota_detectada

load_dotenv()  # lê o arquivo .env da pasta atual, se existir, e popula os.environ

PROMPT_SISTEMA = """Analise este print de street style com foco em curadoria de moda avançada, styling, análise
de tendências nórdicas e CPHFW.

Primeiro, identifique quantas pessoas distintas com looks completos e visíveis aparecem na
imagem, apenas as que aparecem em primeiro plano (ignore pessoas ao fundo, pessoas desfocadas, pessoas parcialmente cortadas, borradas, ou sem look visível o
suficiente pra analisar).

Para cada pessoa identificada, numere sequencialmente começando em 1 e retorne um bloco no
formato abaixo. O look pode conter sobreposições complexas (ex: saia sobre calça, vestido
sobre camisa, casacos em camadas) — identifique CADA UMA das peças visíveis dessa pessoa,
separando-as claramente por camada (da peça base/interna até a mais externa).

PESSOA_[número]
CAMADA: [interna, intermediária ou externa. Se não for possível identificar com confiança,
retorne CAMADA: não_identificado] | POSICAO: [parte de cima, parte de baixo, peça única, bolsa,
acessório ou calçado. Se não for possível identificar com confiança, retorne
POSICAO: não_identificado] | PECA: [nome comercial da peça no singular. Se não for possível
identificar com confiança, retorne PECA: não_identificado — nunca chute uma categoria
genérica só para preencher o campo.

Exemplos por categoria — use o mesmo nível de detalhe em TODAS as categorias, não só na
que tiver exemplo mais óbvio:
  - roupa: mini-saia, saia longa, saia midi, calça, vestido curto, vestido longo, vestido midi, casaco, regata, bandana, meia sem dedos, meia-calça, bermuda
  - calçado: sandália tira kitten heel, tênis chunky, bota over the knee, mule, scarpin, peep toe, chinelo, sapato oxford, sapato derby, loafer, mocassim, coturno,
    sapatilha,papete, tênis plataforma, bota de cano curto, bota de cano médio, bota de cano longo, bota tratorada, bota western, bota Chelsea, sandália birken, fisherman, 
    tamanco, clog, loafers, slip on, dockside
  - bolsa: bolsa tote, bolsa shoulder bag, bolsa
    baguete, bolsa bucket, clutch, mini bolsa, pochete, necessaire, bolsa saco, bolsa
    estruturada tipo pasta, bolsa hobo, bolsa saddle, bolsa box, bolsa tiracolo pequena, bolsa tiracolo média, bolsa tiracolo grande 
  - acessório: chapéu pillbox, broche, maxi cinto, cinto, lenço, óculos de sol oversized,
    luva, colar statement, pulseira, anel, brincos, gargantilha, tiara, bandana, faixa de cabelo, presilha de cabelo, óculos de grau, óculos de sol redondo, óculos de sol quadrado

Se o item for claramente uma bolsa mas o subtipo específico não estiver visível com
confiança (ex: alça cortada pela borda da foto, ângulo não mostra o corpo da bolsa),
retorne PECA: bolsa — nao_identificado (subtipo), em vez de só "nao_identificado" puro.
Isso preserva a informação de que É uma bolsa mesmo sem o subtipo.
 
Atenção especial pra não confundir bolsa de ombro com bolsa a tiracolo/crossbody — são
visualmente diferentes e a distinção importa pra análise, não é só nomenclatura:
  - bolsa de ombro (shoulder bag): alça CURTA, a bolsa fica apoiada no ombro ou pendurada
    logo abaixo da axila, próxima ao corpo na altura do quadril/cintura, do MESMO lado
    onde a alça está no ombro.
  - bolsa a tiracolo/crossbody: alça LONGA, atravessa o tronco na diagonal (de um ombro
    até o quadril do lado OPOSTO) — a bolsa fica do lado contrário ao ombro onde a alça
    começa.
  Critério prático: se a alça cruza o peito/costas na diagonal terminando do lado oposto,
  é tiracolo/crossbody; se a alça fica só num ombro, sem cruzar o corpo, e a bolsa pende
  do mesmo lado, é bolsa de ombro. Faça sua melhor estimativa com base na direção
  predominante da alça visível — só use "bolsa — nao_identificado (subtipo)" se a alça
  estiver de fato fora de quadro ou completamente encoberta, não só porque o ângulo torna
  a interpretação um pouco menos óbvia. Essa regra de dúvida vale APENAS pra essa distinção
  específica entre ombro e tiracolo — não amplie esse padrão de cautela pros outros
  subtipos de bolsa (tote, hobo, bucket, baguete etc.), que devem seguir normalmente a
  regra geral já dada acima.]  |
COR: [código hexadecimal exato da cor principal, ex: #ffffff] | COR_TRADUZIDA: [nome
comercial da cor em português, ex: off-white, verde militar, azul petróleo, bordô. Se não
for possível identificar com confiança, retorne COR_TRADUZIDA: não_identificado] |
TEXTURA: [nome comercial da textura, estampa ou material da peça. Se não for possível
identificar com confiança, retorne TEXTURA: não_identificado.

Exemplos por categoria — use o mesmo nível de detalhe em TODAS as categorias, não só na
que tiver exemplo mais óbvio (essa distinção importa especialmente pra calçado e
acessório, que têm materiais bem diferentes de tecido de roupa):
  - roupa: renda, liso, tricô, tule, matelassê, alfaiataria, jelly, veludo, tweed, cetim,
    malha, moletom, jeans, transparência, drapejado, crochê, camuflado
  - calçado: couro, couro envernizado/verniz, camurça, borracha, lona, tecido, jelly/PVC
    transparente, couro trançado
  - bolsa: couro, couro envernizado/verniz, camurça, couro sintético, palha/rafia, lona,
    matelassê, metal (estrutura ou fecho), tecido
  - acessório: metal, resina, madeira, strass/pedraria, plástico, pérola, vidro, couro,
    tecido, esmalte] | SILHUETA_OU_FORMATO: [o critério depende do
valor de POSICAO deste mesmo item — nunca misture os dois vocabulários:

  - se POSICAO for "parte de cima", "parte de baixo" ou "peça única", escolha exatamente
    uma opção da lista SILHUETA abaixo:
    oversized, ajustada/slim, reta/regular, ampla/wide-leg, cropped, longa/midi/maxi,
    assimétrica, estruturada, fluida/solta

  - se POSICAO for "calçado", escolha exatamente uma opção da lista FORMATO_CALCADO:
    plataforma, salto agulha, salto bloco, salto kitten, sem salto/flat, chunky/tratorado,
    cano curto, cano longo/over the knee, bico fino, bico quadrado, bico redondo
 
    Atenção: "sem salto/flat" e "chunky/tratorado" NÃO são a mesma coisa, mas fica fácil
    confundir porque os dois descrevem calçado sem salto elevado. O critério é a sola:
      - sem salto/flat: sola fina ou de espessura normal, sem destaque visual, silhueta
        discreta (ex: tênis clássico de skate, tênis de corrida fino, sapatilha).
      - chunky/tratorado: sola VISIVELMENTE grossa, exagerada, com relevo pronunciado —
        o volume da sola é uma característica que salta aos olhos na foto, não sutil.
    Regra prática: nem todo tênis é chunky. Um tênis com sola normal/fina é "sem
    salto/flat"; só marque "chunky/tratorado" quando a sola grossa for um traço visual
    óbvio da peça, não a opção padrão pra qualquer tênis.

  - se POSICAO for "bolsa" escolha exatamente uma
    opção da lista FORMATO_BOLSA:
    estruturada, fluida/desconstruída, mini, oversized, compacta/média

  - se POSICAO for "acessório" e a peça NÃO for bolsa (chapéu, cinto, joia, óculos etc.),
    retorne SILHUETA_OU_FORMATO: não_aplicável

  Em qualquer um dos casos, se a categoria certa se aplica mas não dá pra identificar com
  confiança qual opção específica, retorne SILHUETA_OU_FORMATO: não_identificado — reserve
  não_aplicável só para quando a categoria (silhueta/formato) genuinamente não existe para
  aquele tipo de peça, e não_identificado para quando existe mas não dá pra ver.]

Regras críticas:
1. Se houver sobreposição, liste as peças em linhas separadas dentro do mesmo bloco
PESSOA_[número], indicando suas respectivas camadas.
2. Repita o bloco PESSOA_[número] inteiro para cada nova pessoa identificada na foto.
3. Nunca chute categorias genéricas. Cada campo tem seu próprio fallback de incerteza —
use sempre o nome do campo específico, nunca um fallback genérico solto.
4. não_aplicável e não_identificado NÃO são intercambiáveis (ver regra de
SILHUETA_OU_FORMATO acima) — cada um significa uma coisa diferente para quem for
analisar os dados depois.
5. Mantenha a padronização exata dos termos para facilitar a extração posterior via script.
6. Escreva todas as respostas em minúsculas e no singular, sem pluralizações ou variações
de gênero — inclusive nos valores de cor, textura, formato e silhueta.
7. Responda APENAS com os blocos PESSOA_[número] já preenchidos, no formato exato acima.
Não inclua raciocínio, explicação, comentário sobre o próprio prompt, nem repita o texto
das instruções (como "se não for possível identificar com confiança, retorne...") dentro
de um valor de campo — nesse caso, o campo deve conter só o valor final (ex: PECA:
não_identificado), nunca a frase de instrução inteira. Não escreva nada em inglês; toda a
resposta deve ser em português."""

PAUSA_ENTRE_CHAMADAS_SEGUNDOS = 7.0  # ~8-9 chamadas/min, com folga sob o limite de 10-15 RPM do free tier
MAX_TENTATIVAS = 3
EXTENSOES_IMAGEM = (".jpg", ".jpeg", ".png", ".webp")

# Lista curada — só modelos já checados manualmente numa amostra e confirmados capazes de
# seguir o formato PESSOA_N. NÃO usar o router automático 'openrouter/free' em produção:
# ele sorteia entre qualquer modelo grátis do pool, incluindo classificadores de moderação
# de conteúdo (sempre respondem vazio) e modelos de raciocínio que vazam o "pensamento
# em voz alta" pro campo de resposta em vez de preencher o formato (ver armadilha #10 no
# SKILL.md). Ordem = prioridade de tentativa; se o primeiro falhar/vier inválido, tenta
# o próximo, sem repetir o mesmo modelo problemático.
MODELOS_FALLBACK = [
    "minimax/minimax-m3:free",
    "dots-studio/dots-3-note-preview:free",
]

# Vocabulário fechado por campo — usado pra REJEITAR linhas que não vieram no formato
# esperado (texto de raciocínio vazado, instrução ecoada, placeholder tipo "[número]"),
# em vez de gravar lixo no dataset só porque "PECA:" apareceu em algum lugar da linha.
CAMADA_VALIDAS = {"interna", "intermediária", "externa", "não_identificado"}
POSICAO_VALIDAS = {
    "parte de cima", "parte de baixo", "peça única", "bolsa", "acessório", "calçado",
    "não_identificado",
}


def montar_client():
    chave = os.environ.get("OPENROUTER_API_KEY")
    if not chave:
        sys.exit("Faltou definir OPENROUTER_API_KEY — confira se o arquivo .env existe nesta pasta "
                  "e tem a linha OPENROUTER_API_KEY=sua_chave_aqui (gere em https://openrouter.ai/keys).")
    return OpenAI(base_url="https://openrouter.ai/api/v1", api_key=chave)


def _imagem_para_data_url(imagem):
    """Converte um objeto PIL.Image em data URL base64 — formato que a API OpenAI-compatible
    espera dentro de content (o SDK do Gemini aceitava o objeto Image direto, esse não)."""
    buffer = io.BytesIO()
    formato = imagem.format if imagem.format else "JPEG"
    # normaliza pra JPEG se vier em modo não suportado por esse formato (ex: PNG com alpha)
    if formato == "JPEG" and imagem.mode in ("RGBA", "P"):
        imagem = imagem.convert("RGB")
    imagem.save(buffer, format=formato)
    b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
    mime = f"image/{formato.lower()}"
    return f"data:{mime};base64,{b64}"


def chamar_ia_com_retry(client, imagem, arquivo, modelos=MODELOS_FALLBACK):
    """Tenta cada modelo da lista curada em ordem — se um vier com erro de rede/cota OU
    resposta claramente inválida (ver resposta_parece_valida), passa pro próximo em vez de
    insistir no mesmo modelo problemático. Isso substitui o uso do router automático
    'openrouter/free', que sorteava modelos inadequados pra essa tarefa (ver armadilha #10).

    Devolve (texto, modelo_real) — modelo_real é o modelo que de fato respondeu com sucesso.
    Se todos os modelos da lista falharem, devolve (None, None).
    """
    data_url = _imagem_para_data_url(imagem)

    for modelo in modelos:
        for tentativa in range(1, MAX_TENTATIVAS + 1):
            try:
                resposta = client.chat.completions.create(
                    model=modelo,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": PROMPT_SISTEMA},
                                {"type": "image_url", "image_url": {"url": data_url}},
                            ],
                        }
                    ],
                )

                # a OpenRouter às vezes devolve HTTP 200 com o corpo vindo de um erro do
                # provedor por trás (ex: provider caiu no meio da chamada) — nesse caso
                # 'choices' vem None/vazio em vez de levantar uma exceção. Sem essa checagem,
                # resposta.choices[0] estoura TypeError e derruba o script inteiro.
                erro_embutido = getattr(resposta, "error", None)
                if erro_embutido or not getattr(resposta, "choices", None):
                    print(f"[aviso] {modelo} devolveu resposta sem 'choices' em '{arquivo}' "
                          f"(tentativa {tentativa}/{MAX_TENTATIVAS})"
                          + (f": {erro_embutido}" if erro_embutido else " — corpo vazio/malformado."))
                    time.sleep(PAUSA_ENTRE_CHAMADAS_SEGUNDOS)
                    continue

                texto = resposta.choices[0].message.content
                modelo_real = getattr(resposta, "model", modelo) or modelo

                if not texto or not texto.strip():
                    print(f"[aviso] resposta vazia de {modelo} em '{arquivo}' "
                          f"(tentativa {tentativa}/{MAX_TENTATIVAS})")
                    time.sleep(PAUSA_ENTRE_CHAMADAS_SEGUNDOS)
                    continue

                if not resposta_parece_valida(texto):
                    # o modelo respondeu, mas o conteúdo é claramente lixo (raciocínio
                    # vazado, instrução ecoada, placeholder não preenchido) — não adianta
                    # insistir nesse mesmo modelo pra essa foto, pula direto pro próximo
                    print(f"[aviso] resposta de {modelo} em '{arquivo}' não parece seguir o "
                          f"formato esperado (raciocínio vazado ou instrução ecoada) — "
                          f"pulando pro próximo modelo da lista.")
                    break  # sai do loop de tentativas, vai pro próximo modelo

                return texto, modelo_real

            except (RateLimitError, APIError) as erro:
                codigo = getattr(erro, "status_code", None) or getattr(erro, "code", None)

                if codigo in (429, 503):
                    registrar_cota_detectada(erro, modelo)
                    motivo = "rate limit" if codigo == 429 else "modelo sobrecarregado (alta demanda no provedor)"
                    espera = PAUSA_ENTRE_CHAMADAS_SEGUNDOS * (2 ** tentativa)
                    print(f"[aviso] {motivo} em '{arquivo}' com {modelo} (tentativa {tentativa}/{MAX_TENTATIVAS}): {erro}")
                    print(f"[aviso] aguardando {espera:.0f}s antes de tentar de novo...")
                    time.sleep(espera)
                    continue

                if codigo in (401, 403):
                    print(f"[erro] {codigo} em '{arquivo}' com {modelo}: {erro}. "
                          f"Confira a OPENROUTER_API_KEY ou se '{modelo}' ainda está disponível "
                          f"no tier grátis (https://openrouter.ai/models?max_price=0).")
                    break  # não adianta insistir nesse modelo, tenta o próximo

                print(f"[erro] falha em '{arquivo}' com {modelo} (tentativa {tentativa}/{MAX_TENTATIVAS}): {erro}")
                time.sleep(PAUSA_ENTRE_CHAMADAS_SEGUNDOS)

    print(f"[erro] '{arquivo}' falhou em todos os modelos da lista ({', '.join(modelos)}) — pulando.")
    return None, None


def resposta_parece_valida(texto):
    """Filtro rápido pra descartar respostas que claramente vazaram raciocínio interno do
    modelo ou ecoaram o texto de instrução do prompt, em vez de preencher o formato PESSOA_N.
    Não é uma validação completa (isso acontece linha a linha em parsear_resposta_multipessoa)
    — é só um filtro grosseiro pra não desperdiçar uma resposta inteira óbvia como lixo."""
    texto_lower = texto.lower()

    marcadores_de_lixo = (
        "[número]",              # placeholder do prompt ecoado, nunca preenchido de fato
        "it seems",               # raciocínio em inglês vazado
        "we need to",
        "let me",
        "if not possible",        # instrução do prompt ecoada em inglês
        "não for possível identificar com confiança, retorne",  # instrução em português ecoada
    )
    if any(marcador in texto_lower for marcador in marcadores_de_lixo):
        return False

    return True


def parsear_resposta_multipessoa(texto, dia_evento, numero_foto, modelo_real):
    resultados = []
    pessoa_atual = None
    linhas_descartadas = 0

    for linha in texto.strip().split("\n"):
        linha = linha.strip()
        if linha.upper().startswith("PESSOA_"):
            pessoa_atual = linha.split("_", 1)[1].strip().rstrip(":")
            continue
        if pessoa_atual is None or "PECA:" not in linha.upper():
            continue
        try:
            partes = linha.split("|")
            campos = {}
            for parte in partes:
                chave, valor = parte.split(":", 1)
                campos[chave.strip().upper()] = valor.strip().strip("[]")

            camada = campos.get("CAMADA", "não_identificado").strip().lower()
            posicao = campos.get("POSICAO", "não_identificado").strip().lower()
            peca = campos.get("PECA", "não_identificado")

            # valida contra vocabulário fechado — se CAMADA ou POSICAO vierem com algo
            # fora da lista esperada (ex: a instrução do prompt ecoada, um placeholder
            # tipo "[número]", ou uma frase de raciocínio), a linha não é confiável,
            # mesmo que tecnicamente tenha "PECA:" em algum lugar. Descarta em vez de
            # gravar lixo no dataset (ver armadilha #10 no SKILL.md).
            # PECA em si fica de fora dessa checagem porque tem vocabulário aberto (nome
            # comercial de peça) — mas um comprimento absurdo (>80 chars) ou presença de
            # pontuação de frase (". ", "?") é sinal forte de frase solta, não nome de peça.
            peca_parece_frase = len(peca) > 80 or ". " in peca or "?" in peca

            if camada not in CAMADA_VALIDAS or posicao not in POSICAO_VALIDAS or peca_parece_frase:
                linhas_descartadas += 1
                continue

            resultados.append({
                "dia_evento": dia_evento,
                "numero_foto": numero_foto,
                "modelo_ia_usado": modelo_real,
                "indice_pessoa_na_foto": pessoa_atual,
                "camada": camada,
                "posicao_peca": posicao,
                "peca_bruto": peca,
                "cor_hex": campos.get("COR", ""),
                "cor_traduzida_bruto": campos.get("COR_TRADUZIDA", "não_identificado"),
                "textura_bruto": campos.get("TEXTURA", "não_identificado"),
                # o prompt renomeou o campo pra SILHUETA_OU_FORMATO (ver armadilha #9 no
                # SKILL.md) — mantém a coluna de saída como "silhueta_bruto" pra não quebrar
                # o resto do pipeline, mas lê a chave nova que a IA de fato retorna agora
                "silhueta_bruto": campos.get("SILHUETA_OU_FORMATO", "não_identificado"),
            })
        except Exception as erro:
            linhas_descartadas += 1
            print(f"[aviso] linha não parseada em foto {numero_foto}, pessoa {pessoa_atual}: "
                  f"'{linha}' ({erro}) — pulando essa linha, não a foto inteira.")
            continue

    if linhas_descartadas:
        print(f"[aviso] foto {numero_foto} ({modelo_real}): {linhas_descartadas} linha(s) "
              f"descartada(s) por não bater com o vocabulário esperado de CAMADA/POSICAO.")

    return resultados


def processar_pasta(client, pasta, dia_evento):
    """Lê TODAS as imagens da pasta, na ordem alfabética, independente de como foram nomeadas.
    O número da foto vem da ordem de leitura (1, 2, 3...), não do nome do arquivo — então
    funciona com qualquer convenção de nome, ou nenhuma."""
    arquivos = sorted(
        f for f in glob.glob(os.path.join(pasta, "*"))
        if f.lower().endswith(EXTENSOES_IMAGEM)
    )
    if not arquivos:
        sys.exit(f"Nenhuma imagem encontrada em: {pasta} (extensões aceitas: {', '.join(EXTENSOES_IMAGEM)})")

    todas_linhas = []
    nao_processadas = []  # registro dedicado de falhas, pra virar aba separada no final

    for numero_foto, caminho in enumerate(arquivos, start=1):
        nome_arquivo = os.path.basename(caminho)
        print(f"[{numero_foto}/{len(arquivos)}] processando {nome_arquivo}...")

        imagem = Image.open(caminho)
        texto, modelo_real = chamar_ia_com_retry(client, imagem, nome_arquivo)

        if texto is None:
            # falhou nas tentativas todas (403/429/outro erro) — registra mesmo assim,
            # pra esse arquivo não sumir silenciosamente do resultado final
            todas_linhas.append({
                "dia_evento": dia_evento,
                "numero_foto": numero_foto,
                "arquivo_origem": nome_arquivo,
                "modelo_ia_usado": "",  # nunca respondeu, então não há modelo real pra registrar
                "indice_pessoa_na_foto": "",
                "camada": "", "posicao_peca": "", "peca_bruto": "ERRO_PROCESSAMENTO",
                "cor_hex": "", "cor_traduzida_bruto": "", "textura_bruto": "", "silhueta_bruto": "",
                "observacoes": "falhou após todas as tentativas — ver log do terminal pra motivo exato",
            })
            nao_processadas.append({
                "dia_evento": dia_evento,
                "numero_foto": numero_foto,
                "arquivo_origem": nome_arquivo,
                "caminho_completo": caminho,
                "motivo": "erro_processamento",
                "detalhe": "falhou após todas as tentativas de retry — ver log do terminal pra motivo exato (401/403/429/503)",
            })
            time.sleep(PAUSA_ENTRE_CHAMADAS_SEGUNDOS)
            continue

        linhas = parsear_resposta_multipessoa(texto, dia_evento, numero_foto, modelo_real)

        if not linhas:
            # a IA respondeu, mas nenhuma peça foi extraída (0 pessoas identificadas, ou
            # resposta fora do formato esperado) — imprime a resposta bruta pra diagnosticar
            # o motivo real, em vez de só registrar "deu errado" sem saber por quê
            print(f"[aviso] '{nome_arquivo}' — nenhuma peça extraída. Resposta bruta da IA:")
            print(f"---\n{texto[:500]}\n---")
            todas_linhas.append({
                "dia_evento": dia_evento,
                "numero_foto": numero_foto,
                "arquivo_origem": nome_arquivo,
                "modelo_ia_usado": modelo_real,
                "indice_pessoa_na_foto": "",
                "camada": "", "posicao_peca": "", "peca_bruto": "NENHUMA_PECA_IDENTIFICADA",
                "cor_hex": "", "cor_traduzida_bruto": "", "textura_bruto": "", "silhueta_bruto": "",
                "observacoes": "IA respondeu mas nenhuma peça foi extraída — conferir manualmente",
            })
            nao_processadas.append({
                "dia_evento": dia_evento,
                "numero_foto": numero_foto,
                "arquivo_origem": nome_arquivo,
                "caminho_completo": caminho,
                "motivo": "nenhuma_peca_identificada",
                "detalhe": texto[:500].replace("\n", " "),  # resposta bruta truncada, pra conferir sem reabrir o log
            })
        else:
            for linha in linhas:
                linha["arquivo_origem"] = nome_arquivo
            todas_linhas.extend(linhas)

        time.sleep(PAUSA_ENTRE_CHAMADAS_SEGUNDOS)  # respeita o rate limit do free tier

    return pd.DataFrame(todas_linhas), pd.DataFrame(nao_processadas)


def main():
    parser = argparse.ArgumentParser(description="Analisa fotos de street style via OpenRouter e gera a planilha do dia.")
    parser.add_argument("--pasta", required=True, help="pasta com as fotos do dia (ex: ./dia1_fotos)")
    parser.add_argument("--dia", required=True, type=int, help="número do dia do evento (1 a 4)")
    parser.add_argument("--saida", default="sessao_resultado.xlsx", help="caminho do arquivo de saída")
    args = parser.parse_args()

    client = montar_client()
    base, nao_processadas = processar_pasta(client, args.pasta, args.dia)

    if base.empty:
        sys.exit("Nenhum dado extraído — confira os erros acima antes de tentar de novo.")

    # completa colunas que a planilha-modelo espera, sem sobrescrever valores já preenchidos
    # (ex: observacoes já tem texto nas linhas de erro/sem-peça — não pode ser apagado aqui)
    def completar_coluna(nome, valor_padrao):
        if nome not in base.columns:
            base[nome] = valor_padrao
        else:
            base[nome] = base[nome].where(base[nome].notna() & (base[nome].astype(str).str.strip() != ""),
                                            valor_padrao)

    completar_coluna("evento", "CPHFW")
    completar_coluna("edicao_ano", 2026)
    completar_coluna("pessoa_id", "")  # gerado depois, no script de concatenação
    completar_coluna("papel_pessoa", "")
    completar_coluna("fotografo_fonte", "")
    completar_coluna("data_registro", "")
    completar_coluna("categoria_peca", "")
    completar_coluna("peca_normalizado", "")
    completar_coluna("cor_traduzida_normalizado", "")
    completar_coluna("textura_normalizado", "")
    completar_coluna("silhueta_normalizado", "")
    completar_coluna("data_processamento", pd.Timestamp.now().strftime("%Y-%m-%d"))
    completar_coluna("observacoes", "")

    # grava dados + aba separada de não-processadas no mesmo arquivo, sem precisar de um segundo output
    with pd.ExcelWriter(args.saida, engine="openpyxl") as writer:
        base.to_excel(writer, sheet_name="dados", index=False)
        if not nao_processadas.empty:
            nao_processadas.to_excel(writer, sheet_name="nao_processadas", index=False)

    print(f"[ok] {len(base)} linhas salvas em: {args.saida}")
    if not nao_processadas.empty:
        print(f"[aviso] {len(nao_processadas)} imagem(ns) não processada(s) — ver aba 'nao_processadas' em {args.saida}")
    else:
        print("[ok] todas as imagens foram processadas sem falha.")


if __name__ == "__main__":
    main()