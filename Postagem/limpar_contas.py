"""Backup + limpeza:
 - Remove INVALIDAS de contas.txt / contas_pendentes.txt
 - Move PENDENTES que EXISTEM pra contas.txt (promove)
 - Deixa PENDENTES que nao existem fora (deletadas)
"""
import re, shutil
from pathlib import Path
from datetime import datetime

PASTA = Path(__file__).resolve().parent / "contas" / "Sarah_Medeiros"
C_OK = PASTA / "contas.txt"
C_PEND = PASTA / "contas_pendentes.txt"

# backup com timestamp
stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
for p in [C_OK, C_PEND]:
    if p.exists():
        shutil.copy2(p, p.parent / f"{p.stem}_backup_{stamp}{p.suffix}")

# le resultado do check
root = Path(__file__).resolve().parent
val_lines = (root / "check_validas.txt").read_text(encoding="utf-8").splitlines()
inv_lines = (root / "check_invalidas.txt").read_text(encoding="utf-8").splitlines()

def extrai_user(linha):
    m = re.search(r"@(\S+)", linha)
    return m.group(1).lower() if m else None

validas_users = {extrai_user(l) for l in val_lines if extrai_user(l)}
invalidas_users = {extrai_user(l) for l in inv_lines if extrai_user(l)}

# le os txts atuais
def parse(p):
    out = []
    if not p.exists(): return out
    for l in p.read_text(encoding="utf-8").splitlines():
        if "|" not in l: continue
        parts = [x.strip() for x in l.split("|")]
        if len(parts) < 5: continue
        user = parts[2].lower()
        out.append({"linha": l, "user": user, "data": parts[0]})
    return out

contas_ok = parse(C_OK)
contas_pend = parse(C_PEND)

# limpar contas.txt: manter so as que EXISTEM, remover duplicatas
seen = set()
nova_ok = []
for c in contas_ok:
    if c["user"] in invalidas_users: continue
    if c["user"] not in validas_users: continue  # so mantem validas confirmadas
    if c["user"] in seen: continue
    seen.add(c["user"])
    nova_ok.append(c["linha"])

# promover pendentes que existem pra contas.txt (sem duplicar)
for c in sorted(contas_pend, key=lambda x: x["data"]):
    if c["user"] in invalidas_users: continue
    if c["user"] not in validas_users: continue
    if c["user"] in seen: continue
    seen.add(c["user"])
    # remove o " | PENDENTE(...)" do fim
    promovida = re.sub(r"\s*\|\s*PENDENTE\([^)]*\)\s*$", "", c["linha"])
    nova_ok.append(promovida)

# nova_pend: so inconclusivas (nenhuma no nosso caso) + pendentes nao-invalidas-nao-validas
nova_pend = []
for c in contas_pend:
    if c["user"] in invalidas_users: continue
    if c["user"] in validas_users: continue  # ja foi pra contas.txt
    if c["user"] in seen: continue
    seen.add(c["user"])
    nova_pend.append(c["linha"])

C_OK.write_text("\n".join(nova_ok) + "\n", encoding="utf-8")
C_PEND.write_text(("\n".join(nova_pend) + "\n") if nova_pend else "", encoding="utf-8")

# tbm remove os .json das invalidas (se existirem)
removidos_json = []
for u in invalidas_users:
    for arq in PASTA.glob(f"{u}*.json"):
        try:
            arq.unlink()
            removidos_json.append(arq.name)
        except Exception:
            pass

print(f"BACKUP salvo em: {PASTA} (sufixo _backup_{stamp})")
print(f"contas.txt         : {len(nova_ok)} contas (todas confirmadas no IG)")
print(f"contas_pendentes.txt: {len(nova_pend)} contas")
print(f"removidas invalidas: {len(invalidas_users)}")
print(f"removidos .json    : {len(removidos_json)}")
for j in removidos_json: print(f"  - {j}")
