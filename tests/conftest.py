import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
for pasta in ("coleta", "limpeza", "analise"):
    caminho = str(RAIZ / pasta)
    if caminho not in sys.path:
        sys.path.insert(0, caminho)
