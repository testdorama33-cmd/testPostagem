"""
limpar.py — Wipe do Instagram na instância: pm clear (dados + cache + login).

Uso:
    python limpar.py <serial>        # um device
    python limpar.py --all           # todos do devices.json

Reabre o túnel se preciso (devices.json do prepare), força-stop, pm clear,
confirma que o first-open状态 voltou (pacote segue instalado, dados zerados)
e reabre o app fresco via API do PhoneGrid.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import phonegrid
from tunel import garantir_para_serial

PASTA = Path(__file__).resolve().parent
ADB_EXE = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"
PKG = "com.instagram.android"
DEVICES = PASTA / "devices.json"


def adb(serial: str, *args: str, timeout: int = 60) -> str:
    r = subprocess.run([ADB_EXE, "-s", serial, *args],
                       capture_output=True, text=True, timeout=timeout)
    return ((r.stdout or "") + (r.stderr or "")).strip()


def aguardar_device(serial: str, porta: int, timeout: float = 45) -> str:
    """Desconecta entradas órfãs, reconecta e poll até 'device'. Retorna último estado."""
    fim = time.time() + timeout
    estado = "desconhecido"
    adb(serial, "disconnect", f"127.0.0.1:{porta}")  # limpa entrada velha (ignora erro)
    conectou_msg = ""
    while time.time() < fim:
        conectou_msg = adb(serial, "connect", f"127.0.0.1:{porta}")
        for linha in adb(serial, "devices").splitlines()[1:]:
            partes = linha.split()
            if len(partes) >= 2 and partes[0].endswith(f":{porta}"):
                estado = partes[1]
                break
        if estado == "device":
            return estado
        time.sleep(2)
    raise RuntimeError(f"serial {serial} ficou '{estado}' apos reconnect ({conectou_msg!r})")


def limpar(serial: str) -> tuple[bool, str]:
    dev = garantir_para_serial(serial, DEVICES)  # reabre tunel se morreu

    # saneia entrada adb velha e garante estado 'device' antes de qq coisa
    estado = aguardar_device(serial, dev["tunel_porta_local"])

    antes = adb(serial, "shell", "dumpsys", "package", PKG)
    if "Unable to find package" in antes or not antes:
        return False, f"{PKG} nem instalado esta"

    # login atual (informativo)
    contas = adb(serial, "shell", "dumpsys", "account", timeout=30)
    tem_login = "com.instagram" in contas

    out_stop = adb(serial, "shell", "am", "force-stop", PKG)
    out_clear = adb(serial, "shell", "pm", "clear", PKG)
    ok = "Success" in out_clear

    # confirmacao: dados zerados; teste pratico:
    # pm clear retornou Success e o pacote continua instalado
    deps = adb(serial, "shell", "pm", "path", PKG)
    ainda_instalado = "package:" in deps

    if ok and ainda_instalado:
        # reabre fresco via API (mantem consistencia com o resto do fluxo)
        pg = phonegrid.criar_cliente()
        pg.start_app(dev["id"], PKG)
        return True, f"login_previo={'sim' if tem_login else 'nao'}; wipe ok, app reaberto"
    return False, f"pm clear={out_clear!r} instalado={ainda_instalado} {out_stop}"


def main() -> int:
    if len(sys.argv) != 2:
        print("uso: python limpar.py <serial> | --all")
        return 2
    devs = json.loads(DEVICES.read_text(encoding="utf-8"))
    if sys.argv[1] == "--all":
        alvos = [(d.get("adb_serial"), d["nome"]) for d in devs if d.get("adb_serial")]
    else:
        alvos = [(sys.argv[1], sys.argv[1])]
    falhas = 0
    for serial, nome in alvos:
        try:
            ok, msg = limpar(serial)
        except Exception as exc:
            ok, msg = False, f"{type(exc).__name__}: {exc}"
        print(f"[{nome}] {'OK  ' if ok else 'FALHA'} — {msg}")
        falhas += 0 if ok else 1
    return 0 if not falhas else 1


if __name__ == "__main__":
    sys.exit(main())
