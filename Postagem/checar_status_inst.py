"""Confere status real das 8 instancias."""
import json
from pathlib import Path
from phonegrid import PhoneGrid

PASTA = Path(__file__).resolve().parent
devs = json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))
pg = PhoneGrid()

# tenta usar listar ou info
try:
    for dev in devs:
        nome = dev["nome"]; cid = dev["id"]
        try:
            # tenta um get info
            info = pg.get_info(cid) if hasattr(pg, "get_info") else pg.info(cid) if hasattr(pg, "info") else None
            print(f"{nome}: {info}")
        except Exception as e:
            print(f"{nome}: ERR {e}")
except Exception as e:
    print(f"fallback nao achou: {e}")
    # usa listar
    try:
        lista = pg.list() if hasattr(pg, "list") else pg.listar() if hasattr(pg, "listar") else None
        for inst in (lista or []):
            print(inst)
    except Exception as e2:
        print(f"nem list: {e2}")
        print("metodos PG:", [m for m in dir(pg) if not m.startswith("_")])
