"""
prepare.py — Liga as instâncias, garante ADB, conecta, checa Instagram e abre o app.

Schema real (v2):
- envStatus: 2=desligada, 3=bootando, 4=ligada  (na LISTAGEM /page)
- adbInfo (na LISTAGEM, so quando ligada): adbIp (" localhost", com espaco),
  adbPort (string, DINAMICO por boot), adbPassword, command (tunel ssh do proprio app)
- O tunel SSH o PhoneGrid monta sozinho; do nosso lado basta
  adb connect 127.0.0.1:<porta>

Fluxo por dispositivo, em sequencia. Polling only, log em prepare.log,
codigo 1 se qualquer um falhar, porem processa todos.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
from pathlib import Path

from phonegrid import criar_cliente
from tunel import abrir_da_listagem

PASTA = Path(__file__).resolve().parent
ADB_EXE = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"
PKG = "com.instagram.android"
DEVICES = PASTA / "devices.json"

ENV_LIGADA = 4          # envStatus 4 = ligada (2=off, 3=boot)
T_LIGAR = 180
POLL_LIGAR = 5
T_ADB_INFO = 90         # adbInfo aparecer na listagem
POLL_ADB = 3
T_CONECTAR = 60         # adb connect ficar "device"
POLL_CONECTAR = 3
T_INSTALAR = 300
POLL_INSTALAR = 10

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(PASTA / "prepare.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("prepare")


# --------------------------------------------------------------------------- #

def pegar_da_listagem(pg, cid: str) -> dict | None:
    """Registro completo do device na /page (onde moram envStatus e adbInfo)."""
    data = pg.listar()
    pilha, items = [data], None
    while pilha and items is None:
        a = pilha.pop(0)
        if isinstance(a, list) and a and isinstance(a[0], dict):
            items = a
        elif isinstance(a, dict):
            pilha.extend(a.values())
        elif isinstance(a, list):
            pilha.extend(a)
    for it in items or []:
        if str(it.get("id")) == str(cid):
            return it
    return None


def rodar_adb(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run([ADB_EXE, *args], capture_output=True, text=True, timeout=timeout)


def poll(intervalo: float, timeout: float, fn):
    fim = time.time() + timeout
    while time.time() < fim:
        try:
            r = fn()
        except Exception:
            r = None
        if r:
            return r
        time.sleep(intervalo)
    return None


def tem_pacote(pg, cid: str) -> bool:
    try:
        apps = pg.apps_instalados(cid)
    except Exception as exc:
        log.warning(f"  apps_instalados erro: {type(exc).__name__}")
        return False
    return PKG in json.dumps(apps)


# --------------------------------------------------------------------------- #

def preparar_dispositivo(pg, dev: dict) -> tuple[bool, str]:
    nome, cid = dev["nome"], dev["id"]

    # 1) ligar e esperar envStatus==4
    reg = pegar_da_listagem(pg, cid)
    estado = (reg or {}).get("envStatus")
    if estado != ENV_LIGADA:
        log.info(f"[{nome}] powerOn (estado atual={estado})")
        pg.power(cid, True)
        ligou = poll(POLL_LIGAR, T_LIGAR, lambda: (
            (pegar_da_listagem(pg, cid) or {}).get("envStatus") == ENV_LIGADA
        ))
        if not ligou:
            reg = pegar_da_listagem(pg, cid) or {}
            return False, f"nao chegou a envStatus=4 em {T_LIGAR}s (ficou {reg.get('envStatus')})"
    else:
        log.info(f"[{nome}] ja ligada")
    log.info(f"[{nome}] ligada")

    # 2) garantir ADB habilitado (idempotente)
    if not (reg or {}).get("enableAdb"):
        pg.adb([cid], True)
    # adbInfo aparece na propria listagem quanto ligada+habilitada
    got = poll(POLL_ADB, T_ADB_INFO, lambda: (
        ((pegar_da_listagem(pg, cid) or {}).get("adbInfo") or {}).get("adbPort")
    ))
    if not got:
        return False, f"adbInfo nao apareceu em {T_ADB_INFO}s"
    adb_info = (pegar_da_listagem(pg, cid) or {}).get("adbInfo")
    porta = str(adb_info["adbPort"]).strip()
    serial = f"127.0.0.1:{porta}"
    log.info(f"[{nome}] ADB tunel pronto: {serial} (expira {adb_info.get('expireTime')})")

    # 3) abrir o tunel SSH (porta local) e so entao adb connect
    tunel_ctx = abrir_da_listagem({"adbInfo": adb_info})
    log.info(f"[{nome}] tunel SSH {'aberto' if tunel_ctx['novo'] else 'reutilizado'}: {tunel_ctx['serial']}")

    conectado = False
    fim = time.time() + T_CONECTAR
    ultima_saida = ""
    while time.time() < fim:
        r = rodar_adb("connect", serial)
        ultima_saida = ((r.stdout or "") + (r.stderr or "")).strip()
        devs = rodar_adb("devices").stdout or ""
        for linha in devs.splitlines()[1:]:
            partes = linha.split()
            if len(partes) >= 2 and partes[0].endswith(f":{porta}") and partes[1] == "device":
                conectado = True
                break
        if conectado:
            break
        time.sleep(POLL_CONECTAR)
    if not conectado:
        return False, f"adb connect nao ficou 'device' em {T_CONECTAR}s (ultima: {ultima_saida!r})"
    log.info(f"[{nome}] adb devices confirma '{serial}  device'")

    # persiste dados do tunel para recorder/create_account usarem depois
    import re as _re
    m = _re.search(r"@([\d\.]+)\s+-p\s+(\d+)", str(adb_info.get("command") or ""))
    dev["adb_serial"] = serial
    dev["tunel_host"] = m.group(1) if m else "107.151.131.2"
    dev["tunel_porta_ssh"] = int(m.group(2)) if m else 1824
    dev["tunel_porta_local"] = int(porta)
    dev["tunel_senha"] = adb_info.get("adbPassword")
    dev["tunel_expira"] = adb_info.get("expireTime")

    # 4) Instagram
    if tem_pacote(pg, cid):
        log.info(f"[{nome}] {PKG} ja instalado")
    else:
        log.info(f"[{nome}] instalando {PKG}")
        pg.instalar(cid, PKG)
        if not poll(POLL_INSTALAR, T_INSTALAR, lambda: tem_pacote(pg, cid)):
            return False, f"{PKG} nao apareceu em {T_INSTALAR}s apos install"
        log.info(f"[{nome}] {PKG} instalado")

    # 5) abrir app
    pg.start_app(cid, PKG)
    log.info(f"[{nome}] start_app ok")

    # atualiza devices.json com o serial desta sessao
    dev["adb_host"], dev["adb_port"] = "127.0.0.1", int(porta)
    return True, "ok"


def main() -> int:
    if not DEVICES.exists():
        log.error("devices.json ausente — rode preflight.py antes.")
        return 1
    devices = json.loads(DEVICES.read_text(encoding="utf-8"))
    pg = criar_cliente()

    falhas = []
    for dev in devices:
        try:
            ok, motivo = preparar_dispositivo(pg, dev)
        except Exception as exc:
            ok, motivo = False, f"excecao: {type(exc).__name__}: {exc}"
            log.exception(f"[{dev.get('nome')}] erro inesperado")
        if ok:
            log.info(f"[{dev['nome']}] RESULTADO: OK")
        else:
            log.error(f"[{dev['nome']}] RESULTADO: FALHA — {motivo}")
            falhas.append((dev["nome"], motivo))

    # grava os seriais da sessao de volta no devices.json
    DEVICES.write_text(json.dumps(devices, ensure_ascii=False, indent=2), encoding="utf-8")

    log.info("=" * 56)
    log.info(f"RESUMO: {len(devices) - len(falhas)} ok, {len(falhas)} falha(s) de {len(devices)}")
    for nome, motivo in falhas:
        log.info(f"  FALHOU {nome}: {motivo}")
    return 0 if not falhas else 1


if __name__ == "__main__":
    sys.exit(main())
