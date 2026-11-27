"""orquestrador.py — cria contas IG em varias instancias PhoneGrid em paralelo.

- Roda create_account.py (SEM_PERFIL=1: so cria conta, nao configura perfil)
- Watchdog de ESTAGNACAO: se o log do device nao muda por N seg, mata e relanca
- Ao criar a conta (credenciais salvas), DESLIGA a instancia (economiza creditos)
- Loga tudo em orquestrador_estado.json (monitoravel) + orquestrador.log
- Pool de MAX_PARALELO instancias simultaneas

Uso:
    python orquestrador.py                      # 2 simultaneas, devices nao-usados
    python orquestrador.py 2 Sarah Jaqueline    # 2 simultaneas, nesses devices
    python orquestrador.py 3                     # 3 simultaneas, todos disponiveis
"""
from __future__ import annotations
import json, os, re, sys, time, subprocess, threading, random
from pathlib import Path
from datetime import datetime, date, timedelta

def gerar_nascimento():
    """Data de nascimento aleatoria, idade >18 e <=30 anos (sempre maior de idade)."""
    dias = random.randint(int(18 * 365.25) + 2, int(30 * 365.25))
    n = date.today() - timedelta(days=dias)
    return n.strftime("%d/%m/%Y")

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))
import senhas
import prepare as pp
from phonegrid import criar_cliente

PYEXE = sys.executable
CFG = PASTA / "campanha.json"
DEVICES_JSON = PASTA / "devices.json"
EST_JSON = PASTA / "orquestrador_estado.json"
LOG_FILE = PASTA / "orquestrador.log"
HEARTBEAT = PASTA / "orq_heartbeat.txt"  # epoch atualizado a cada 30s (supervisor checa hang)

# ----- parametros de robustez -----
# create_account.py tem RETENTATIVAS_PASSO=6 internas (retomam sem pm clear).
# O datepicker sozinho leva ~5min com retries, entao timeout precisa ser generoso.
ESTAGNACAO_MAX = 200      # seg sem ESCRITA no device log = travamento real -> mata
                          # (u2 trava no onboarding pos-username; conta ja salva antes,
                          #  entao estagnar e OK: conta_salva() confirma e desliga.
                          #  200 > maior gap do datepicker observado (119s) com margem)
TIMEOUT_TENTATIVA = 2400  # seg max por tentativa (40min: cobre varias retentativas internas)
MAX_RETRY = 3             # vezes que o orquestrador relanca create_account (pm clear)
PAUSA_ENTRE_RETRY = 8     # seg
COOLDOWN_PROXY = (30, 55) # seg: espaca signups na MESMA proxy antes de liberar (so no modo
                          # estrito; a instancia ja esta desligada aqui -> nao gasta credito)

# ----- estado compartilhado (monitoravel) -----
_lock = threading.Lock()
_estado = {"inicio": "", "max_paralelo": 0, "devices": {}, "resumo": ""}
_email_idx = 0
_proxy_next = {}   # proxyId -> epoch em que a proxima criacao na MESMA proxy pode comecar

# offsets (seg) de escalonamento quando 2+ instancias da MESMA proxy criam juntas:
# a 1a comeca agora, a proxima +offset, etc. (parece 2 aparelhos em tempos diferentes).
# curtos de proposito (max 1 min) p/ nao atrasar a criacao.
STAGGER_MESMA_PROXY = [0, 15, 25, 40, 55]

_EMAIL_IDX_FILE = PASTA / ".email_idx"
def proximo_email_base(cfg):
    """Intercala emails do painel (round-robin) PERSISTIDO em disco — assim
    cada processo novo continua de onde o anterior parou (user pediu)."""
    global _email_idx
    emails = [e["endereco"] for e in cfg.get("emails", []) if e.get("endereco")]
    if not emails:
        return cfg.get("email_selecionado") or "carretafuracao994@gmail.com"
    with _lock:
        try:
            _email_idx = int(_EMAIL_IDX_FILE.read_text(encoding="utf-8").strip())
        except Exception:
            pass
        base = emails[_email_idx % len(emails)]
        _email_idx += 1
        try:
            _EMAIL_IDX_FILE.write_text(str(_email_idx), encoding="utf-8")
        except Exception:
            pass
    return base

def _mapear_proxies(pg):
    """{id_device(str): proxyId(str)} a partir da listagem do PhoneGrid."""
    try:
        data = pg.listar()
    except Exception:
        return {}
    pilha, items = [data], None
    while pilha and items is None:
        a = pilha.pop(0)
        if isinstance(a, list) and a and isinstance(a[0], dict):
            items = a
        elif isinstance(a, dict):
            pilha.extend(a.values())
        elif isinstance(a, list):
            pilha.extend(a)
    return {str(it.get("id")): str(it.get("proxyId")) for it in (items or [])}

def _agora():
    return datetime.now().strftime("%H:%M:%S")

def _bater_heartbeat():
    """Thread daemon: prova de que o processo do orquestrador esta VIVO e girando.
    O supervisor mata+relanca se este arquivo ficar velho (processo travado)."""
    while True:
        try:
            HEARTBEAT.write_text(str(int(time.time())), encoding="utf-8")
        except Exception:
            pass
        time.sleep(30)

def log_orq(device, msg, nivel="info"):
    linha = f"{_agora()} [{nivel}] [{device}] {msg}"
    with _lock:
        try:
            with LOG_FILE.open("a", encoding="utf-8") as f:
                f.write(linha + "\n")
        except Exception:
            pass
        d = _estado["devices"].setdefault(device, {"status": "", "ultimo": "", "ts": "", "tentativa": 0})
        d["ultimo"] = msg
        d["ts"] = _agora()
        d["nivel"] = nivel
        try:
            EST_JSON.write_text(json.dumps(_estado, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    print(linha, flush=True)

def set_status(device, status):
    with _lock:
        d = _estado["devices"].setdefault(device, {})
        d["status"] = status
        try:
            EST_JSON.write_text(json.dumps(_estado, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

# ----- helpers de conta -----
def carregar_cfg():
    return json.loads(CFG.read_text(encoding="utf-8"))

def gerar_email_senha(persona, email_base, usa_tag):
    primeiro = persona["nome"].split()[0].lower()
    sobrenome = persona["nome"].split()[-1].lower()
    ts_tag = str(int(time.time() * 100))[-6:]
    tag = re.sub(r"[^a-z0-9]", "", f"{primeiro}{sobrenome}{ts_tag}")
    if usa_tag:
        email = f"{email_base.split('@')[0]}+{tag}@{email_base.split('@')[1]}"
    else:
        email = email_base
    senha = senhas.gerar(persona["nome"])
    return email, senha

def _email_em_arquivo(persona_nome, email, arquivo):
    import midias
    txt = PASTA / "contas" / midias.slug_persona(persona_nome) / arquivo
    if not txt.exists():
        return False
    conteudo = txt.read_text(encoding="utf-8")
    m = re.match(r"^[^+]+\+([^@]+)@", email)  # alias apos o +
    tag = m.group(1) if m else email
    return tag in conteudo

def conta_salva(persona_nome, email):
    """True se a conta CONFIRMADA (chegou no feed/perfil) esta em contas.txt."""
    return _email_em_arquivo(persona_nome, email, "contas.txt")

def conta_pendente(persona_nome, email):
    """True se o username foi aceito mas a criacao NAO foi confirmada (contas_pendentes.txt).
    So aceitar o username nao garante que a conta realmente terminou de criar."""
    return _email_em_arquivo(persona_nome, email, "contas_pendentes.txt")

def desligar_instancia(pg, cid, nome):
    try:
        pg.power(cid, False)
        log_orq(nome, "instancia DESLIGADA (economiza creditos)", "ok")
    except Exception as e:
        log_orq(nome, f"falha ao desligar instancia: {e}", "erro")

# ----- watchdog + execucao -----
def rodar_create_account_com_watchdog(nome, serial, payload, device_log):
    """Spawn create_account.py com SEM_PERFIL=1. Mata se estagnar ou estourar timeout.
    Retorna 'ok' | 'timeout' | 'estagnou' | 'erro'."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "SEM_PERFIL": "1"}
    proc = subprocess.Popen(
        [PYEXE, "-u", str(PASTA / "create_account.py"), serial, "--json", payload],
        cwd=str(PASTA), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    inicio = time.time()
    log_path = Path(device_log)
    ult_mtime = log_path.stat().st_mtime if log_path.exists() else 0
    ult_mudanca = time.time()
    motivo = "ok"

    while True:
        rc = proc.poll()
        if rc is not None:
            motivo = "ok" if rc == 0 else "erro"
            break
        # timeout hard
        if time.time() - inicio > TIMEOUT_TENTATIVA:
            motivo = "timeout"
            break
        # watchdog estagnacao: device log parou de crescer?
        try:
            mt = log_path.stat().st_mtime if log_path.exists() else ult_mtime
        except Exception:
            mt = ult_mtime
        if mt != ult_mtime:
            ult_mtime = mt
            ult_mudanca = time.time()
        if time.time() - ult_mudanca > ESTAGNACAO_MAX:
            motivo = "estagnou"
            break
        time.sleep(5)

    if motivo != "ok":
        # mata o subprocess e qualquer filho
        try:
            proc.kill()
        except Exception:
            pass
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, timeout=15)
        except Exception:
            pass
    return motivo

def criar_conta_no_device(pg, dev, cfg):
    nome = dev["nome"]
    cid = dev["id"]
    persona = cfg["personas"][0]
    usa_tag = bool(cfg.get("usa_alias_com_tag", True))

    set_status(nome, "preparando")
    log_orq(nome, "preparando instancia (ligar + tunel ADB)...")
    try:
        ok, msg = pp.preparar_dispositivo(pg, dev)
    except Exception as e:
        ok, msg = False, f"{type(e).__name__}: {e}"
    # persiste devices.json (serial/tunel atualizados)
    try:
        todos = json.loads(DEVICES_JSON.read_text(encoding="utf-8"))
        for i, d in enumerate(todos):
            if str(d.get("id")) == str(cid):
                todos[i] = dev
        DEVICES_JSON.write_text(json.dumps(todos, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    if not ok:
        log_orq(nome, f"prepare falhou: {msg}", "erro")
        set_status(nome, "falhou_prepare")
        desligar_instancia(pg, cid, nome)
        return False

    serial = dev["adb_serial"]
    device_log = PASTA / "logs" / f"{serial.replace(':', '_')}.log"
    log_orq(nome, f"instancia pronta ({serial})", "ok")

    for tentativa in range(1, MAX_RETRY + 1):
        with _lock:
            _estado["devices"].setdefault(nome, {})["tentativa"] = tentativa
        # limpa flags de verificacao humana / rate limit / finalizar notif
        try:
            (PASTA / "verificacao_humana" / f"{serial.replace(':', '_')}.flag").unlink()
        except Exception:
            pass
        try:
            (PASTA / "rate_limit" / f"{serial.replace(':', '_')}.flag").unlink()
        except Exception:
            pass
        try:
            (PASTA / "finalizar_notificacao" / f"{serial.replace(':', '_')}.flag").unlink()
        except Exception:
            pass
        # (create_account.py ja faz am force-stop + pm clear internamente)
        email_base = proximo_email_base(cfg)  # intercala emails do painel
        email, senha = gerar_email_senha(persona, email_base, usa_tag)
        nasc = gerar_nascimento()
        payload = json.dumps({"email": email, "senha": senha,
                              "nome": persona["nome"],
                              "nascimento": nasc})
        set_status(nome, f"criando (tent {tentativa})")
        log_orq(nome, f"tentativa {tentativa}: criando conta {email} (nasc {nasc})")

        motivo = rodar_create_account_com_watchdog(nome, serial, payload, device_log)

        # resultado do attempt (independente do exit): CONFIRMADA (chegou no feed) >
        # PENDENTE (so username aceito, finalizacao nao confirmada) > falha
        confirmada = conta_salva(persona["nome"], email)
        pendente = conta_pendente(persona["nome"], email)
        flag_vh = PASTA / "verificacao_humana" / f"{serial.replace(':', '_')}.flag"

        flag_rl = PASTA / "rate_limit" / f"{serial.replace(':', '_')}.flag"
        if flag_rl.exists():
            # IG rate-limitou essa proxy hoje: desliga e PARA (nao retenta)
            log_orq(nome, f"RATE LIMIT na proxy: desligando {email}", "erro")
            set_status(nome, "rate_limit")
            desligar_instancia(pg, cid, nome)
            return False

        if (confirmada or pendente) and flag_vh.exists():
            # selfie/verificacao humana: conta existe, usuario pediu p/ DESLIGAR
            # (economiza creditos — ele liga manual depois p/ fazer a selfie)
            log_orq(nome, f"CONTA aguardando VERIFICACAO HUMANA (selfie): {email} — DESLIGANDO (voce liga depois)", "ok")
            set_status(nome, "conta_criada_verificar")
            desligar_instancia(pg, cid, nome)
            return True

        flag_fn = PASTA / "finalizar_notificacao" / f"{serial.replace(':', '_')}.flag"
        if (confirmada or pendente) and flag_fn.exists():
            # Chegou na tela de permissoes notificacao+contatos. Usuario pediu
            # p/ considerar criada aqui e desligar — ele finaliza manual as 2
            # permissoes. Instancia FICA LIGADA p/ ele terminar sem religar.
            log_orq(nome, f"CONTA CRIADA na tela notificacoes: {email} — INSTANCIA LIGADA p/ voce terminar (recusar/aceitar notif+contatos)", "ok")
            set_status(nome, "conta_finalizar_notif")
            # dispara alarme pro user ouvir (ele pediu)
            try:
                import subprocess as _sp
                _ps1 = PASTA / "alarme_selfie.ps1"
                if _ps1.exists():
                    _sp.Popen(["powershell", "-ExecutionPolicy", "Bypass",
                               "-WindowStyle", "Hidden", "-File", str(_ps1),
                               "-ciclos", "3"],
                              creationflags=0x00000008)  # DETACHED_PROCESS
            except Exception:
                pass
            return True
        if confirmada:
            log_orq(nome, f"CONTA CONFIRMADA (chegou no feed): {email} (motivo saida: {motivo})", "ok")
            set_status(nome, "conta_criada")
            desligar_instancia(pg, cid, nome)
            return True
        if pendente:
            # username aceito mas finalizacao NAO confirmada: NAO re-tenta (a conta
            # provavelmente existe) mas tambem NAO afirmo que terminou. Desliga.
            log_orq(nome, f"CONTA PENDENTE (username aceito, finalizacao NAO confirmada): {email}", "erro")
            set_status(nome, "conta_pendente")
            desligar_instancia(pg, cid, nome)
            return True

        log_orq(nome, f"tentativa {tentativa} sem conta (motivo: {motivo})", "erro")
        # religa instancia pra proxima tentativa (tunel pode ter caido)
        if tentativa < MAX_RETRY:
            time.sleep(PAUSA_ENTRE_RETRY)
            try:
                pp.preparar_dispositivo(pg, dev)
                serial = dev["adb_serial"]
                device_log = PASTA / "logs" / f"{serial.replace(':', '_')}.log"
            except Exception as e:
                log_orq(nome, f"re-prepare falhou: {e}", "erro")

    log_orq(nome, "FALHOU em todas as tentativas", "erro")
    set_status(nome, "falhou")
    desligar_instancia(pg, cid, nome)
    return False

# ----- pool -----
def worker(fila, pg, cfg, resultados, proxy_locks, uma_por_proxy):
    while True:
        dev = None
        lk = None
        with _lock:
            if not fila:
                return
            if uma_por_proxy:
                # modo estrito (opcao do painel): 1 conta por proxy ao mesmo tempo
                for i, d in enumerate(fila):
                    cand = proxy_locks.get(str(d.get("proxyId")))
                    if cand is None or cand.acquire(blocking=False):
                        dev = fila.pop(i)
                        lk = cand
                        break
            else:
                dev = fila.pop(0)   # modo normal: todas em paralelo
        if dev is None:
            time.sleep(5)  # proxies das restantes ocupadas; espera liberar
            continue
        nome = dev["nome"]
        pid = str(dev.get("proxyId"))
        try:
            if not uma_por_proxy:
                # stagger: so espera se a MESMA proxy ja esta criando/agendada agora.
                # proxy diferente -> comeca na hora (todas em paralelo = mais contas).
                with _lock:
                    agora = time.time()
                    inicio = max(agora, _proxy_next.get(pid, 0))
                    espera = inicio - agora
                    _proxy_next[pid] = inicio + random.choice(STAGGER_MESMA_PROXY[1:])
                if espera > 0:
                    log_orq(nome, f"mesma proxy ativa: escalona inicio em {espera:.0f}s", "info")
                    time.sleep(espera)
            ok = criar_conta_no_device(pg, dev, cfg)
            resultados[nome] = "ok" if ok else "falhou"
            if uma_por_proxy and ok and lk is not None:
                esp = random.uniform(*COOLDOWN_PROXY)
                log_orq(nome, f"cooldown proxy {esp:.0f}s antes de liberar", "info")
                time.sleep(esp)  # espaca o proximo signup na mesma proxy
        except Exception as e:
            log_orq(nome, f"ERRO fatal no worker: {type(e).__name__}: {e}", "erro")
            resultados[nome] = "erro"
        finally:
            if lk is not None:
                lk.release()

def main():
    argv = sys.argv[1:]
    max_paralelo = 2
    nomes_alvo = []
    if argv:
        if argv[0].isdigit():
            max_paralelo = int(argv[0])
            nomes_alvo = argv[1:]
        else:
            nomes_alvo = argv

    cfg = carregar_cfg()
    todos = json.loads(DEVICES_JSON.read_text(encoding="utf-8"))

    # devices ja com conta criada (nao mexer): le contas.txt pra ver quais serials ja usados?
    # simplificacao: usa nomes_alvo se dado, senao todos exceto os 3 "originais" ja testados
    if nomes_alvo:
        fila = [d for d in todos if d["nome"] in nomes_alvo]
    else:
        fila = list(todos)

    uma_por_proxy = bool(cfg.get("uma_conta_por_proxy", False))  # opcao do painel (off=paralelo)

    threading.Thread(target=_bater_heartbeat, daemon=True).start()  # vivo-check p/ supervisor
    pg = criar_cliente()
    # mapeia a proxy de cada device (p/ stagger na mesma proxy / modo estrito)
    proxy_de = _mapear_proxies(pg)
    for d in fila:
        d["proxyId"] = proxy_de.get(str(d["id"]))
    proxy_locks = {str(d.get("proxyId")): threading.Lock() for d in fila}
    n_proxies = len(set(str(d.get("proxyId")) for d in fila))

    _estado["inicio"] = _agora()
    _estado["max_paralelo"] = max_paralelo
    modo = "1-conta-por-proxy (estrito)" if uma_por_proxy else "paralelo + stagger mesma-proxy"
    log_orq("ORQ", f"iniciando: {len(fila)} device(s), {max_paralelo} simultaneo(s), "
                   f"{n_proxies} proxy(s), modo={modo}", "ok")
    log_orq("ORQ", f"fila: {[d['nome'] for d in fila]}")

    resultados = {}
    threads = []
    for _ in range(min(max_paralelo, len(fila))):
        t = threading.Thread(target=worker,
                             args=(fila, pg, cfg, resultados, proxy_locks, uma_por_proxy),
                             daemon=True)
        t.start()
        threads.append(t)
        time.sleep(random.uniform(2, 5))  # jitter no arranque das threads
    for t in threads:
        t.join()

    # resumo HONESTO por status real (confirmada = chegou no feed; pendente = so username)
    devs = {n: i for n, i in _estado.get("devices", {}).items() if n != "ORQ"}
    conf = sum(1 for i in devs.values() if i.get("status") == "conta_criada")
    verif = sum(1 for i in devs.values() if i.get("status") == "conta_criada_verificar")
    pend = sum(1 for i in devs.values() if i.get("status") == "conta_pendente")
    fal = sum(1 for i in devs.values() if i.get("status") in ("falhou", "falhou_prepare"))
    resumo = (f"TERMINOU: {conf} CONFIRMADA(s), {pend} pendente(s), {verif} selfie, "
              f"{fal} falha(s) de {len(resultados)} | {resultados}")
    with _lock:
        _estado["resumo"] = resumo
        EST_JSON.write_text(json.dumps(_estado, ensure_ascii=False), encoding="utf-8")
    log_orq("ORQ", resumo, "ok")
    return 0

if __name__ == "__main__":
    sys.exit(main())
