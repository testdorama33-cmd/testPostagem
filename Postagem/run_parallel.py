"""
run_parallel.py — Sobe N subprocessos de create_account.py, um por dispositivo
de devices.json, com defasagem de 40s entre inícios. Junta os logs e espera
todos terminarem.

Contas vêm de accounts.json (mesma pasta), mapeadas pelo nome do device:
    {
      "Sarah":      {"email": "...", "senha": "...", "nome": "Sarah Silva",  "username": "sarah.x1", "nascimento": "14/03/1992"},
      "Jacqueline": {"email": "...", "senha": "...", "nome": "...", "username": "..."},
      "Yas":        {"email": "...", "senha": "...", "nome": "...", "username": "..."}
    }
Devices sem entrada correspondente em accounts.json são pulados (avisados).
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

PASTA = Path(__file__).resolve().parent
DEVICES = PASTA / "devices.json"
ACCOUNTS = PASTA / "accounts.json"
STDOUT_DIR = PASTA / "logs"
DEFASAGEM = 40.0  # segundos entre starts


def main() -> int:
    if not DEVICES.exists():
        print("devices.json nao encontrado — rode preflight.py antes.")
        return 1
    devices = json.loads(DEVICES.read_text(encoding="utf-8"))

    if not ACCOUNTS.exists():
        print(f"accounts.json nao encontrado. Crie com o modelo no cabecalho deste arquivo.")
        return 1
    contas = json.loads(ACCOUNTS.read_text(encoding="utf-8"))

    STDOUT_DIR.mkdir(exist_ok=True)
    processos = []

    for i, dev in enumerate(devices):
        nome = dev.get("nome", "?")
        conta = contas.get(nome)
        if not conta:
            print(f"[!] '{nome}' sem entrada em accounts.json — pulado")
            continue
        # serial: mesmo formato que o prepare usou no adb connect
        serial = f"{dev['adb_host']}:{dev['adb_port']}"
        cmd = [
            sys.executable, "-u", str(PASTA / "create_account.py"),
            serial,
            str(conta["email"]),
            str(conta["senha"]),
            str(conta.get("nome", nome)),
            str(conta["username"]),
        ]
        if conta.get("nascimento"):
            cmd.append(str(conta["nascimento"]))

        saida_log = open(STDOUT_DIR / f"{serial.replace(':', '_')}_stdout.log", "ab")
        p = subprocess.Popen(cmd, cwd=str(PASTA), stdout=saida_log, stderr=subprocess.STDOUT)
        processos.append((nome, serial, p, saida_log))
        print(f"[{time.strftime('%H:%M:%S')}] iniciado {nome} ({serial}) pid={p.pid} "
              f"log: logs/{serial.replace(':', '_')}_stdout.log + logs/{serial}.log")
        if i < len(devices) - 1:
            time.sleep(DEFASAGEM)

    if not processos:
        print("nenhum processo iniciado")
        return 1

    print(f"\n[*] aguardando {len(processos)} processo(s)...")
    falhas = []
    for nome, serial, p, saida_log in processos:
        code = p.wait()
        saida_log.close()
        status = "OK" if code == 0 else f"FALHA (exit {code})"
        print(f"[fim] {nome} ({serial}): {status}")
        if code != 0:
            falhas.append(nome)

    print(f"\nRESUMO: {len(processos) - len(falhas)} ok, {len(falhas)} falha(s)")
    if falhas:
        print("  falharam:", ", ".join(falhas))
    return 0 if not falhas else 1


if __name__ == "__main__":
    sys.exit(main())
