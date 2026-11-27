"""
preflight.py — Valida os 3 perfis alvo no schema REAL do PhoneGrid e escreve devices.json.

Schema descoberto empiricamente (v2, pós PROMPT 3):
- Lista: POST /api/cloudphone/page -> data.records[], campos: id (numérico!),
  envName, envStatus (2=off, 3=boot, 4=on), enableAdb, adbInfo|null, proxy{}, proxyId
- proxy{}: proxyId, proxyName, proxyIp, proxyPort, exportIp, proxyInfo(JSON c/ geo)
- adbInfo só popula quando a instância está LIGADA (por isso aceitamos null aqui)
- info() não inclui adbInfo; ADB vem da própria listagem

Seleção fixa: CP-18, nova, Yasmin (as 3 primeiras do painel, ordem do usuário).
Validação crítica: os 3 proxyId devem ser distintos entre si.
Leitura pura — unico side effect eh devices.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from phonegrid import criar_cliente

PASTA = Path(__file__).resolve().parent
ALVOS = ("CP-18", "nova", "Yasmin")
# Mapa de estado aprendido no experimento de boot:
ENV_STATUS = {1: "criando?", 2: "desligada", 3: "bootando", 4: "ligada"}


def _lista_de_records(data):
    pilha, items = [data], None
    while pilha and items is None:
        a = pilha.pop(0)
        if isinstance(a, list) and a and isinstance(a[0], dict):
            items = a
        elif isinstance(a, dict):
            pilha.extend(a.values())
        elif isinstance(a, list):
            pilha.extend(a)
    return items or []


def main() -> int:
    pg = criar_cliente()
    try:
        bruto = pg.listar()
    except Exception as exc:
        print(f"FALHA ao chamar listar(): {exc}")
        return 1

    (PASTA / "preflight_raw.json").write_text(
        json.dumps(bruto, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    records = _lista_de_records(bruto)
    print(f"[1] preflight_raw.json salvo — {len(records)} perfil(is)")

    # ---- [2] imprime todos, com nome/id/status reais -----------------------
    for it in records:
        st = ENV_STATUS.get(it.get("envStatus"), f"?{it.get('envStatus')}")
        print(f"    {str(it.get('envName')):22} id={it.get('id')}  status={st}")

    # ---- [3] seleção --------------------------------------------------------
    sel = [
        it for it in records
        if any(alvo.lower() == str(it.get("envName", "")).strip().lower() for alvo in ALVOS)
    ]
    print(f"[3] selecionados: {[it.get('envName') for it in sel]}")
    if len(sel) != 3:
        print(f"!! esperava 3 perfis, achei {len(sel)}. Ajuste ALVOS.")
        return 1

    # ---- [4/5] extrai proxy e estado por perfil -----------------------------
    dispositivos, ok_todos = [], True
    for it in sel:
        nome = it["envName"]
        proxy = it.get("proxy") or {}
        linha = {
            "id": str(it["id"]),
            "nome": nome,
            "proxy_id": proxy.get("id") or it.get("proxyId"),
            "proxy_nome": proxy.get("proxyName"),
            "proxy_host": proxy.get("proxyIp"),
            "proxy_port": proxy.get("proxyPort"),
            "proxy_exit_ip": proxy.get("exportIp"),
            "env_status": it.get("envStatus"),
            "enableAdb": bool(it.get("enableAdb")),
            "adb_host": None,   # dinamico por boot; prepare preenche
            "adb_port": None,
        }
        st = ENV_STATUS.get(linha["env_status"], "?")
        falta = [k for k in ("proxy_host", "proxy_port", "proxy_id") if not linha[k]]
        tag = "OK  " if not falta else "FALHA"
        print(f"    {nome}: {tag} proxy={linha['proxy_nome']} "
              f"({linha['proxy_host']}:{linha['proxy_port']}) exit={linha['proxy_exit_ip']} "
              f"estado={st} adb_flag={linha['enableAdb']}")
        if falta:
            ok_todos = False
        dispositivos.append(linha)

    # ---- [6] CRITICO: proxies distintos -------------------------------------
    print("\n=== VALIDACAO DE PROXIES (critica) ===")
    pids = [d["proxy_id"] for d in dispositivos]
    if len(set(pids)) != len(pids):
        ok_todos = False
        for i in range(len(dispositivos)):
            for j in range(i + 1, len(dispositivos)):
                if pids[i] == pids[j]:
                    print(f"  !! PROXIES IGUAIS: {dispositivos[i]['nome']} <-> "
                          f"{dispositivos[j]['nome']} (proxyId={pids[i]})")
    else:
        for d in dispositivos:
            print(f"  OK {d['nome']}: proxyId={d['proxy_id']} ({d['proxy_host']}:{d['proxy_port']})")

    # ---- [7] devices.json ---------------------------------------------------
    if not ok_todos:
        print("\nPREFLIGHT: FALHOU — devices.json NAO escrito.")
        return 1
    (PASTA / "devices.json").write_text(
        json.dumps(dispositivos, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n[7] devices.json escrito com {len(dispositivos)} dispositivo(s).")
    print("PREFLIGHT: TUDO OK — pode seguir para prepare.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
