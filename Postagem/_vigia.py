"""Religa a instancia quando ela cai (limite de inatividade do PhoneGrid)."""
import json, sys, time
from pathlib import Path
import prepare as pp
from phonegrid import criar_cliente
P = Path(__file__).resolve().parent
nome = sys.argv[1]
pg = criar_cliente()
while True:
    devs = json.loads((P/"devices.json").read_text(encoding="utf-8"))
    dev = next(d for d in devs if d["nome"] == nome)
    try:
        reg = pp.pegar_da_listagem(pg, dev["id"]) or {}
        est = reg.get("envStatus")
    except Exception:
        est = None
    if est == 4 and not (reg.get("adbInfo") or {}).get("adbPort"):
        try: pg.adb([dev["id"]], True)
        except Exception: pass
    if est not in (3, 4):
        # so liga de fato com estado 2; 3 = bootando (powerOn atrapalha o boot)
        if est == 2:
            print(time.strftime("%H:%M:%S"), "religando (estado 2)", flush=True)
            try:
                pg.power(dev["id"], True)
            except Exception as e:
                print("power recusado:", str(e)[-70:], flush=True)
    time.sleep(15)
