import json
from pathlib import Path
from phonegrid import PhoneGrid

PASTA = Path(__file__).resolve().parent
devs = json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))
pg = PhoneGrid()
yas = next(d for d in devs if d["nome"] == "Yasmin")
try:
    r = pg.power(yas["id"], on=True)
    print(f"Yasmin ON: {r}")
except Exception as e:
    print(f"ERR: {e}")
