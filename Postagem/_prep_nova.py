import json, sys
from pathlib import Path
import prepare as pp
from phonegrid import criar_cliente
P = Path(__file__).resolve().parent
devs = json.loads((P/"devices.json").read_text(encoding="utf-8"))
dev = next(d for d in devs if d["nome"] == "nova")
pg = criar_cliente()
ok, msg = pp.preparar_dispositivo(pg, dev)
(P/"devices.json").write_text(json.dumps(devs, ensure_ascii=False, indent=2), encoding="utf-8")
print("RESULT:", "OK" if ok else "FALHA", msg, "serial=", dev.get("adb_serial"))
sys.exit(0 if ok else 1)
