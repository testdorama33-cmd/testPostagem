"""Monitor do orquestrador: eventos + progresso real do create_account + alerta estagnacao."""
import sys, json, time, os
from pathlib import Path
from datetime import datetime
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

P = Path("C:/Users/Matheus/Downloads/Phone-automt")
ORQ_LOG = P / "orquestrador.log"
ORQ_EST = P / "orquestrador_estado.json"
CAMP_EST = P / "campanha_estado.json"

def hhmmss_to_delta(ts, agora):
    try:
        h, m, s = map(int, ts.split(":"))
        t = agora.replace(hour=h, minute=m, second=s, microsecond=0)
        d = (agora - t).total_seconds()
        return d + 86400 if d < 0 else d
    except Exception:
        return -1

last_size = ORQ_LOG.stat().st_size if ORQ_LOG.exists() else 0
last_camp = ""
last_camp_change = time.time()
last_inicio = ""
ciclo = 0
while True:
    agora = datetime.now()
    # 1) novas linhas do orquestrador.log
    try:
        if ORQ_LOG.exists():
            cur = ORQ_LOG.stat().st_size
            if cur > last_size:
                with ORQ_LOG.open("r", encoding="utf-8") as f:
                    f.seek(last_size)
                    novo = f.read()
                for ln in novo.splitlines():
                    if ln.strip():
                        print(ln)
                last_size = cur
    except Exception:
        pass

    # 2) rastreia o progresso do create_account (campanha_estado.json) p/ detectar
    #    estagnacao — mas NAO imprime cada passo (ruido). So atualiza o relogio.
    try:
        d = json.load(open(CAMP_EST, encoding="utf-8"))
        e = d.get("log", [])
        if e:
            ult = f"{e[-1]['ts']} [{e[-1]['nivel']}] {e[-1]['msg']}"
            if ult != last_camp:
                last_camp = ult
                last_camp_change = time.time()
    except Exception:
        pass

    # 3) a cada ~5 ciclos: SO alerta de estagnacao real ou fim de round (sem flood)
    ciclo += 1
    if ciclo % 5 == 0:
        try:
            oe = json.load(open(ORQ_EST, encoding="utf-8"))
        except Exception:
            oe = {}
        # novo round -> zera o relogio (senao da falso 'estagnacao' na virada)
        inicio = oe.get("inicio", "")
        if inicio and inicio != last_inicio:
            last_inicio = inicio
            last_camp_change = time.time()
        parado_s = int(time.time() - last_camp_change)
        resumo = oe.get("resumo", "")
        if resumo:
            print(f"  HB: FIM DE ROUND -> {resumo}")
        elif parado_s > 190:
            ativos = [f"{n}:[{i.get('status','')}]" for n, i in oe.get("devices", {}).items()
                      if i.get("status", "") not in ("conta_criada", "falhou", "falhou_prepare")]
            # so alerta se houver device ATIVO (senao e so a virada/fim)
            if ativos:
                print(f"  ALERTA ESTAGNACAO: IG sem mudanca ha {parado_s}s | ativos={ativos}")
    time.sleep(12)
