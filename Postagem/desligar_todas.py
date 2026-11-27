"""Desliga TODAS as 8 instancias via PhoneGrid API."""
import json
from pathlib import Path
from phonegrid import PhoneGrid

PASTA = Path(__file__).resolve().parent
devs = json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))
pg = PhoneGrid()

for dev in devs:
    nome = dev["nome"]
    cid = dev["id"]
    try:
        r = pg.power(cid, on=False)
        print(f"[OK] {nome} ({cid}): {r.get('msg','desligada')}")
    except Exception as e:
        print(f"[ERRO] {nome} ({cid}): {e}")
