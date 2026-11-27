"""Atualiza devices.json com proxy ATUAL (user trocou no PhoneGrid)."""
import json
from pathlib import Path
from phonegrid import PhoneGrid

PASTA = Path(__file__).resolve().parent
pg = PhoneGrid()

# lista todas inst via API
lista = pg.listar()
if isinstance(lista, dict):
    lista = lista.get("dataList", lista.get("records", []))

# le devices.json atual (pra manter tunel/adb)
atuais = json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))
por_id = {d["id"]: d for d in atuais}

# atualiza proxy de cada
atualizadas = 0
for inst in lista:
    cid = inst.get("id")
    if cid not in por_id:
        continue
    px = inst.get("proxy") or {}
    novo_proxy_id = px.get("id") or ""
    atual_proxy_id = por_id[cid].get("proxy_id") or por_id[cid].get("proxyId") or ""
    if novo_proxy_id and novo_proxy_id != atual_proxy_id:
        print(f"{por_id[cid]['nome']}: proxy {atual_proxy_id} -> {novo_proxy_id} ({px.get('proxyName')})")
        por_id[cid]["proxy_id"] = novo_proxy_id
        por_id[cid]["proxyId"] = novo_proxy_id
        por_id[cid]["proxy_nome"] = px.get("proxyName", "")
        por_id[cid]["proxy_host"] = px.get("proxyIp", "")
        por_id[cid]["proxy_port"] = px.get("proxyPort", 0)
        por_id[cid]["proxy_exit_ip"] = px.get("exportIp", "")
        atualizadas += 1

# escreve de volta
(PASTA / "devices.json").write_text(json.dumps(list(por_id.values()), indent=2, ensure_ascii=False), encoding="utf-8")
print(f"\nTOTAL: {atualizadas} instancias com proxy trocada")
