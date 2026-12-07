"""
Comando único que roda a pipeline CPHFW do início ao fim a partir dos dados JÁ
coletados (planilhas brutas por dia em dados_processados/coleta_bruta/), produzindo
tudo que fica em dados_processados/analise/.

A etapa de COLETA (chamar a IA sobre as fotos) fica de fora de propósito — ela
depende das fotos originais (não versionadas, ver .gitignore) e de uma chave de API
paga/com limite de taxa, então é chamada à parte com coleta/processar_todos_os_dias.py
quando você tiver fotos novas pra processar.

USO (a partir da raiz do projeto):
    python run_pipeline.py
    python run_pipeline.py --coleta-dir dados_processados/coleta_bruta --whitelist docs/streetstyle_template_por_sessao.xlsx
"""

import argparse
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


def rodar(descricao, comando, cwd):
    print(f"\n{'=' * 70}\n[etapa] {descricao}\n{'=' * 70}")
    resultado = subprocess.run(comando, cwd=cwd)
    if resultado.returncode != 0:
        sys.exit(f"[erro] etapa '{descricao}' falhou (código {resultado.returncode}) — pipeline interrompida.")


def main():
    parser = argparse.ArgumentParser(description="Roda a pipeline CPHFW (limpeza + análise) do início ao fim.")
    parser.add_argument("--coleta-dir", default=str(RAIZ / "dados_processados" / "coleta_bruta"),
                         help="pasta com as planilhas brutas por dia (default: dados_processados/coleta_bruta)")
    parser.add_argument("--whitelist", default=str(RAIZ / "docs" / "streetstyle_template_por_sessao.xlsx"),
                         help="planilha com a aba whitelist_referencia (default: docs/streetstyle_template_por_sessao.xlsx)")
    parser.add_argument("--saida-dir", default=str(RAIZ / "dados_processados" / "analise"),
                         help="pasta onde salvar os resultados consolidados (default: dados_processados/analise)")
    args = parser.parse_args()

    resultado_final = Path(args.saida_dir) / "resultado_final.xlsx"

    rodar(
        "1/4 — consolidar planilhas por dia + normalizar vocabulário (limpeza)",
        [sys.executable, "consolidar_dados.py",
         "--pasta", args.coleta_dir, "--whitelist", args.whitelist, "--saida", str(resultado_final)],
        cwd=RAIZ / "limpeza",
    )

    rodar(
        "2/4 — paleta de cor (todas as peças)",
        [sys.executable, "calcular_paleta_cor.py",
         "--base", str(resultado_final), "--saida", str(Path(args.saida_dir) / "paleta_cor.xlsx")],
        cwd=RAIZ / "analise",
    )

    rodar(
        "3/4 — relatório por categoria (roupas, sem acessório/bolsa/calçado)",
        [sys.executable, "etapa_4_2_analise_dados.py"],
        cwd=RAIZ / "analise",
    )

    rodar(
        "4/4 — segmentação de estilo por cluster (roupas)",
        [sys.executable, "etapa_4_1_segmentacao_estilo.py"],
        cwd=RAIZ / "analise",
    )

    print(f"\n{'=' * 70}\n[ok] pipeline concluída. Resultados em: {args.saida_dir}\n{'=' * 70}")
    print("\n[próximos passos manuais/opcionais, escolha os pares que fazem sentido pro seu recorte]")
    print("  - co-ocorrência:    cd analise && python calcular_coocorrencia.py --base ... --tipo-a cor --tipo-b textura --saida ...")
    print("  - evolução por dia: cd analise && python calcular_evolucao_dias.py --base ... --saida ...")
    print("  - gráficos:         cd analise && python gerar_graficos.py ...")


if __name__ == "__main__":
    main()
