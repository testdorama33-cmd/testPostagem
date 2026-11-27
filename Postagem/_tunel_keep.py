import json, sys, time
from pathlib import Path
from tunel import abrir_tunel
P = Path(__file__).resolve().parent
devs = json.loads((P/"devices.json").read_text(encoding="utf-8"))
dev = next(d for d in devs if d["nome"] == sys.argv[1])
print("abrindo", flush=True)
abrir_tunel({"adbPort": dev["tunel_porta_local"], "adbPassword": dev["tunel_senha"],
             "command": f"ssh s@{dev['tunel_host']} -p {dev['tunel_porta_ssh']} -L {dev['tunel_porta_local']}:localhost:1 -Nf"})
print("TUNEL OK", dev["tunel_porta_local"], flush=True)
while True:
    time.sleep(30)
