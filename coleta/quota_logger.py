"""
Extrai e loga a cota diária/por-minuto REAL de um modelo Gemini, direto do corpo do
erro 429 (RESOURCE_EXHAUSTED) — em vez de confiar em número de blog/documentação
desatualizada. A API sempre retorna o valor de cota exato da sua conta na violação
('quotaDimensions' + 'quotaValue'), então essa é a fonte mais confiável que existe.

Uso: chamar registrar_cota_detectada(erro, modelo) sempre que capturar uma exceção
429 no chamar_ia_com_retry. Acumula um histórico em cotas_detectadas.csv — assim,
da próxima vez que trocar de modelo, já tem o número real registrado sem precisar
abrir o AI Studio de novo.
"""

import csv
import os
import re
from datetime import datetime

ARQUIVO_LOG_COTAS = "cotas_detectadas.csv"


def extrair_info_quota(erro):
    """Recebe a exceção (ou a string do erro) de um 429 e devolve um dict com o que
    conseguir extrair. Campos que não aparecerem no erro específico ficam como None
    — nem todo 429 é RESOURCE_EXHAUSTED de RPD (pode ser RPM, TPM, ou spend-based)."""
    texto_erro = str(erro)

    info = {
        "quota_metric": None,       # ex: generativelanguage.googleapis.com/generate_content_free_tier_requests
        "quota_id": None,           # ex: GenerateRequestsPerDayPerProjectPerModel-FreeTier
        "modelo_na_violacao": None, # o nome do modelo como a API identifica internamente
        "quota_value": None,        # o número real do limite
        "retry_delay_segundos": None,
    }

    m = re.search(r"'quotaMetric':\s*'([^']+)'", texto_erro)
    if m:
        info["quota_metric"] = m.group(1)

    m = re.search(r"'quotaId':\s*'([^']+)'", texto_erro)
    if m:
        info["quota_id"] = m.group(1)

    m = re.search(r"'model':\s*'([^']+)'", texto_erro)
    if m:
        info["modelo_na_violacao"] = m.group(1)

    m = re.search(r"'quotaValue':\s*'(\d+)'", texto_erro)
    if m:
        info["quota_value"] = int(m.group(1))

    m = re.search(r"'retryDelay':\s*'(\d+)s?'", texto_erro)
    if m:
        info["retry_delay_segundos"] = int(m.group(1))

    return info


def registrar_cota_detectada(erro, modelo_solicitado):
    """Loga a cota real detectada num CSV cumulativo, sem duplicar linha se a mesma
    combinação modelo + quota_id já foi registrada hoje (evita CSV crescendo sem
    necessidade a cada retry do mesmo erro dentro da mesma sessão)."""
    info = extrair_info_quota(erro)

    if info["quota_id"] is None and info["quota_value"] is None:
        # não é um erro de quota reconhecível (pode ser 429 de outro tipo) — não loga lixo
        return info

    hoje = datetime.now().strftime("%Y-%m-%d")
    linha_nova = {
        "data": hoje,
        "modelo_solicitado": modelo_solicitado,
        "modelo_na_violacao": info["modelo_na_violacao"] or "",
        "quota_id": info["quota_id"] or "",
        "quota_metric": info["quota_metric"] or "",
        "quota_value": info["quota_value"] if info["quota_value"] is not None else "",
    }

    ja_existe = False
    if os.path.exists(ARQUIVO_LOG_COTAS):
        with open(ARQUIVO_LOG_COTAS, "r", encoding="utf-8", newline="") as f:
            for linha in csv.DictReader(f):
                if (linha.get("data") == linha_nova["data"]
                        and linha.get("modelo_solicitado") == linha_nova["modelo_solicitado"]
                        and linha.get("quota_id") == linha_nova["quota_id"]):
                    ja_existe = True
                    break

    if not ja_existe:
        escrever_cabecalho = not os.path.exists(ARQUIVO_LOG_COTAS)
        with open(ARQUIVO_LOG_COTAS, "a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(linha_nova.keys()))
            if escrever_cabecalho:
                writer.writeheader()
            writer.writerow(linha_nova)
        print(f"[cota detectada] {modelo_solicitado}: {info['quota_id']} = {info['quota_value']} "
              f"(salvo em {ARQUIVO_LOG_COTAS})")

    return info