"""
Formaliza em testes as correções de qualidade de dados já aplicadas na pipeline CPHFW:

1. vocabulário fechado (CAMADA/POSICAO) — linha com valor fora da lista é descartada,
   não gravada como lixo no dataset;
2. normalização de texto (grafia de cor/peça/textura) — variações de acento, plural e
   hífen devem colapsar no mesmo valor;
3. acessórios fora do cálculo de paleta de cor de "roupas" — o filtro --posicao precisa
   de fato excluir bolsa/calçado/acessório quando pedido.

Rodar com: pytest (na raiz do projeto, com as dependências do requirements.txt instaladas).
"""

import pandas as pd

from coletar_dados import parsear_resposta_multipessoa
from consolidar_dados import _normalizar_texto
from calcular_paleta_cor import calcular_paleta, filtrar_apenas_roupas


# ---------------------------------------------------------------------------
# 1. Vocabulário fechado (CAMADA / POSICAO)
# ---------------------------------------------------------------------------

def test_linha_com_posicao_fora_da_lista_e_descartada():
    texto = (
        "PESSOA_1\n"
        "CAMADA: externa | POSICAO: em algum lugar vago | PECA: casaco | COR: #000000 | "
        "COR_TRADUZIDA: preto | TEXTURA: liso | SILHUETA_OU_FORMATO: reto"
    )
    resultado = parsear_resposta_multipessoa(texto, dia_evento=1, numero_foto=1, modelo_real="teste")
    assert resultado == []


def test_linha_com_camada_fora_da_lista_e_descartada():
    texto = (
        "PESSOA_1\n"
        "CAMADA: camada_inventada | POSICAO: bolsa | PECA: tote | COR: #3B2F2F | "
        "COR_TRADUZIDA: marrom | TEXTURA: couro | SILHUETA_OU_FORMATO: estruturada"
    )
    resultado = parsear_resposta_multipessoa(texto, dia_evento=1, numero_foto=2, modelo_real="teste")
    assert resultado == []


def test_linha_valida_e_mantida():
    texto = (
        "PESSOA_1\n"
        "CAMADA: externa | POSICAO: peça única | PECA: vestido | COR: #FFFFFF | "
        "COR_TRADUZIDA: off-white | TEXTURA: liso | SILHUETA_OU_FORMATO: reto"
    )
    resultado = parsear_resposta_multipessoa(texto, dia_evento=1, numero_foto=3, modelo_real="teste")
    assert len(resultado) == 1
    assert resultado[0]["posicao_peca"] == "peça única"
    assert resultado[0]["peca_bruto"] == "vestido"


# ---------------------------------------------------------------------------
# 2. Normalização de texto / grafia de cor
# ---------------------------------------------------------------------------

def test_normalizacao_colapsa_acento_hifen_e_maiusculas():
    variantes = ["Rosa Queimado", "rosa-queimado", "ROSA_QUEIMADO", "Rosa   Queimado"]
    normalizados = {_normalizar_texto(v) for v in variantes}
    assert len(normalizados) == 1


def test_normalizacao_colapsa_plural_simples():
    assert _normalizar_texto("colares") == _normalizar_texto("colar")


def test_normalizacao_de_vazio_e_vazio():
    assert _normalizar_texto(None) == ""
    assert _normalizar_texto(float("nan")) == ""
    assert _normalizar_texto("") == ""


# ---------------------------------------------------------------------------
# 3. Acessórios fora do cálculo de paleta de "roupas"
# ---------------------------------------------------------------------------

def _base_sintetica():
    return pd.DataFrame({
        "posicao_peca": [
            "peça única", "parte de cima", "parte de baixo",
            "acessório", "acessório", "bolsa", "calçado",
        ],
        "cor_traduzida_normalizado": [
            "preto", "branco", "preto",
            "dourado", "prateado", "marrom", "preto",
        ],
        "cor_hex": [
            "#000000", "#FFFFFF", "#000000",
            "#D4AF37", "#C0C0C0", "#3B2F2F", "#000000",
        ],
    })


def test_filtrar_apenas_roupas_remove_bolsa_calcado_acessorio():
    base = _base_sintetica()
    pecas_roupa = filtrar_apenas_roupas(base)

    assert set(pecas_roupa["posicao_peca"]) == {"peça única", "parte de cima", "parte de baixo"}
    assert len(pecas_roupa) == 3


def test_paleta_sem_filtro_inclui_cor_de_acessorio():
    base = _base_sintetica()
    paleta_sem_filtro = calcular_paleta(base.copy(), top_n=10)
    paleta_cores = set(paleta_sem_filtro["cor"])
    assert "dourado" in paleta_cores or "prateado" in paleta_cores


def test_paleta_apenas_roupas_exclui_cor_de_acessorio():
    base = _base_sintetica()
    paleta_roupas = calcular_paleta(base.copy(), top_n=10, apenas_roupas=True)
    paleta_cores = set(paleta_roupas["cor"])
    assert paleta_cores == {"preto", "branco"}


def test_filtro_posicao_exato_ainda_funciona():
    base = _base_sintetica()
    paleta_calcado = calcular_paleta(base.copy(), top_n=10, posicao="calcado")
    assert set(paleta_calcado["cor"]) == {"preto"}
