"""Supervisor: 1 snapshot completo do estado da farm (descartavel/uso continuo)."""
import json
import subprocess
import time
from pathlib import Path

PASTA = Path(__file__).resolve().parent

def snapshot():
    # processos da farm
    ps = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
         "Where-Object { $_.CommandLine -match 'campanha|create_account|prepare|limpar|worker' } | "
         "ForEach-Object { '$($_.ProcessId): ' + $_.CommandLine.Substring(0,[Math]::Min(70,$_.CommandLine.Length)) }"],
        capture_output=True, text=True, timeout=30)
    procs = [l for l in (ps.stdout or "").splitlines() if l.strip()]

    # estado
    est = {}
    p = PASTA / "campanha_estado.json"
    if p.exists():
        try:
            est = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass

    ts = time.strftime("%H:%M:%S")
    print(f"===== SUPERVISAO {ts} =====")
    if procs:
        for l in procs:
            print(f"  PROC {l}")
    else:
        print("  PROC: nenhum")
    msg = est.get("mensagem", "(sem mensagem)")
    rodando = "RODANDO" if est.get("rodando") else "parado"
    print(f"  ESTADO: {rodando} | {msg}")
    log = (est.get("log") or [])[-6:]
    for ev in log:
        print(f"    {ev.get('ts')} [{ev.get('nivel','info')}] {ev.get('msg')}")
    itens = est.get("itens") or []
    for it in itens[-4:]:
        print(f"    ITEM {it}")
    # ultimas linhas do stdout da campanha
    so = PASTA / "logs" / "campanha_stdout.log"
    if so.exists():
        linhas = so.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-4:]
        if linhas:
            print("  STDOUT (tail):")
            for l in linhas:
                print(f"    {l[:110]}")
    print()


if __name__ == "__main__":
    import sys
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    pausa = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    for i in range(n):
        try:
            snapshot()
        except Exception as exc:
            print(f"supervisao erro: {type(exc).__name__}: {exc}")
        if i + 1 < n:
            time.sleep(pausa)
