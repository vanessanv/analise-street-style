"""
Roda coletar_dados.py automaticamente pra todas as pastas de dia dentro de uma
pasta base — sem precisar chamar pasta por pasta na mão.

Espera uma estrutura tipo:
    cphfw\\
        dia 1\\  (ou "dia1", "Dia 2", "DIA_3" — não sensível a maiúscula/espaço)
        dia 2\\
        dia 3\\
        dia 4\\

O número do dia vem do NOME DA PASTA (via regex), não da ordem alfabética — então
funciona mesmo se as pastas não estiverem em ordem ou tiverem nomes com espaço/sem espaço.

USO:
    python processar_todos_os_dias.py --base ../cphfw

Por padrão salva cada planilha em ./output/sessao_diaN.xlsx (cria a pasta output se não
existir). Pra mudar isso, use --saida-dir.

Se um dia já tiver planilha de saída gerada, ele é PULADO por padrão (não reprocessa do
zero sem querer) — use --forcar pra reprocessar mesmo assim.

Se o processamento de um dia falhar, os outros dias continuam rodando normalmente — o
resumo no final mostra quais deram certo e quais falharam, pra você saber exatamente o
que precisa rodar de novo.
"""

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

PADRAO_PASTA_DIA = re.compile(r"dia[\s_-]*(\d+)", re.IGNORECASE)


def encontrar_pastas_dos_dias(pasta_base):
    """Varre pasta_base procurando subpastas cujo nome bate com o padrão 'dia N'
    (com ou sem espaço/underscore/hífen, case-insensitive). Devolve lista de
    (numero_dia, caminho_pasta) ordenada por número do dia."""
    pasta_base = Path(pasta_base)
    if not pasta_base.is_dir():
        sys.exit(f"[erro] pasta base não encontrada: {pasta_base}")

    encontradas = []
    for item in pasta_base.iterdir():
        if not item.is_dir():
            continue
        m = PADRAO_PASTA_DIA.search(item.name)
        if m:
            numero_dia = int(m.group(1))
            encontradas.append((numero_dia, item))

    if not encontradas:
        sys.exit(f"[erro] nenhuma subpasta com nome tipo 'dia N' encontrada em {pasta_base}. "
                  f"Confere se as pastas realmente têm 'dia' no nome (ex: 'dia 1', 'Dia1').")

    encontradas.sort(key=lambda x: x[0])
    return encontradas


def main():
    parser = argparse.ArgumentParser(
        description="Roda coletar_analises_dia.py automaticamente pra todas as pastas de dia."
    )
    parser.add_argument("--base", required=True,
                         help="pasta que contém as subpastas de cada dia (ex: ../cphfw)")
    parser.add_argument("--saida-dir", default="./output",
                         help="pasta onde salvar as planilhas geradas (default: ./output)")
    parser.add_argument("--script", default="coletar_dados.py",
                         help="caminho do script coletar_dados.py (default: mesma pasta)")
    parser.add_argument("--forcar", action="store_true",
                         help="reprocessa mesmo que já exista planilha de saída pra esse dia")
    args = parser.parse_args()

    script_coletor = Path(args.script)
    if not script_coletor.is_file():
        sys.exit(f"[erro] script coletor não encontrado: {script_coletor}. "
                  f"Use --script pra apontar o caminho certo, ou rode este orquestrador "
                  f"na mesma pasta do 1-coletar_dados.py.")

    saida_dir = Path(args.saida_dir)
    saida_dir.mkdir(parents=True, exist_ok=True)

    pastas_dos_dias = encontrar_pastas_dos_dias(args.base)

    print(f"[info] {len(pastas_dos_dias)} pasta(s) de dia encontrada(s):")
    for numero_dia, caminho in pastas_dos_dias:
        print(f"         dia {numero_dia}: {caminho}")
    print()

    resultados = []  # (numero_dia, status, detalhe)

    for numero_dia, caminho_pasta in pastas_dos_dias:
        arquivo_saida = saida_dir / f"sessao_dia{numero_dia}.xlsx"

        if arquivo_saida.exists() and not args.forcar:
            print(f"[pulado] dia {numero_dia}: '{arquivo_saida}' já existe — use --forcar "
                  f"pra reprocessar.")
            resultados.append((numero_dia, "pulado", str(arquivo_saida)))
            continue

        print(f"{'=' * 60}")
        print(f"[info] processando dia {numero_dia} — pasta: {caminho_pasta}")
        print(f"{'=' * 60}")

        comando = [
            sys.executable, str(script_coletor),
            "--pasta", str(caminho_pasta),
            "--dia", str(numero_dia),
            "--saida", str(arquivo_saida),
        ]

        inicio = time.time()
        try:
            # não usa capture_output — deixa o log do coletor aparecer direto no console
            # em tempo real, do jeito que já aparecia quando rodado manualmente
            resultado = subprocess.run(comando, check=False)
            duracao = time.time() - inicio

            if resultado.returncode == 0:
                print(f"[ok] dia {numero_dia} concluído em {duracao:.0f}s.")
                resultados.append((numero_dia, "ok", str(arquivo_saida)))
            else:
                print(f"[erro] dia {numero_dia} terminou com código {resultado.returncode} "
                      f"após {duracao:.0f}s — ver log acima pra detalhe.")
                resultados.append((numero_dia, "erro", f"código de saída {resultado.returncode}"))

        except Exception as erro:
            print(f"[erro] falha ao chamar o script pro dia {numero_dia}: {erro}")
            resultados.append((numero_dia, "erro", str(erro)))

        print()

    print(f"{'=' * 60}")
    print("RESUMO")
    print(f"{'=' * 60}")
    for numero_dia, status, detalhe in resultados:
        print(f"  dia {numero_dia}: {status} — {detalhe}")

    falhas = [r for r in resultados if r[1] == "erro"]
    if falhas:
        print(f"\n[aviso] {len(falhas)} dia(s) com erro — rode de novo só esses dias, ou "
              f"use --forcar pra reprocessar tudo.")
        sys.exit(1)


if __name__ == "__main__":
    main()