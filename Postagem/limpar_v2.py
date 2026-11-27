"""Limpa as INVALIDAS que conferi no Chrome. 12 removidas."""
import re, shutil
from pathlib import Path
from datetime import datetime

PASTA = Path(__file__).resolve().parent / "contas" / "Sarah_Medeiros"
C_OK = PASTA / "contas.txt"
C_PEND = PASTA / "contas_pendentes.txt"

INVALIDAS = {u.lower() for u in [
    "s.medeiros90", "sarah.medei_97", "sarah.medei307", "sarah.medei601",
    "sarah.medei713", "sarah.medei746", "sarah.medei878", "sarah.medeiros072_",
    "sarah_medeiros025_", "sarahh.medei14_", "sarahh_medeiros_59", "sarahmedeiros35_"
]}

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
for p in [C_OK, C_PEND]:
    if p.exists():
        shutil.copy2(p, p.parent / f"{p.stem}_backup_{stamp}{p.suffix}")

def filtra(p):
    if not p.exists(): return []
    out = []
    for l in p.read_text(encoding="utf-8").splitlines():
        parts = [x.strip() for x in l.split("|")]
        if len(parts) < 3:
            if l.strip(): out.append(l)
            continue
        user = parts[2].lower()
        if user in INVALIDAS:
            print(f"removido ({p.name}): @{parts[2]}")
            continue
        out.append(l)
    return out

ok = filtra(C_OK)
pend = filtra(C_PEND)
C_OK.write_text(("\n".join(ok) + "\n") if ok else "", encoding="utf-8")
C_PEND.write_text(("\n".join(pend) + "\n") if pend else "", encoding="utf-8")

# remove .json
rem = 0
for u in INVALIDAS:
    for arq in PASTA.glob(f"{u}*.json"):
        try:
            arq.unlink()
            print(f"json removido: {arq.name}")
            rem += 1
        except Exception:
            pass

print(f"\nBackup {stamp}. contas.txt={len(ok)} pendentes={len(pend)} json_removidos={rem}")
