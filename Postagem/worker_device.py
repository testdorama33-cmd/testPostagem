"""worker_device.py — Executa um subconjunto de tarefas num único device (modo paralelo).

Chamado por campanha.py: payload JSON em argv[1]:
  {"email_base":..., "usa_tag":true, "device":"CP-18", "tarefas":[{"persona":{...},"sufixo":"0101"}]}
Exit code = nº de contas criadas com sucesso.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from campanha import criar_uma, log_est

INTERVALO = 60  # entre contas no mesmo device (1 min; o wipe já espaça)


def main() -> int:
    cfg = json.loads(sys.argv[1])
    ok_total = 0
    for i, t in enumerate(cfg["tarefas"]):
        ok, resultado = criar_uma(cfg["device"], t["persona"], t["sufixo"],
                                  cfg["email_base"], cfg.get("usa_tag", True))
        ok_total += 1 if ok else 0
        if i + 1 < len(cfg["tarefas"]) and ok:
            time.sleep(INTERVALO)
    log_est(f"[{cfg['device']}] worker terminou: {ok_total} conta(s)")
    return ok_total


if __name__ == "__main__":
    sys.exit(main())
