"""Roda so CP-18 (user liberou)."""
import sys, subprocess, os
from pathlib import Path

PASTA = Path(__file__).resolve().parent
PYEXE = sys.executable
os.chdir(str(PASTA))
cmd = [PYEXE, "-u", "orquestrador.py", "1", "CP-18"]
print("rodada CP-18:", " ".join(cmd), flush=True)
sys.exit(subprocess.call(cmd))
