"""
estado_exec.py — Canal único de eventos para o painel.

etapa(msg) anexa em campanha_estado.json["log"] (ring de 120 linhas).
Usado por campanha, worker, create_account e limpar. Sobrevive a escritas
concorrentes razoáveis (último vence no merge, eventos curtos).
"""

from __future__ import annotations

import json
import time
from pathlib import Path

P = Path(__file__).resolve().parent / "campanha_estado.json"
CAP = 120


def etapa(msg: str, nivel: str = "info"):
    est = {}
    if P.exists():
        try:
            est = json.loads(P.read_text(encoding="utf-8"))
        except Exception:
            est = {}
    log = est.get("log") or []
    log.append({"ts": time.strftime("%H:%M:%S"), "nivel": nivel, "msg": msg})
    est["log"] = log[-CAP:]
    est["ultima_etapa_ts"] = time.strftime("%H:%M:%S")
    try:
        P.write_text(json.dumps(est, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)
