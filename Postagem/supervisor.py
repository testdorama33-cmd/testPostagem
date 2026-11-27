"""supervisor.py — mantem a campanha (orquestrador.py) rodando sozinha, 24/7.

- Garante UM orquestrador por vez (8 instancias em paralelo).
- Relanca quando o round termina (TERMINOU) ou o processo morre.
- Detecta HANG do orquestrador (heartbeat velho) e mata+relanca.
- Backoff longo se rounds consecutivos criam 0 conta (nao queima minuto a toa).
- Para so quando existir o arquivo PARAR_SUPERVISOR.flag na pasta.
- Loga em orquestrador.log (o monitor em tempo real ja le esse arquivo) + supervisor.log.

Uso:   python supervisor.py
Parar: criar o arquivo PARAR_SUPERVISOR.flag na pasta do projeto.
"""
from __future__ import annotations
import json, re, subprocess, sys, time
from pathlib import Path

PASTA = Path(__file__).resolve().parent
PYEXE = sys.executable
LOG = PASTA / "orquestrador.log"
EST = PASTA / "orquestrador_estado.json"
HEARTBEAT = PASTA / "orq_heartbeat.txt"
STOP = PASTA / "PARAR_SUPERVISOR.flag"
SUP_LOG = PASTA / "supervisor.log"

DEVICES = ["CP-18", "Yasmin", "Sarah", "Jaqueline", "Yas collucci",
           "marcele paiva", "nicoleoliveira2.ofc", "nova"]
MAX_PARALELO = 8
HANG_MAX = 150        # seg sem heartbeat (processo vivo) -> travado
PAUSA_ROUND = 25      # seg entre rounds
BACKOFF_VAZIO = 1800  # seg de espera apos rounds consecutivos com 0 conta
MAX_VAZIOS = 2        # rounds 0-conta seguidos antes do backoff longo


def _ts():
    return time.strftime("%H:%M:%S")

def log(msg, nivel="info"):
    linha = f"{_ts()} [{nivel}] [SUPER] {msg}"
    for alvo in (LOG, SUP_LOG):
        try:
            with alvo.open("a", encoding="utf-8") as f:
                f.write(linha + "\n")
        except Exception:
            pass
    print(linha, flush=True)

def orch_rodando(retries=3):
    """PID do orquestrador.py vivo | None (confirmado nenhum) | -1 (consulta FALHOU).
    -1 nunca deve virar relancar: tratamos como 'ainda rodando' pra nao duplicar."""
    for _ in range(retries):
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                 "Where-Object { $_.CommandLine -like '*orquestrador.py*' } | "
                 "Select-Object -ExpandProperty ProcessId"],
                capture_output=True, text=True, timeout=30)
            if out.returncode != 0:
                time.sleep(3)
                continue
            pids = [int(x) for x in (out.stdout or "").split() if x.strip().isdigit()]
            return pids[0] if pids else None
        except Exception:
            time.sleep(3)
    return -1

def matar(pid):
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                       capture_output=True, timeout=20)
    except Exception:
        pass

def lancar():
    args = [PYEXE, "-u", str(PASTA / "orquestrador.py"), str(MAX_PARALELO), *DEVICES]
    try:
        HEARTBEAT.write_text(str(int(time.time())), encoding="utf-8")  # reset
    except Exception:
        pass
    subprocess.Popen(args, cwd=str(PASTA),
                     stdout=open(PASTA / "_orq_stdout.log", "ab"),
                     stderr=subprocess.STDOUT)
    log(f"orquestrador lancado: {MAX_PARALELO} inst {DEVICES}", "ok")

def heartbeat_velho():
    try:
        hb = int(HEARTBEAT.read_text(encoding="utf-8").strip())
        return (time.time() - hb) > HANG_MAX
    except Exception:
        return False  # sem arquivo (ex.: run antigo sem heartbeat): nao conclui hang

def contas_do_round():
    try:
        d = json.load(open(EST, encoding="utf-8"))
        m = re.search(r"TERMINOU:\s*(\d+)/", d.get("resumo", ""))
        return int(m.group(1)) if m else None
    except Exception:
        return None

def supervisionar(pid):
    """Espera o orquestrador terminar; mata se travar (heartbeat velho)."""
    while True:
        r = orch_rodando()
        if r is None:
            return "fim"          # confirmado: nenhum orquestrador vivo
        if r == -1:
            time.sleep(10)        # consulta falhou: nao conclui nada, segue vigiando
            continue
        if heartbeat_velho():
            log(f"HANG detectado (heartbeat > {HANG_MAX}s) — matando pid {r}", "erro")
            matar(r)
            time.sleep(5)
            return "hang"
        time.sleep(15)

def _dormir_ate(seg):
    fim = time.time() + seg
    while time.time() < fim and not STOP.exists():
        time.sleep(min(10, max(0.5, fim - time.time())))

def main():
    log("supervisor iniciado — mantendo a campanha viva (crie PARAR_SUPERVISOR.flag p/ parar)", "ok")
    vazios = 0
    while not STOP.exists():
        pid = orch_rodando()
        if pid == -1:
            log("consulta WMI falhou; NAO relanco (evita duplicado); retry 20s", "erro")
            _dormir_ate(20)
            continue
        if pid is None:
            # dupla-checagem antes de lancar: evita duplicar por hiccup momentaneo
            time.sleep(5)
            pid = orch_rodando()
            if pid == -1:
                _dormir_ate(20); continue
            if isinstance(pid, int) and pid > 0:
                log(f"adotando orquestrador ja rodando (pid {pid})", "info")
            else:
                lancar()
                time.sleep(10)
                pid = orch_rodando()
                if not (isinstance(pid, int) and pid > 0):
                    log("orquestrador nao subiu; retry em 30s", "erro")
                    _dormir_ate(30)
                    continue
        else:
            log(f"adotando orquestrador ja rodando (pid {pid})", "info")
        motivo = supervisionar(pid)
        n = contas_do_round()
        log(f"round encerrou (motivo={motivo}); contas no resumo={n}", "ok")
        if STOP.exists():
            break
        if motivo == "fim" and n == 0:
            vazios += 1
            if vazios >= MAX_VAZIOS:
                log(f"{vazios} rounds com 0 conta — backoff {BACKOFF_VAZIO}s (setup pode estar bloqueado)", "erro")
                _dormir_ate(BACKOFF_VAZIO)
                vazios = 0
                continue
        else:
            vazios = 0
        _dormir_ate(PAUSA_ROUND)
    log("PARAR_SUPERVISOR.flag presente — supervisor encerrando", "ok")
    return 0

if __name__ == "__main__":
    sys.exit(main())
