"""
teardown.py — Fecha o app, desliga ADB e desliga as instâncias.

Roda TODOS os passos para TODOS os dispositivos mesmo se algo falhar
(cada operação é independente e protegida). Lê devices.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from phonegrid import criar_cliente

PASTA = Path(__file__).resolve().parent
DEVICES = PASTA / "devices.json"
PKG = "com.instagram.android"


def main() -> int:
    if not DEVICES.exists():
        print("devices.json nao encontrado — nada a fazer (ou feche na mao).")
        return 1
    devices = json.loads(DEVICES.read_text(encoding="utf-8"))
    pg = criar_cliente()

    problemas = 0
    for dev in devices:
        cid, nome = dev["id"], dev.get("nome", str(dev["id"]))
        print(f"--- {nome} ({cid}) ---")
        passos = [
            ("stop_app", lambda: pg.stop_app(cid, PKG)),
            ("adb off",  lambda: pg.adb([cid], False)),
            ("power off", lambda: pg.power(cid, False)),
        ]
        for rotulo, fn in passos:
            try:
                fn()
                print(f"  {rotulo}: OK")
            except Exception as exc:
                problemas += 1
                print(f"  {rotulo}: ERRO — {exc}")

    print(f"\nteardown concluido ({problemas} erro(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
