"""super_monitor.py — monitor VISUAL + semantico de todas as instancias ativas.

A cada ciclo (~CICLO s), para cada device que esta 'criando'/'preparando':
  - tira SCREENSHOT via ADB (screencap) -> monitor_shots/<nome>.png (sobrescreve = atual)
  - le o log do device (logs/<serial>.log) p/ saber a etapa atual + detectar anomalias:
      * TRAVADO: log do device sem escrita ha > STUCK_ALERTA s
      * EMAIL ACUMULADO: varios 'alias trocado' na tentativa atual
      * tela de erro / rate-limit
Alerta no stdout E anexa em orquestrador.log (o feed em tempo real ja le esse arquivo).
Loga TUDO em super_monitor.log. NAO roda 'uiautomator dump' (mataria o dump do
create_account) — so screencap + leitura de logs. Nao mata nada sozinho: so sinaliza.

Uso: python super_monitor.py
"""
from __future__ import annotations
import json, re, subprocess, sys, time
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"
DEVICES = PASTA / "devices.json"
EST = PASTA / "orquestrador_estado.json"
LOGS = PASTA / "logs"
SHOTS = PASTA / "monitor_shots"
ORQLOG = PASTA / "orquestrador.log"
SUPLOG = PASTA / "super_monitor.log"

CICLO = 40            # seg entre varreduras
STUCK_ALERTA = 210    # seg sem escrita no log do device (criando) -> alerta travamento
MAX_ALIAS = 3         # 'alias trocado' repetidos na tentativa -> email acumulando
DIGEST_CADA = 4       # ciclos entre um resumo compacto

SHOTS.mkdir(exist_ok=True)


def _ts():
    return time.strftime("%H:%M:%S")

def log(msg, alerta=False):
    linha = f"{_ts()} [{'ALERTA' if alerta else 'mon'}] [SUPERMON] {msg}"
    try:
        with SUPLOG.open("a", encoding="utf-8") as f:
            f.write(linha + "\n")
    except Exception:
        pass
    if alerta:  # alerta vai tambem pro feed em tempo real (orquestrador.log)
        try:
            with ORQLOG.open("a", encoding="utf-8") as f:
                f.write(linha + "\n")
        except Exception:
            pass
    print(linha, flush=True)

def devices_map():
    try:
        return {d["nome"]: d.get("adb_serial") for d in json.loads(DEVICES.read_text(encoding="utf-8"))}
    except Exception:
        return {}

def status_map():
    try:
        oe = json.load(open(EST, encoding="utf-8"))
        return {n: i.get("status", "") for n, i in oe.get("devices", {}).items()}
    except Exception:
        return {}

def ativos():
    """Devices em criacao/preparo OU aguardando selfie (p/ continuar printando)."""
    out = []
    for n, st in status_map().items():
        if st.startswith("criando") or st == "preparando" or st == "conta_criada_verificar":
            out.append(n)
    return out

def screenshot(serial, nome):
    try:
        r = subprocess.run([ADB, "-s", serial, "exec-out", "screencap", "-p"],
                           capture_output=True, timeout=25)
        if r.returncode == 0 and r.stdout and len(r.stdout) > 2000:
            (SHOTS / f"{nome}.png").write_bytes(r.stdout)
            return True
    except Exception:
        pass
    return False

def log_device(serial):
    """(mtime, ultimas_linhas) do log do device."""
    p = LOGS / f"{serial.replace(':', '_')}.log"
    if not p.exists():
        return 0, []
    try:
        txt = p.read_text(encoding="utf-8", errors="replace")
        linhas = [l for l in txt.splitlines() if l.strip()]
        return p.stat().st_mtime, linhas[-40:]
    except Exception:
        return 0, []

def etapa_atual(linhas):
    for l in reversed(linhas):
        if l.strip():
            return (l.split("] ", 1)[-1] if "] " in l else l).strip()[:60]
    return "?"

def alias_na_tentativa(linhas):
    """Conta 'alias trocado' desde o ultimo inicio de tentativa."""
    cont = 0
    for l in reversed(linhas):
        if "tentativa" in l.lower() and "criando" in l.lower():
            break
        if "alias trocado" in l.lower():
            cont += 1
    return cont


def main():
    log("super-monitor iniciado — screenshots + logs de todas as instancias ativas")
    selfie_avisado = set()
    ciclo = 0
    while True:
        ciclo += 1
        dmap = devices_map()
        stmap = status_map()
        ativs = ativos()
        resumo = []

        # AVISO PRIORITARIO: alguma instancia entrou em 'aguardando verificacao
        # humana (selfie)'? printa e alerta UMA vez por instancia.
        for nome, st in stmap.items():
            if st == "conta_criada_verificar" and nome not in selfie_avisado:
                selfie_avisado.add(nome)
                serial = dmap.get(nome)
                if serial:
                    screenshot(serial, nome)
                log(f">>> SELFIE/VERIFICACAO DE FOTO: [{nome}] terminou de criar e esta AGUARDANDO verificacao humana. Instancia LIGADA p/ voce. shot monitor_shots/{nome}.png", alerta=True)
                # dispara o ALARME SONORO alto p/ chamar o usuario (nao bloqueia)
                try:
                    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                      "-File", str(PASTA / "alarme_selfie.ps1")])
                except Exception:
                    pass
            elif st != "conta_criada_verificar":
                selfie_avisado.discard(nome)
        for nome in ativs:
            serial = dmap.get(nome)
            if not serial:
                continue
            ok_shot = screenshot(serial, nome)
            mt, linhas = log_device(serial)
            et = etapa_atual(linhas)
            idade_log = int(time.time() - mt) if mt else -1
            resumo.append(f"{nome}:{et[:22]}({idade_log}s)")

            # NOTA: estagnacao (device parado) e tratada pelo WATCHDOG do orquestrador
            # (mtime do log do device, ESTAGNACAO_MAX). Aqui so sinais SEMANTICOS,
            # pra nao dar falso-positivo (as fases email/codigo logam pouco no device).
            na = alias_na_tentativa(linhas)
            if na >= MAX_ALIAS:
                log(f"[{nome}] EMAIL ACUMULADO? {na}x 'alias trocado' | etapa='{et}' | shot monitor_shots/{nome}.png", alerta=True)
            low = " ".join(linhas[-8:]).lower()
            if "rate_limit" in low or "cadastro_reiniciado" in low or "selfie" in low:
                log(f"[{nome}] sinal de atencao no fluxo ('{et}') | shot monitor_shots/{nome}.png", alerta=True)

        if ciclo % DIGEST_CADA == 0 and resumo:
            log("DIGEST | " + " | ".join(resumo))
        time.sleep(CICLO)


if __name__ == "__main__":
    sys.exit(main())
