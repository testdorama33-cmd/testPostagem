"""
campanha.py — Executor da campanha (lido pelo painel).

Garante por conta criada:
  1. device alvo LIGADO e IG aberto (prepare SO do device alvo)
  2. WIPE do Instagram (pm clear = cache+dados+login) ANTES de cada criacao
  3. senha RANDOMICA gerada do nome (senhas.py) — a efetivamente usada
     e registrada no .txt da pasta da persona
  4. se o IG expoe username final -> create_account.py ja grava
     contas/<Persona>/contas.txt

Modos:
  sequencial : 1 device, contas uma apos a outra
  paralelo   : True em cfg -> distribui tarefas entre TODOS os devices,
               um subprocesso trabalhador por device (worker_device.py)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import senhas
from estado_exec import etapa

PASTA = Path(__file__).resolve().parent
CFG = PASTA / "campanha.json"
ESTADO = PASTA / "campanha_estado.json"
HIST = PASTA / "campanha_historico.json"


def log_est(msg, item=None, pid=None):
    est = {}
    if ESTADO.exists():
        try:
            est = json.loads(ESTADO.read_text(encoding="utf-8"))
        except Exception:
            pass
    est["mensagem"] = msg
    est["timestamp"] = time.strftime("%H:%M:%S")
    if pid is not None:
        est["pid"] = pid
    if item:
        est.setdefault("itens", []).append(item)
    ESTADO.write_text(json.dumps(est, ensure_ascii=False), encoding="utf-8")
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def hist_hoje() -> list:
    hoje = time.strftime("%Y-%m-%d")
    if HIST.exists():
        try:
            return json.loads(HIST.read_text(encoding="utf-8")).get(hoje, [])
        except Exception:
            pass
    return []


def registrar_historico(email, nome, username, status, erro=""):
    hoje = time.strftime("%Y-%m-%d")
    dados = json.loads(HIST.read_text(encoding="utf-8")) if HIST.exists() else {}
    dados.setdefault(hoje, []).append({
        "hora": time.strftime("%H:%M:%S"), "email": email, "nome": nome,
        "username": username, "status": status, "erro": erro})
    HIST.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def preparar_device(device_nome: str) -> str | None:
    """Liga SOMENTE o device pedido, ajusta ADB/tunel. Retorna serial ou None."""
    import prepare as pp
    from phonegrid import criar_cliente
    devs = json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))
    dev = next((d for d in devs if d.get("nome") == device_nome), None)
    if not dev:
        log_est(f"device {device_nome} nao existe em devices.json")
        return None
    pg = criar_cliente()
    try:
        ok, msg = pp.preparar_dispositivo(pg, dev)
    except Exception as exc:
        ok, msg = False, f"{type(exc).__name__}: {exc}"
    (PASTA / "devices.json").write_text(
        json.dumps(devs, ensure_ascii=False, indent=2), encoding="utf-8")
    if not ok:
        log_est(f"prepare {device_nome} falhou: {msg}")
        return None
    return dev.get("adb_serial")


def validar_serial(device_nome: str) -> str | None:
    devs = json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))
    dev = next((d for d in devs if d.get("nome") == device_nome), None)
    return dev.get("adb_serial") if dev else None


def contar_ok_email(email: str) -> int:
    return sum(1 for x in hist_hoje() if x["email"].startswith(email.split("@")[0]) and x["status"] == "ok")


def criar_uma(device_nome: str, persona: dict, sufixo: str, email_base: str, usa_tag: bool) -> tuple[bool, str]:
    """Prepara+wipe+cria 1 conta. Devolve (ok, username_ou_erro)."""
    serial = preparar_device(device_nome)
    if not serial:
        return False, "prepare falhou"
    etapa(f"[{device_nome}] nuvem ligada, ADB pronto ({serial})", "ok")

    # WIPE antes de CADA conta (regra: cache+dados+login zerados)
    subprocess.run([sys.executable, "-u", str(PASTA / "limpar.py"), serial],
                   capture_output=True, text=True, timeout=300)
    etapa(f"wipe do Instagram feito (cache+dados+login zerados)")

    primeiro, sobrenome = persona["nome"].split()[0].lower(), persona["nome"].split()[-1].lower()
    # tag de alias: IG rejeita '.'/'_' dentro do +tag — só alfanumérico
    # inclui timestamp curto pra garantir alias unico em cada tentativa (aliases
    # queimados pelo IG nao podem ser reusados mesmo que a conta falhe depois)
    ts_tag = str(int(time.time()))[-5:]
    tag = re.sub(r"[^a-z0-9]", "", f"{primeiro}{sobrenome}{sufixo}{ts_tag}")
    email = (f"{email_base.split('@')[0]}+{tag}@{email_base.split('@')[1]}"
             if usa_tag else email_base)
    # senha: reaproveita a da mesma conta se o processo foi reiniciado no meio
    PEND = PASTA / "senhas_pendentes.json"
    pend = {}
    try:
        if PEND.exists():
            pend = json.loads(PEND.read_text(encoding="utf-8"))
    except Exception:
        pend = {}
    if pend.get(email):
        senha = pend[email]
        log_est(f"[{device_nome}] retomando com a senha ja usada nesta conta")
    else:
        senha = senhas.gerar(persona["nome"])
        pend[email] = senha
        PEND.write_text(json.dumps(pend, ensure_ascii=False, indent=1), encoding="utf-8")

    log_est(f"[{device_nome}] criando {persona['nome']} ({email}) senha gerada ****{senha[-3:]}")
    payload = json.dumps({"email": email, "senha": senha, "nome": persona["nome"],
                          "nascimento": persona.get("nascimento", "01/01/1998")})
    r = subprocess.run(
        [sys.executable, "-u", str(PASTA / "create_account.py"), serial, "--json", payload],
        cwd=str(PASTA), timeout=1500, capture_output=True, text=True)
    saida = (r.stdout or "") + (r.stderr or "")
    if r.returncode == 0:
        # username final está no .txt da persona (create_account salvou); melhor esforço:
        m = re.search(r"credenciais salvas em (\S+)/contas.txt", saida)
        pasta_persona = m.group(1) if m else ""
        user_final = ""
        txt = PASTA / "contas" / pasta_persona / "contas.txt"
        if txt.exists():
            ultimas = txt.read_text(encoding="utf-8").strip().splitlines()
            if ultimas:
                user_final = ultimas[-1].split("|")[2].strip()
        registrar_historico(email_base, persona["nome"], user_final, "ok")
        try:
            pend.pop(email, None)
            PEND.write_text(json.dumps(pend, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass
        log_est(f"CONTA OK [{device_nome}]: {persona['nome']} aka {user_final}",
                {"status": "ok", "nome": persona["nome"], "username": user_final})
        # pos-criacao: aplica foto perfil + bio + story CTA
        log_est(f"[{device_nome}] aplicando perfil (foto/bio/story)...")
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                          suffix=".json", delete=False) as tf:
            json.dump(persona, tf, ensure_ascii=False)
            persona_file = tf.name
        try:
            env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
            r2 = subprocess.run(
                [sys.executable, "-u", str(PASTA / "perfil_modelo.py"),
                 serial, "--persona-file", persona_file],
                cwd=str(PASTA), timeout=900, capture_output=True, text=True,
                env=env, encoding="utf-8", errors="replace")
            saida_perfil = (r2.stdout or "") + (r2.stderr or "")
            # extrai resultado do FIM
            m = re.search(r"\[FIM\]\s*(\{[^\n]+\})", saida_perfil)
            if m:
                resultado = json.loads(m.group(1))
                partes = [k for k, v in resultado.items() if v is True]
                log_est(f"[{device_nome}] perfil aplicado: {','.join(partes) or 'nada'}", "ok" if partes else "info")
            else:
                log_est(f"[{device_nome}] perfil: sem resultado parseavel (exit {r2.returncode})", "info")
        except subprocess.TimeoutExpired:
            log_est(f"[{device_nome}] perfil: timeout 15min - pulando", "info")
        except Exception as exc:
            log_est(f"[{device_nome}] perfil: {type(exc).__name__}: {exc}", "info")
        finally:
            try: os.unlink(persona_file)
            except Exception: pass
        return True, user_final
    if "rate_limit_ig" in saida:
        registrar_historico(email_base, persona["nome"], "", "rate_limit",
                            "IG pediu para aguardar")
        log_est(f"LIMITE do IG neste email ({email_base})",
                {"status": "rate_limit", "nome": persona["nome"]})
        return False, "rate_limit_ig"
    reg = registrar_historico(email_base, persona["nome"], "", "falha", f"exit {r.returncode}")
    log_est(f"FALHA [{device_nome}] {persona['nome']} (exit {r.returncode})",
            {"status": "falha", "nome": persona["nome"], "erro": f"exit {r.returncode}"})
    return False, f"exit {r.returncode}"


def main():
    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    email_base = cfg.get("email_selecionado") or cfg["emails"][0]["endereco"]
    info_email = next((e for e in cfg["emails"] if e["endereco"] == email_base), {})
    limite = int(info_email.get("limite_diario", 5))
    qtde = int(cfg.get("quantidade", 1))
    usa_tag = bool(cfg.get("usa_alias_com_tag", True))
    paralelo = bool(cfg.get("paralelo_todos_devices", False))
    intervalo = int(cfg.get("intervalo_entre_contas_min", 3)) * 60
    device_padrao = cfg.get("device", "CP-18")
    devices_all = [d.get("nome") for d in
                   json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))]

    personas = [p for p in cfg.get("personas", []) if p.get("nome")]
    if not personas:
        log_est("nenhuma persona configurada")
        return 1

    # monta lista de trabalhos: (persona, sufixo)
    tarefas = []
    for i in range(qtde):
        p = personas[i % len(personas)]
        rodada = (i // len(personas)) + 1
        sufixo = "" if qtde == 1 and len(personas) == 1 else f"{rodada:02d}{i % len(personas) + 1:02d}" if paralelo else f"{rodada:02d}"
        tarefas.append({"persona": p, "sufixo": sufixo})

    # persona unica + qtde > 1: varia nome/sobrenome por rodada (evita
    # 4 contas com o mesmo nome e o mesmo padrao de username)
    if len(personas) == 1 and qtde > 1:
        import usernames as _un
        base_p = personas[0]
        primeiros = ["Sarah", "Ana", "Julia", "Beatriz", "Larissa", "Camila"]
        sobrenomes = ["Medeiros", "Souza", "Oliveira", "Costa", "Ferreira", "Almeida"]
        nasc = base_p.get("nascimento", "17/02/2001")
        novos = [base_p]
        for i in range(1, qtde):
            novos.append({"nome": f"{primeiros[i % len(primeiros)]} {sobrenomes[i % len(sobrenomes)]}",
                          "nascimento": nasc, "senhas": base_p.get("senhas", "")})
        personas = novos
        log_est(f"personas variadas geradas: {[p['nome'] for p in personas]}")

    uso_ja = contar_ok_email(email_base)
    if uso_ja >= limite:
        log_est(f"email {email_base} ja usou {uso_ja}/{limite} hoje — nada a fazer")
        return 1
    tarefas = tarefas[: limite - uso_ja]
    log_est(f"campanha: {len(tarefas)} conta(s), email {email_base} ({uso_ja}/{limite} usados), "
            f"modo {'paralelo' if paralelo else 'sequencial'}")

    if paralelo and len(devices_all) >= 2:
        # divide circulo entre devices, um worker por device
        grupos = {dv: [] for dv in devices_all}
        for i, t in enumerate(tarefas):
            grupos[devices_all[i % len(devices_all)]].append(t)
        workers = []
        for dv, lista in grupos.items():
            if not lista:
                continue
            payload = json.dumps({"email_base": email_base, "usa_tag": usa_tag,
                                  "device": dv, "tarefas": lista})
            p = subprocess.Popen(
                [sys.executable, "-u", str(PASTA / "worker_device.py"), payload],
                cwd=str(PASTA),
                stdout=open(PASTA / "logs" / f"worker_{dv}.log", "ab"),
                stderr=subprocess.STDOUT)
            workers.append((dv, p))
            log_est(f"worker {dv} iniciado com {len(lista)} tarefa(s)")
        ok_total = 0
        for dv, p in workers:
            rc = p.wait()
            ok_total += max(0, rc)
        log_est(f"campanha paralela terminou: {ok_total} conta(s)")
        return 0

    # sequencial, com troca de email quando o IG limita
    fila_emails = [email_base] + [e["endereco"] for e in cfg.get("emails", [])
                                  if e["endereco"] != email_base]
    ok_total = 0
    for idx, t in enumerate(tarefas):
        tentou_todos = False
        while fila_emails and not tentou_todos:
            atual = fila_emails[0]
            ok, resultado = criar_uma(device_padrao, t["persona"], t["sufixo"], atual, usa_tag)
            if ok:
                ok_total += 1
                break
            if resultado == "rate_limit_ig":
                if len(fila_emails) > 1:
                    fila_emails.pop(0)
                    log_est(f"trocando de email: {atual} -> {fila_emails[0]} "
                            f"(limite do IG), tentando de novo")
                    continue
                log_est("todos os emails limitados; parando campanha")
                tentou_todos = True
                break
            # falha comum nao troca email
            break
        if not fila_emails:
            break
        if idx + 1 < len(tarefas):
            log_est(f"intervalo {intervalo//60}min...")
            time.sleep(intervalo)
    log_est(f"campanha terminou: {ok_total}/{len(tarefas)} conta(s) criada(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
