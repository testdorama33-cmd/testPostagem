"""Liga APENAS a CP-18, wipe do IG, abre o app e deixa pronto p/ gravar."""
import json
import sys
from pathlib import Path

import prepare as pp
from phonegrid import criar_cliente

PASTA = Path(__file__).resolve().parent

def main() -> int:
    devs = json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))
    dev = next((d for d in devs if d["nome"] == "CP-18"), None)
    if not dev:
        print("CP-18 nao esta no devices.json"); return 1
    pg = criar_cliente()
    try:
        ok, msg = pp.preparar_dispositivo(pg, dev)
    except Exception as exc:
        ok, msg = False, f"{type(exc).__name__}: {exc}"
    (PASTA / "devices.json").write_text(
        json.dumps(devs, ensure_ascii=False, indent=2), encoding="utf-8")
    print("RESULTADO:", "OK" if ok else f"FALHA — {msg}")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
