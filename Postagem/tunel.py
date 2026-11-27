"""
tunel.py — Túnel SSH local <-> cloudphone para acesso ADB.

Descoberta empírica: o adbInfo (na listagem) traz
  adbPort (local), adbPassword (SENHA SSH!), e command exemplificando:
  ssh s@<host> -p <porta_ssh> -L <adbPort>:localhost:1 -Nf

Este módulo abre o túnel via sshtunnel/paramiko usando essas credenciais.
- Se a porta local já está respondendo (túnel de outro processo), reutiliza.
- Servidores ativos ficam registrados para não serem coletados pelo GC.
- allow_agent/host_pkey_desconto desativados: autenticação é SENHA, e a
  chave id_ed25519 local tem passphrase (o aviso "Password is required for
  key ..." é ruído; aqui nem tentamos chave).
"""

from __future__ import annotations

import os
import socket
import time
from typing import Optional

from sshtunnel import SSHTunnelForwarder

_SERVIDORES: list[SSHTunnelForwarder] = []


def _porta_aberta(porta: int, host: str = "127.0.0.1", espera: float = 2.0) -> bool:
    fim = time.time() + espera
    while time.time() < fim:
        try:
            with socket.create_connection((host, porta), timeout=1.5):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def abrir_tunel(adb_info: dict) -> dict:
    """
    Garante túnel ativo conforme adbInfo. Retorna dict de contexto:
      {"serial": "127.0.0.1:<porta>", "porta": int, "novo": bool, "servidor": obj|None}
    Levanta RuntimeError se não conseguir.
    """
    porta = int(str(adb_info["adbPort"]).strip())
    serial = f"127.0.0.1:{porta}"

    if _porta_aberta(porta, espera=0.5):
        return {"serial": serial, "porta": porta, "novo": False, "servidor": None}

    # Exemplo de command:
    # ssh -oStrictHostKeyChecking=accept-new s@107.151.131.2 -p 1824 -L 62879:localhost:1 -Nf
    cmd = str(adb_info.get("command") or "")
    host_ssh, porta_ssh, user_ssh = None, None, "s"
    remoto_host, remoto_porta = "localhost", 1
    try:
        toks = cmd.split()
        for i, tok in enumerate(toks):
            if "@" in tok and host_ssh is None:
                user_ssh, host_ssh = tok.split("@", 1)
            if tok == "-p" and i + 1 < len(toks):
                porta_ssh = int(toks[i + 1])
            if tok == "-L" and i + 1 < len(toks):
                destino = toks[i + 1].split(":", 1)[1]  # <local>:<remoto_host>:<remota>
                partes = toks[i + 1].split(":")
                if len(partes) == 3:
                    remoto_host, remoto_porta = partes[1], int(partes[2])
    except Exception as exc:
        raise RuntimeError(f"command do adbInfo ilegivel: {cmd!r}") from exc
    if not host_ssh or not porta_ssh:
        raise RuntimeError(f"command do adbInfo sem host/porta ssh: {cmd!r}")

    senha = adb_info.get("adbPassword")
    if not senha:
        raise RuntimeError("adbInfo sem adbPassword (senha do tunel ssh)")

    srv = SSHTunnelForwarder(
        (host_ssh, porta_ssh),
        ssh_username=user_ssh,
        ssh_password=senha,
        remote_bind_address=(remoto_host, remoto_porta),
        local_bind_address=("127.0.0.1", porta),
        allow_agent=False,
        ssh_config_file=None,
        set_keepalive=15.0,
    )
    srv.start()
    # confirma que a porta local realmente entrou em LISTEN (bind pode falhar mudo)
    if not _porta_aberta(porta, espera=6.0):
        try:
            srv.stop()
        except Exception:
            pass
        srv = SSHTunnelForwarder(
            (host_ssh, porta_ssh),
            ssh_username=user_ssh,
            ssh_password=senha,
            remote_bind_address=(remoto_host, remoto_porta),
            local_bind_address=("127.0.0.1", porta),
            allow_agent=False,
            ssh_config_file=None,
            set_keepalive=15.0,
        )
        srv.start()
        if not _porta_aberta(porta, espera=6.0):
            try:
                srv.stop()
            except Exception:
                pass
            raise RuntimeError(f"tunel {serial} nao ficou ouvindo")
    if not srv.local_bind_ports:
        try:
            srv.stop()
        except Exception:
            pass
        raise RuntimeError(f"tunel {serial} nao abriu")
    _SERVIDORES.append(srv)
    return {"serial": serial, "porta": porta, "novo": True, "servidor": srv}


def abrir_da_listagem(registro_device: dict) -> dict:
    """Pega adbInfo do registro da listagem e abre o túnel."""
    adb = registro_device.get("adbInfo")
    if not isinstance(adb, dict) or not adb.get("adbPort"):
        raise RuntimeError("adbInfo ausente no registro (instancia desligada?)")
    return abrir_tunel(adb)


def contexto_salvo(sessao: dict) -> dict:
    """Mesma coisa, a partir dos campos persistidos pelo prepare em devices.json."""
    fake = {
        "adbPort": sessao["tunel_porta_local"],
        "adbPassword": sessao["tunel_senha"],
        "command": f"ssh s@{sessao['tunel_host']} -p {sessao['tunel_porta_ssh']} "
                   f"-L {sessao['tunel_porta_local']}:localhost:1 -Nf",
    }
    return abrir_tunel(fake)


ADB_EXE_DEFAULT = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"


def _matar_listener(porta: int):
    """Mata o processo que segura a porta local (tunel morto em LISTEN)."""
    import subprocess as _sp
    try:
        saida = _sp.run(["netstat", "-ano"], capture_output=True, text=True, timeout=15).stdout
        for linha in saida.splitlines():
            partes = linha.split()
            if len(partes) >= 5 and partes[0] == "TCP" and partes[1].endswith(f":{porta}") \
                    and partes[3] == "LISTENING":
                pid = int(partes[4])
                if pid == os.getpid():
                    # tunel deste processo: fecha pelos objetos (nao pode se matar)
                    for srv in list(_SERVIDORES):
                        try:
                            srv.stop()
                        except Exception:
                            pass
                    _SERVIDORES.clear()
                else:
                    _sp.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, timeout=15)
                time.sleep(0.8)
                return True
    except Exception:
        pass
    return False


def garantir_para_serial(serial: str, devices_json, adb_exe: str = ADB_EXE_DEFAULT) -> dict:
    """
    Chamado no início de recorder/create_account: acha o device pelo serial
    (adb_serial ou termina com ':<porta_local>'), reabre o túnel se morreu
    e roda adb connect. Retorna o dict do device. Lança RuntimeError se achar nada.
    """
    from pathlib import Path

    import json as _json
    import subprocess as _sp

    devs = _json.loads(Path(devices_json).read_text(encoding="utf-8"))
    alvo = None
    for dv in devs:
        porta_local = dv.get("tunel_porta_local")
        if dv.get("adb_serial") == serial or (
            porta_local and serial.rstrip().endswith(f":{porta_local}")
        ):
            alvo = dv
            break
    if alvo is None:
        raise RuntimeError(f"serial {serial} nao encontrado em {devices_json} — rode prepare.py")

    ctx = contexto_salvo(alvo)
    if ctx["novo"]:
        _sp.run([adb_exe, "connect", ctx["serial"]],
                capture_output=True, text=True, timeout=30)
    # saneia entradas adb órfãs (device offline) e poll até 'device'
    _sp.run([adb_exe, "disconnect", ctx["serial"]], capture_output=True, timeout=15)
    fim = time.time() + 40
    estado = "desconhecido"
    while time.time() < fim:
        _sp.run([adb_exe, "connect", ctx["serial"]], capture_output=True, timeout=15)
        teste = _sp.run([adb_exe, "-s", ctx["serial"], "shell", "echo", "."],
                        capture_output=True, text=True, timeout=12)
        estado = "device" if teste.returncode == 0 and "." in (teste.stdout or "") else "offline"
        if estado == "device":
            break
        # canal morto: a porta fica em LISTEN mas o adbd nao responde -> mata e reabre
        porta_local = int(ctx["serial"].split(":")[1])
        if _porta_aberta(porta_local, espera=0.8):
            _matar_listener(porta_local)
        if not _porta_aberta(porta_local, espera=1.0):
            try:
                abrir_tunel({"adbPort": ctx["porta"],
                             "adbPassword": alvo.get("tunel_senha"),
                             "command": f"ssh s@{alvo.get('tunel_host')} -p "
                                        f"{alvo.get('tunel_porta_ssh')} -L {ctx['porta']}:localhost:1 -Nf"})
            except Exception:
                pass
        time.sleep(1.5)
    if estado != "device":
        raise RuntimeError(f"{ctx['serial']} ficou '{estado}' apos reconnect")
    return alvo
