"""run_rodada_noite.py — 8 instancias com proxies novas pras queimadas."""
import sys, subprocess, os
from pathlib import Path

PASTA = Path(__file__).resolve().parent
PYEXE = sys.executable

INSTANCIAS = ["CP-18", "nova", "Yasmin", "Sarah", "Jaqueline", "Yas collucci", "marcele paiva", "nicoleoliveira2.ofc"]
PARALELO = 8

os.chdir(str(PASTA))
cmd = [PYEXE, "-u", "orquestrador.py", str(PARALELO)] + INSTANCIAS
print("rodada:", " ".join(cmd), flush=True)
sys.exit(subprocess.call(cmd))
