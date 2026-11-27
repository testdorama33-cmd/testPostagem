"""
create_account.py — Fluxo de CADASTRO automatizado do Instagram (âncoras reais).

Uso:
    python create_account.py <serial> --json '{"email":..., "senha":..., "nome":..., "nascimento":"dd/mm/aaaa", "email_token_hint":"fcarreta986"}'
    python create_account.py <serial> <email> <senha> <nome> [nascimento dd/mm/aaaa]

Ancoras derivadas dos dumps reais (dumps/referencia_sarah01) — o Instagram
 nao expoe resource-id nos widgets proprios; todas as ancoras sao
 content-desc/text estaveis da UI pt-BR.

Pipeline detectado:
  login[Criar nova conta] -> telefone[Cadastrar-se com o email]
  -> email[Email + Avançar] -> codigo[EditText + Avançar] (codigo via Gmail)
  -> senha[Senha + Avançar] -> nascimento[picker 3x + OK] -> nome[Nome completo]
  -> username[SUGESTAO/AceitaTenta] -> Concordo -> permissoes(PERMITIR/
    NÃO PERMITIR) -> foto[Pular] -> amigos[Não, pular] -> contatos[Pular]
  -> perfil (fim)
Usuario: quando 'Esse nome de usuário não está disponível' / error, alterna
proximo candidato de usernames.py (ate 6 tentativas).
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import uiautomator2 as u2

import uidump
import usernames
from uidump import achar, carregar_conteudo, clicar
PASTA = Path(__file__).resolve().parent
PKG = "com.instagram.android"
ADB_EXE = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"

TEMPO_ANCORA = 25.0
POLL = 0.3
RETENTATIVAS_PASSO = 6
MAX_USER_TENTATIVAS = 6

# o dump devolve acento quebrado ("n�o est� dispon�vel"), entao casamos
# fragmentos sem acento/ASCII e o texto "disponivel"/"taken"
ERR_USERNAME = ["dispon", "disp?", "taken", "inv?lido", "inválido", "já está em uso",
                "em uso", "ocupado"]


def erro_username(xml: str) -> bool:
    b = (xml or "").lower()
    if "dispon" in b:
        return True
    return any(e.lower() in b for e in ERR_USERNAME)


def sugestoes_username(xml: str):
    """Usernames que o IG ofereceu como livres (linha com check verde)."""
    achados = []
    for m in re.finditer(r"<node[^>]*?/?>", xml or ""):
        f = m.group(0)
        if 'clickable="true"' not in f:
            continue
        t = ((re.search(r'text="([^"]*)"', f) or [None, ""])[1] or
             (re.search(r'content-desc="([^"]*)"', f) or [None, ""])[1]).strip()
        if not t or " " in t or "@" in t:
            continue
        t = t.split(",")[0].strip()
        if not re.fullmatch(r"[A-Za-z0-9._]{5,30}", t):
            continue
        if t.lower() in ("voltar", "pular", "fechar", "cancelar",
                         "enviar", "entrar", "proximo", "seguir"):
            continue
        achados.append(t)
    return achados

_serial_global = None  # setado no main(); usado pelo fallback de visão
_FATOR = 1.0  # default seguro: recalculado por _calc_fator() no inicio
_TELA_CACHE = None  # (larg, alt) da tela: cache do wm size p/ _tap_arvore


def _tela_dim(d):
    """(largura, altura) da tela em pixels (p/ tocar no scrim/escuro)."""
    out = _pg_shell(getattr(d, "serial", None) or _serial_global,
                    ["shell", "wm size"], timeout=20) or ""
    m = re.search(r"(\d+)x(\d+)", out)
    if m:
        return int(m.group(1)), int(m.group(2))
    return 1080, 2340


def _tap_arvore(d, l, t, r, b):
    """Tap no centro de bounds vindos da ARVORE do uiautomator.

    Detecta sozinho se aplica _FATOR: se o bounds cabe na tela (ex.: dialog
    do PermissionController que roda em arvore 1:1 enquanto o IG roda em
    arvore maior), usa 1:1; se o bounds excede a tela, aplica _FATOR. Vence
    o caso onde um dialog do sistema aparece sobre o IG e as arvores sao
    de tamanhos diferentes (bug Sarah: _FATOR=0.857 quebrava tap no PermController)."""
    global _TELA_CACHE
    if _TELA_CACHE is None:
        try:
            _TELA_CACHE = _tela_dim(d)
        except Exception:
            _TELA_CACHE = (1080, 2340)
    larg_tela, alt_tela = _TELA_CACHE
    cx_arv = (l + r) // 2
    cy_arv = (t + b) // 2
    # bounds cabe na tela crua? -> arvore 1:1 com a tela, sem fator
    if r <= larg_tela + 5 and b <= alt_tela + 5:
        tap(d, cx_arv, cy_arv)
    else:
        tap(d, cx_arv * _FATOR, cy_arv * _FATOR)


def _sheet_aberto(d):
    """Qualquer bottom-sheet do IG que rouba o foco (Precisa de ajuda / etc)."""
    low = (dump_xml(d) or "").lower()
    return ("precisa de ajuda" in low
            or ("reenviar código de confirmação" in low and "alterar email" in low))


def fechar_ajuda_codigo(d, lg=None):
    """O IG abre um bottom-sheet ('Precisa de ajuda?' e afins) sobre a tela e
    rouba o foco. Fecha de forma ROBUSTA: BACK (dispensa o sheet sem sair da
    tela) -> tocar no ESCURO acima do sheet (scrim) -> X/Fechar."""
    for _ in range(4):
        if not _sheet_aberto(d):
            return False
        # 1) BACK: dispensa o bottom-sheet sem navegar p/ fora da tela de codigo
        _adb(d, "shell", "input", "keyevent", "4", timeout=20)
        time.sleep(0.5)
        if not _sheet_aberto(d):
            if lg: lg.info("sheet fechado (back)")
            return True
        # 2) toca no ESCURO (scrim) bem no topo da tela, acima do sheet
        larg, alt = _tela_dim(d)
        tap(d, int(larg * 0.5), int(alt * 0.07))
        time.sleep(0.5)
        if not _sheet_aberto(d):
            if lg: lg.info("sheet fechado (scrim/escuro)")
            return True
        # 3) X / Fechar pelo desc
        bx = bounds_de(d, "Fechar")
        if bx:
            _tap_arvore(d, *bx)
            time.sleep(0.5)
            if not _sheet_aberto(d):
                if lg: lg.info("sheet fechado (X)")
                return True
    if lg:
        lg.warning("sheet 'Precisa de ajuda?' resistiu ao fechamento")
    return True


def campo_focado(d) -> bool:
    saida = _pg_shell(getattr(d, "serial", None) or _serial_global,
                      ["shell", "dumpsys input_method | grep -o 'mInputShown=[a-z]*'"],
                      timeout=20) or ""
    return "mInputShown=true" in saida


def focar_campo(d, l, t, r, b, lg=None):
    """Toca no campo ate o IME subir. O IG as vezes deixa o toque no container
    sem focar o EditText: reforca no centro do bloco e confirma pelo IME."""
    cx, cy = ((l + r) / 2) * _FATOR, ((t + b) / 2) * _FATOR
    for _ in range(4):
        tap(d, cx, cy)
        time.sleep(0.4)
        if campo_focado(d):
            return True
        # reforco: toque um pouco acima/abaixo (alguns campos tem area maior)
        tap(d, cx, cy + 18)
        time.sleep(0.4)
        if campo_focado(d):
            return True
    return False


def _calc_fator(d):
    """Escala arvore -> tela. Le a altura do node RAIZ (primeiro filho de
    <hierarchy>), nao a primeira ocorrencia no texto (que pode ser um
    window do systemui em outra resolucao). Igual a tela => fator 1.0."""
    global _FATOR
    try:
        xml = dump_xml(d)
        if not xml or not _serial_global:
            return
        m = re.search(r"<hierarchy[^>]*>\s*<node[^>]*bounds=\"\[0,0\]\[(\d+),(\d+)\]\"", xml)
        if not m:
            m = re.search(r'bounds="\[0,0\]\[(\d+),(\d+)\]"', xml)
        if not m:
            return
        larg_arvore, alt_arvore = int(m.group(1)), int(m.group(2))
        saida = _pg_shell(_serial_global, ["shell", "wm", "size"], timeout=20) or ""
        m2 = re.search(r"(\d+)x(\d+)", saida)
        if not m2:
            return
        larg_tela, alt_tela = int(m2.group(1)), int(m2.group(2))
        if alt_arvore <= 0 or alt_tela <= 0:
            return
        if abs(alt_arvore - alt_tela) <= max(8, alt_tela * 0.02):
            _FATOR = 1.0
        elif alt_arvore > alt_tela:
            _FATOR = alt_tela / alt_arvore
        else:
            _FATOR = 1.0
        logging.getLogger("auto.escala").info(
            f"escala arvore {larg_arvore}x{alt_arvore} -> tela {larg_tela}x{alt_tela} "
            f"(fator {_FATOR:.3f})")
    except Exception:
        pass


def _reconectar(d):
    """Reabre tunel e troca o estado do Device no lugar (auto-cura de 'offline')."""
    try:
        serial = getattr(d, "serial", None) or _serial_global
        if not serial:
            return False
        garantir_para_serial(serial, PASTA / "devices.json")
        novo = u2.connect(serial)
        try:
            d.__dict__.update(novo.__dict__)
        except Exception:
            pass
        return True
    except Exception:
        return False


def _com_retry(fn, d, *a, **kw):
    for tent in range(3):
        try:
            return fn(d, *a, **kw)
        except Exception:
            if tent == 2 or not _reconectar(d):
                raise
            time.sleep(1.0)


def _matar_tunel(serial):
    """Derruba o listener local (tunel sem canais) p/ reabrir do zero."""
    try:
        porta = int(str(serial).split(":")[1])
    except Exception:
        return
    from tunel import _matar_listener
    try:
        _matar_listener(porta)
    except Exception:
        pass


def _cid_do_serial(serial):
    try:
        devs = json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))
        for dv in devs:
            if dv.get("adb_serial") == str(serial):
                return dv.get("id")
    except Exception:
        pass
    return None


def _pg_shell(serial, args, timeout=40):
    """Comando pela API HTTP do PhoneGrid (caminho principal: nao passa pelo
    tunel SSH, que engasga depois de alguns minutos com canais presos)."""
    if not args:
        return None
    cmd = " ".join(args[1:]) if args[0] == "shell" else " ".join(args)
    cid = _cid_do_serial(serial)
    if not cid:
        return None
    try:
        from phonegrid import criar_cliente
        dados = criar_cliente().shell(cid, cmd, timeout=timeout)
    except Exception:
        return None
    if isinstance(dados, dict):
        dados = dados.get("output") or dados.get("result") or dados.get("data") or ""
    return "" if dados is None else str(dados)


def _adb(d, *args, timeout=40, tentativas=3):
    """Comando no aparelho: SEMPRE pela API do PhoneGrid (o tunel SSH do
    console fica sem canais depois de alguns minutos e travaria o fluxo)."""
    serial = getattr(d, "serial", None) or _serial_global
    if not serial:
        return None
    r = _pg_shell(serial, list(args), timeout)
    if r is not None:
        return r
    for _ in range(tentativas - 1):
        time.sleep(0.8)
        r = _pg_shell(serial, list(args), timeout)
        if r is not None:
            return r
    return None


def tap(d, x, y):
    """Toque via input tap (coordenadas de tela)."""
    return _adb(d, "shell", "input", "tap", str(int(x)), str(int(y)), timeout=25) is not None


def toque_firme(d, x, y, espera=2.5, checar=None):
    """Toque com verificacao: tap; se a tela nao mudou, repete como swipe
    parado (press mais longo, o IG engole tap seco em transicao)."""
    for tent in range(4):
        if tent < 2:
            tap(d, x, y)
        else:
            _adb(d, "shell", "input", "swipe", str(int(x)), str(int(y)),
                 str(int(x)), str(int(y)), "160", timeout=25)
        time.sleep(espera)
        if checar is None or checar():
            return True
    return False


def swipe(d, x1, y1, x2, y2, ms=250):
    return _adb(d, "shell", "input", "swipe", str(int(x1)), str(int(y1)),
                str(int(x2)), str(int(y2)), str(int(ms)), timeout=25) is not None


def _clicar_bounds(d, b, fy=0.5):
    """Clica no bounds informado (fy = fracao da altura), convertendo p/ tela."""
    x1, y1, x2, y2 = b
    y = y1 + (y2 - y1) * fy
    return tap(d, ((x1 + x2) / 2) * _FATOR, y * _FATOR)


def salvar_credenciais(dados: dict, username_final: str, confirmada: bool = True):
    """Guarda credenciais da persona.

    confirmada=True  -> conta REALMENTE terminou (chegou no feed/perfil): vai p/
                        contas.txt (lista de verdade).
    confirmada=False -> username aceito mas a criacao NAO foi confirmada (travou
                        no onboarding/selfie): vai p/ contas_pendentes.txt. So
                        aceitar o username nao garante que a conta finalizou."""
    pasta = PASTA / "contas" / re.sub(r"[^\w\-]+", "_", dados["nome"]).strip("_")
    pasta.mkdir(parents=True, exist_ok=True)
    status = "CONFIRMADA" if confirmada else "PENDENTE(so-username-aceito)"
    linha = (f"{time.strftime('%Y-%m-%d %H:%M')} | {dados['nome']} | {username_final} | "
             f"{dados['email']} | {dados['senha']} | nasc {dados.get('nascimento','')} | {status}\n")
    destino = pasta / ("contas.txt" if confirmada else "contas_pendentes.txt")
    prev = destino.read_text(encoding="utf-8") if destino.exists() else ""
    destino.write_text(prev + linha, encoding="utf-8")
    dados_j = {**dados, "username": username_final, "confirmada": confirmada}
    (pasta / f"{username_final}.json").write_text(json.dumps(dados_j, ensure_ascii=False, indent=1),
                                                  encoding="utf-8")
    return destino


def slug(serial): return serial.replace(":", "_")


def logger_do(serial):
    lg = logging.getLogger(f"acct.{serial}")
    lg.setLevel(logging.INFO)
    if not lg.handlers:
        (PASTA / "logs").mkdir(exist_ok=True)
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        lg.addHandler(logging.FileHandler(PASTA / "logs" / f"{slug(serial)}.log", encoding="utf-8"))
        lg.addHandler(logging.StreamHandler())
    return lg


def _dismiss_dialogs_playstore(d, xml):
    """Fecha dialogs do Google Play Store/Meta que aparecem assincronos.
    Retorna True se dismissou algum (chamador deve re-dumpar)."""
    if not xml:
        return False
    baixo = xml.lower()
    # faixa etaria Google Play
    if "pedindo sua faixa" in baixo or ("compartilhar faixa" in baixo and "agora" in baixo):
        try:
            serial = getattr(d, "serial", None) or _serial_global
            # tenta clicar "Agora não"
            import re as _re
            for m in _re.finditer(r"<node[^>]*>", xml):
                f = m.group(0)
                txt = (_re.search(r'text="([^"]*)"', f) or ['',''])[1]
                if txt.lower() == "agora não" or txt.lower() == "agora nao":
                    mb = _re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
                    if mb:
                        l, t, r, b = map(int, mb.groups())
                        _pg_shell(serial, ["shell", f"input tap {(l+r)//2} {(t+b)//2}"], timeout=10)
                        time.sleep(1.5)
                        return True
            # fallback: coord gravada
            _pg_shell(serial, ["shell", "input tap 540 2102"], timeout=10)
            time.sleep(1.5)
            return True
        except Exception:
            pass
    return False

def dump_xml(d) -> str:
    """Hierarquia via adb direto (uiautomator2 faz md5/pull a cada dump e
    engasga no tunel; o `uiautomator dump` cru leva ~700 ms e nao falha)."""
    serial = getattr(d, "serial", None) or _serial_global
    for tent in range(3):
        # pkill (app_process zumbi devolve XML velho) + dump num unico shell:
        # economiza 1 round-trip SSH por leitura (~50-100 dumps/conta)
        saida = _pg_shell(serial, ["shell",
            "pkill -9 -f uiautomator; "
            "ps -A | grep app_process | awk '{print $2}' | xargs -r kill -9 2>/dev/null; "
            "uiautomator dump /sdcard/_ui.xml >/dev/null 2>&1; "
            "gzip -c /sdcard/_ui.xml | base64 -w0"], timeout=60)
        if saida and "compressed" not in saida:
            try:
                import base64 as _b64, gzip as _gz
                xml = _gz.decompress(_b64.b64decode("".join(saida.split()))).decode("utf-8", "replace")
                if "<hierarchy" in xml:
                    # dismiss dialogs transparent assincronos
                    if _dismiss_dialogs_playstore(d, xml):
                        # redumpa apos dismiss
                        continue
                    return xml
            except Exception:
                pass
        time.sleep(1.0)
    saida = _adb(d, "shell", "uiautomator dump /sdcard/_ui.xml >/dev/null 2>&1; "
                            "cat /sdcard/_ui.xml", timeout=45)
    if saida and "<hierarchy" in saida:
        return saida
    # fallback u2 com TIMEOUT por thread (o dump_hierarchy puro trava sem limite no
    # tunel; aqui ele roda em thread e se passar de 12s devolve "" em vez de congelar)
    import threading as _th
    _res = {}
    def _u2():
        try:
            _res["x"] = d.dump_hierarchy()
        except Exception:
            _res["x"] = ""
    t = _th.Thread(target=_u2, daemon=True)
    t.start()
    t.join(12)
    return _res.get("x", "") or ""


# --- ancoras reais, por content-desc/text ---------------------------------- #

def _tem_ancora(xml, lista):
    """Aceita lista de strings OU lista de listas (ex.: POS_EMAIL[2:])."""
    if not xml:
        return False
    if isinstance(lista, str):
        lista = [lista]
    lower = xml.lower()
    for alvo in lista:
        if isinstance(alvo, (list, tuple)):
            if any(str(a).lower() in lower for a in alvo):
                return True
        elif str(alvo).lower() in lower:
            return True
    return False


ANC_LOGIN = ["criar nova conta"]
ANC_ESCOLHA_EMAIL = ["cadastrar-se com o email"]
ANC_TELEFONE = ["qual é o número do seu celular", "número do celular"]
ANC_TELEFONE_POS = ["insira o código de confirmação", "código de confirmação"]
ANC_EMAIL = ["email,"]   # EditText "Email," da tela de email
ANC_CODIGO = ["não recebi o código", "campo de entrada de código",
              "insira o código de confirmação", "código de confirmação"]
ANC_SENHA = ["crie uma senha"]   # titulo da tela (o icone 'Mostrar senha' so surge APOS digitar!)
ANC_NASC_LABEL = ["data de nascimento ("]
ANC_NASC_DIALOG = ["cancelar"]
ANC_NOME = ["nome completo"]
ANC_USER = ["crie um nome de usuário", "nome de usuário"]
ANC_GENERO = ["qual é seu gênero", "qual e seu genero"]
ANC_TERMS = ["concordo"]
ANC_PERM_NOTIF = ["permitir", "não permitir"]
ANC_FOTO = ["pular"]
ANC_AMIGOS = ["não, pular", "sim, seguir amigos"]
ANC_CONTATOS = ["conectar contatos", "encontre pessoas conhecidas", "pular"]
ANC_PERFIL = ["editar perfil", "compartilhar perfil"]


IME_PKGS = ("inputmethod.latin", "inputmethod", "swiftkey", "gboard",
            "com.baidu.input", "samsung.android.honeyboard")


def teclado_aberto(d, xml=None) -> bool:
    """IME em primeiro plano ou teclas visiveis no dump."""
    try:
        foco = _adb(d, "shell", "dumpsys window | grep -i mCurrentFocus", timeout=20) or ""
        if "inputmethod" in foco.lower() or "honeyboard" in foco.lower():
            return True
    except Exception:
        pass
    xml = xml if xml is not None else (dump_xml(d) or "")
    return any(p in xml for p in IME_PKGS)


def fechar_teclado(d, lg=None):
    """Fecha o teclado: com ele aberto o dump ainda tem os botoes da tela,
    mas o clique por coordenada cai na TECLA, nao no botao."""
    for _ in range(3):
        if not teclado_aberto(d):
            return True
        _adb(d, "shell", "input", "keyevent", "4", timeout=20)
        time.sleep(0.4)
    if lg:
        lg.info("teclado fechado")
    return not teclado_aberto(d)


def avancar(d, lg=None, checar=None):
    """Fecha o teclado e toca em Avançar com bounds FRESCOS (pos-keyboard).

    Usa _tap_arvore que decide sozinho se aplica _FATOR (bounds da arvore
    podem ser maiores que a tela em devices como Sarah 1260x2800)."""
    fechar_teclado(d, lg)
    time.sleep(0.2)
    for _ in range(3):
        bx = bounds_de(d, "Avançar")
        if not bx:
            if checar and checar():
                return True
            time.sleep(0.4)
            continue
        _tap_arvore(d, *bx)
        time.sleep(0.5)
        if checar is None:
            return True
        if checar():
            return True
    return bool(checar and checar())


def bounds_de(d, alvo, contains=True):
    """Bounds do primeiro node clicavel que casa o alvo (dump fresco)."""
    xml = dump_xml(d) or ""
    alvo_l = alvo.lower()
    for m in re.finditer(r"<node[^>]*?/?>", xml):
        f = m.group(0)
        if 'clickable="true"' not in f:
            continue
        txt = (re.search(r'text="([^"]*)"', f) or [None, ""])[1].lower()
        dsc = (re.search(r'content-desc="([^"]*)"', f) or [None, ""])[1].lower()
        if alvo_l not in txt and alvo_l not in dsc:
            continue
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if not mb:
            continue
        l, t, r, b = map(int, mb.groups())
        if r > l and b > t:
            return l, t, r, b
    return None


def clicar_desc(d, alvo, contains=True):
    """Clica num node pelo content-desc/text (contains, case-insensitive).
    Usa um dump so; 0.6 s de espera e re-tenta. Fallback final: visao IA."""
    alvo_l = alvo.lower()
    for _ in range(4):
        xml = dump_xml(d)
        if xml:
            melhor = None
            for m in re.finditer(r"<node[^>]*?/?>", xml):
                f = m.group(0)
                if 'clickable="true"' not in f:
                    continue
                txt = (re.search(r'text="([^"]*)"', f) or [None, ""])[1].lower()
                dsc = (re.search(r'content-desc="([^"]*)"', f) or [None, ""])[1].lower()
                if alvo_l not in txt and alvo_l not in dsc:
                    continue
                mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
                if not mb:
                    continue
                l, t, r, b = map(int, mb.groups())
                if r - l > 0 and b - t > 0:
                    melhor = (l, t, r, b)
                    break
            if melhor:
                _clicar_bounds(d, melhor)
                return True
        time.sleep(0.6)
    try:
        import vision
        serial = getattr(d, "serial", None) or _serial_global
        if serial:
            logging.getLogger("auto.vision").info(f"fallback IA p/ clique: {alvo!r}")
            if vision.clicar_por_ia(d, str(serial), alvo):
                return True
    except Exception:
        pass
    return False


def _passar_boas_vindas(d, lg=None):
    """Tela NOVA do IG (aparece depois de criar varias contas no aparelho):
    'Participe do Instagram' / 'Compartilhe seus interesses...' com botoes
    'Começar' e 'Já tenho um perfil'. Toca 'Começar' p/ ir ao cadastro.
    Retorna True se tocou."""
    xml = dump_xml(d) or ""
    low = xml.lower()
    if ("participe do instagram" in low
            or ("começar" in low and "já tenho um perfil" in low)):
        for alvo in ("Começar", "Comecar", "começar"):
            if clicar_desc(d, alvo):
                if lg:
                    lg.info("tela 'Participe do Instagram' -> Começar")
                time.sleep(2)
                return True
    return False


def preencher_campo(d, hint_parte, valor, lg, tentativas=5):
    """Digita num EditText — ESTRATÉGIA COMPROVADA EM DIAGNÓSTICO AO VIVO:
      B) d(className=EditText, packageName=PKG) → set_text  ✅ (funcionou)
      C) bounds-centro do dump → click + send_keys           ✅ (fallback)
    NUNCA usar descriptionContains solto: casa o TÍTULO da tela ('Crie uma
    senha' tem desc com 'Senha') e clica no lugar errado."""
    padrao = (hint_parte or "").lower().strip()

    for tent in range(tentativas):
        xml = dump_xml(d)
        alvo = None
        if xml:
            for m in re.finditer(r"<node[^>]*?/?>", xml):
                f = m.group(0)
                if "EditText" not in f:
                    continue
                if f'package="{PKG}"' not in f:
                    continue
                mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
                if not mb:
                    continue
                l, t, r, b = map(int, mb.groups())
                if r - l <= 0 or b - t <= 0:
                    continue
                if l > 1080 or t > 2520:
                    continue
                ds = ((re.search(r'content-desc="([^"]*)"', f) or [None, ""])[1] +
                      (re.search(r'text="([^"]*)"', f) or [None, ""])[1]).lower()
                if padrao and padrao not in ds:
                    continue
                alvo = (l, t, r, b)
                break
        if alvo is None:
            time.sleep(POLL)
            continue
        l, t, r, b = alvo
        # o sheet "Precisa de ajuda?" fica por cima e rouba o toque:
        # fecha primeiro, toca o campo e confere que o sheet nao voltou
        fechar_ajuda_codigo(d, lg)
        cx, cy = ((l + r) / 2) * _FATOR, ((t + b) / 2) * _FATOR
        for _ in range(3):
            tap(d, cx, cy)
            time.sleep(0.4)
            if "precisa de ajuda" in (dump_xml(d) or "").lower():
                fechar_ajuda_codigo(d, lg)
                continue
            break
        _adb(d, "shell", "input", "keyevent", "KEYCODE_MOVE_END", timeout=20)
        # limpa o campo: 120 backspaces (email tem ~50 chars; 40 deixavam resto e
        # o IG ia ACUMULANDO varios emails na mesma caixa a cada retry)
        _adb(d, "shell", "input", "keyevent", *(["67"] * 120), timeout=60)
        time.sleep(0.2)
        digitar(d, valor, lg)
        time.sleep(0.3)
        # confirmacao: campo com conteudo (texto/bullets) OU tela que mudou
        # (a tela de codigo nao mostra os digitos: confirmamos pelo avanco)
        xml2 = dump_xml(d)
        if xml2 and valor_in_dump(xml2, valor, hint_parte or ''):
            lg.info(f"digitado {hint_parte or 'campo'} ({len(valor)} chars)")
            return True
        if xml2 and not padrao:
            # tela de codigo: o campo nao expoe o valor no dump e o IME nem
            # sempre sobe -> basta a tela continuar sendo a de codigo
            digitos = re.findall(r'content-desc="([0-9])"', xml2)
            if len(digitos) >= min(4, len(valor)):
                lg.info(f"codigo digitado ({len(digitos)} digitos na tela)")
                return True
        lg.warning(f"campo {hint_parte or '?'} nao confirmou digitacao (tent {tent+1})")
        time.sleep(POLL)
    raise RuntimeError(f"EditText '{hint_parte}' nao aceitou digitacao")


def digitar(d, valor, lg=None):
    """Digita via adb input text (escapa os caracteres especiais do shell)."""
    seguro = valor.replace(" ", "%s")
    for ch in "&<>|;()$`'\"*?#!":
        seguro = seguro.replace(ch, "\\" + ch)
    return _adb(d, "shell", "input", "text", seguro, timeout=50) is not None


def valor_in_dump(xml: str, valor, hint="") -> bool:
    """True se `valor` aparece no dump OU se algum EditText do IG tem conteudo.
    (a tela de codigo usa EditText sem text proprio: os digitos aparecem no
    content-desc do container, entao procuramos o valor no dump inteiro)"""
    if valor and valor.lower() in xml.lower():
        return True
    # campo mascarado (senha): a re-leitura vem em bullets, nao no texto puro
    if "senha" in (hint or "").lower():
        for m in re.finditer(r'<node[^>]*class="[^"]*EditText[^"]*"[^>]*>', xml):
            if 'text="' in m.group(0) and re.search(r'text="[^"]+"', m.group(0)):
                return True
    esperado_len = len(valor) if isinstance(valor, str) else int(valor)
    return _valor_in_dump_antigo(xml, esperado_len)


def _valor_in_dump_antigo(xml: str, esperado_len: int) -> bool:
    """True se algum EditText do IG tem conteúdo não-vazio (senha=bullets)."""
    try:
        arv = carregar_conteudo(xml)
        for no in arv.iter():
            if "EditText" not in (no.attrib.get("class") or ""):
                continue
            if (no.attrib.get("package") or "") != PKG:
                continue
            tx = no.attrib.get("text") or ""
            if tx.strip("•●*") or len(tx) >= max(4, esperado_len - 2):
                return True
    except Exception:
        pass
    return False


# --- datas ----------------------------------------------------------------- #

MES_ABREV = ["jan.", "fev.", "mar.", "abr.", "mai.", "jun.",
             "jul.", "ago.", "set.", "out.", "nov.", "dez."]
MESES_LONGOS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho",
                "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]

def _nos_no_xml(xml):
    """(texto, bounds dict) de todo node com texto dentro do dump."""
    saida = []
    for m in re.finditer(r"<node[^>]*/?>", xml):
        f = m.group(0)
        mt = re.search(r'text="([^"]*)"', f)
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if not mt or not mb or not mt.group(1).strip():
            continue
        l, t, r, b = map(int, mb.groups())
        saida.append((mt.group(1), {"left": l, "top": t, "right": r, "bottom": b}))
    return saida


def _valor_no_centro(xml, b):
    """Texto do item que esta na faixa central da roda (bounds b)."""
    meio = (b["top"] + b["bottom"]) // 2
    melhor, dist = None, 10 ** 9
    for tx, nb in _nos_no_xml(xml):
        cx = (nb["left"] + nb["right"]) // 2
        cy = (nb["top"] + nb["bottom"]) // 2
        if not (b["left"] <= cx <= b["right"]):
            continue
        dt = abs(cy - meio)
        if dt < dist:
            melhor, dist = tx, dt
    # so aceita se estiver perto do meio (item selecionado)
    if melhor is not None and dist <= max(40, (b["bottom"] - b["top"]) // 4):
        return melhor
    return None


def _abrir_campo_data(d, xml=None):
    """Toca na linha da DATA dentro do card de nascimento (o centro/label abre
    o "Saiba mais"; 62% da altura cai no valor e abre o DatePicker)."""
    xml = xml if xml is not None else (dump_xml(d) or "")
    melhor = None
    for m in re.finditer(r"<node[^>]*?/?>", xml):
        f = m.group(0)
        if 'clickable="true"' not in f or "Button" not in f:
            continue
        md = re.search(r'content-desc="([^"]*)"', f)
        if not md or "data de nascimento (" not in md.group(1).lower():
            continue
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if mb:
            melhor = tuple(map(int, mb.groups()))
            break
    if melhor:
        return _clicar_bounds(d, melhor, 0.62)
    return clicar_desc(d, "Data de nascimento")


def _picker_aberto(d):
    xml = dump_xml(d) or ""
    return (xml.count("android.widget.NumberPicker") >= 2
            and "DatePicker" in xml)


def _picker_colunas(d):
    """Le as 3 colunas do DatePicker direto do dump.

    Estrutura confirmada em 0014_datepicker.xml:
      NumberPicker -> Button(prev) | EditText(atual) | Button(next)
    Retorna lista ordenada por x:
      {"texto": str, "x": int, "edit_bounds": (l,t,r,b),
       "btn_prev": (l,t,r,b), "btn_next": (l,t,r,b)}
    btn_prev diminui o valor; btn_next aumenta.
    """
    xml = dump_xml(d)
    if not xml:
        return []
    try:
        arv = carregar_conteudo(xml)
    except Exception:
        return []
    colunas = []
    for pick in arv.iter():
        if "NumberPicker" not in (pick.attrib.get("class") or ""):
            continue
        caixa = pick.attrib.get("bounds") or ""
        m = re.search(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", caixa)
        if not m:
            continue
        pl, pt_, pr, pb = map(int, m.groups())
        if pr - pl <= 0 or pb - pt_ <= 0:
            continue

        edit_bounds = None
        edit_text = ""
        btn_prev = None
        btn_next = None

        for no in pick:  # filhos diretos: Button / EditText / Button
            cls = no.attrib.get("class") or ""
            nb = re.search(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]",
                           no.attrib.get("bounds") or "")
            if not nb:
                continue
            l, t, r, b = map(int, nb.groups())
            if r <= l or b <= t:
                continue
            if "EditText" in cls:
                edit_bounds = (l, t, r, b)
                edit_text = (no.attrib.get("text") or "").strip()
            elif "Button" in cls:
                if edit_bounds is None:
                    btn_prev = (l, t, r, b)   # botao ACIMA do EditText → diminui
                else:
                    btn_next = (l, t, r, b)   # botao ABAIXO do EditText → aumenta

        if edit_bounds is None:
            continue

        cx = (pl + pr) // 2
        # fallback: se os botoes nao forem encontrados, usa metade do picker
        if btn_prev is None:
            btn_prev = (pl, pt_, pr, edit_bounds[1])
        if btn_next is None:
            btn_next = (pl, edit_bounds[3], pr, pb)

        colunas.append({
            "texto": edit_text,
            "x": cx,
            "edit_bounds": edit_bounds,
            "btn_prev": btn_prev,
            "btn_next": btn_next,
        })
    colunas.sort(key=lambda c: c["x"])
    return colunas


def _coluna_atual(d, idx):
    """Texto central atual da coluna idx (leitura fresca)."""
    cols = _picker_colunas(d)
    if idx < len(cols):
        return cols[idx]["texto"]
    return None


def _scroll_coluna(d, col, delta):
    """Rola a coluna do NumberPicker 1 passo (delta > 0 = aumenta valor, swipe
    de BAIXO p/ CIMA; delta < 0 = diminui, swipe de CIMA p/ BAIXO).

    Funciona em AMBOS os tipos de NumberPicker: o classico com +/- buttons
    (swipe vira scroll no centro) E a roda de scroll (ex.: Sarah/1260x2800)
    onde os botoes nao existem ou nao respondem a tap.
    """
    l, t, r, b = col["edit_bounds"]
    cx = int(((l + r) // 2) * _FATOR)
    altura = int((b - t) * _FATOR)
    # swipe = ~1 linha visivel do picker. Altura do EditText aproxima 1 linha.
    passo = max(30, int(altura * 0.9))
    cy = int(((t + b) // 2) * _FATOR)
    if delta > 0:
        # aumenta: puxa de baixo pra cima
        swipe(d, cx, cy + passo // 2, cx, cy - passo // 2, ms=250)
    else:
        swipe(d, cx, cy - passo // 2, cx, cy + passo // 2, ms=250)


def _ler_coluna(d, idx, tentativas=3):
    """Leitura FRESCA do valor central da coluna idx: tenta ate N vezes,
    sempre pedindo o dump de novo (com pkill no uiautomator) e retorna
    APENAS se 2 leituras consecutivas concordarem. Vence cache zumbi."""
    ultimo = None
    for _ in range(tentativas):
        cols = _picker_colunas(d) or []
        if idx >= len(cols):
            return None, None
        atual = cols[idx]["texto"]
        if ultimo is not None and atual == ultimo:
            return atual, cols[idx]
        ultimo = atual
        time.sleep(0.3)
    cols = _picker_colunas(d) or []
    if idx < len(cols):
        return cols[idx]["texto"], cols[idx]
    return None, None


def _rodar_roda(d, idx, alvo, lista, lg):
    """Coloca `alvo` na linha central da coluna idx (0=dia, 1=mes, 2=ano).

    Usa SWIPE vertical (robusto em ambos NumberPicker: classico com +/-
    buttons e roda de scroll). Se o dump devolver cache zumbi (2 leituras
    iguais), entra em MODO CEGO: manda |delta|-estimado swipes diretos
    confiando que o swipe moveu a tela (comprovado em Sarah 1260x2800).
    """
    anterior = None
    sem_mudanca = 0
    passos_cegos_totais = 0
    turbos_usados = 0
    for ciclo in range(40):
        atual, col = _ler_coluna(d, idx)
        if atual is None or col is None:
            return False
        if atual == alvo:
            lg.info(f"roda[{idx}] -> {alvo}: ok")
            return True
        if atual not in lista:
            _scroll_coluna(d, col, +1)
            time.sleep(0.3)
            continue
        delta = lista.index(alvo) - lista.index(atual)
        # cache zumbi: 2 leituras iguais -> MODO TURBO JA (sem perder tempo cego)
        if anterior is not None and atual == anterior:
            sem_mudanca += 1
            # ja no 1o cache zombie, dispara TURBO (swipe longo multi-item)
            # pode acionar varios turbos seguidos ate acertar
            if sem_mudanca >= 1 and turbos_usados < 4:
                turbos_usados += 1
                itens = max(5, min(abs(delta) + 2, 15))
                lg.warning(f"roda[{idx}] cache '{atual}'; TURBO#{turbos_usados} swipe x{itens} itens (delta={delta})")
                l, t, r, b = col["edit_bounds"]
                cx = int(((l + r) // 2) * _FATOR)
                altura = int((b - t) * _FATOR)
                passo = max(30, int(altura * 0.9))
                cy = int(((t + b) // 2) * _FATOR)
                dy = passo * itens
                if delta > 0:
                    swipe(d, cx, cy + dy // 2, cx, cy - dy // 2, ms=500)
                else:
                    swipe(d, cx, cy - dy // 2, cx, cy + dy // 2, ms=500)
                time.sleep(0.8)
                anterior = None
                sem_mudanca = 0
                continue
            if sem_mudanca >= 5:
                lg.warning(f"roda[{idx}] TRAVADA em '{atual}' apos {turbos_usados} turbos — aborta")
                raise RuntimeError(f"roda_travada[{idx}]: swipe nao avanca")
            lg.info(f"roda[{idx}] cache '{atual}'; cego x1")
            _scroll_coluna(d, col, 1 if delta > 0 else -1)
            passos_cegos_totais += 1
            time.sleep(0.8)
            anterior = atual
            continue
        else:
            sem_mudanca = 0
        anterior = atual
        # swipe normal: lotes maiores pra ir rapido
        passos = min(abs(delta), 7)
        for _ in range(passos):
            _scroll_coluna(d, col, 1 if delta > 0 else -1)
            time.sleep(0.2)
        lg.info(f"roda[{idx}] '{atual}' -> alvo '{alvo}' (+{passos} swipes)")
        time.sleep(0.5)
    lg.warning(f"roda[{idx}]: nao cheguei em {alvo} (cegos totais: {passos_cegos_totais})")
    return False


def definir_data_picker(d, dd, mm, aaaa, lg):
    """Dialog nativo (DatePicker com 3 NumberPickers: dia / mes / ano)."""
    dia_alvo = str(int(dd))
    mes_alvo = MES_ABREV[int(mm) - 1]
    ano_alvo = str(int(aaaa))

    aberto = False
    for _ in range(20):
        if _picker_aberto(d):
            aberto = True
            break
        time.sleep(0.3)
    if not aberto:
        raise RuntimeError("datepicker nao abriu (nenhum NumberPicker)")
    lg.info("datepicker aberto; ajustando dia/mes/ano")

    lista_ano = [str(a) for a in range(1900, time.localtime().tm_year + 2)]
    alvos = ((0, dia_alvo, [str(i) for i in range(1, 32)]),
             (1, mes_alvo, MES_ABREV),
             (2, ano_alvo, lista_ano))
    for idx, alvo, lista in alvos:
        sucesso = False
        for tentativa in range(2):
            try:
                if _rodar_roda(d, idx, alvo, lista, lg):
                    sucesso = True
                    break
            except RuntimeError as e:
                lg.warning(f"roda {idx} excecao: {e}")
                break
            lg.warning(f"roda {idx}: tentativa {tentativa+1} nao confirmou {alvo}")
            if not _picker_aberto(d):
                lg.warning("picker fechou durante o ajuste; reabrindo")
                _abrir_campo_data(d)
                for _ in range(12):
                    if _picker_aberto(d):
                        break
                    time.sleep(0.3)
        if not sucesso and idx == 0:
            # dia travado: aceita qualquer dia valido (1-28) q estiver no widget,
            # o importante e idade (ano). Segue pra mes/ano.
            atual_dia, _ = _ler_coluna(d, 0)
            lg.warning(f"dia travado em '{atual_dia}' — aceita e segue pra mes/ano")

    # confere o resumo do dialogo ("17 de fevereiro de 2001") antes de aplicar
    xml = dump_xml(d)
    if xml:
        esperado = f"{int(dd)} de {MESES_LONGOS[int(mm)-1]} de {int(aaaa)}"
        if esperado in xml.lower():
            lg.info(f"resumo do dialogo confere: {esperado}")
        else:
            lg.warning(f"resumo do dialogo NAO confere com {esperado}")

    for texto in ("DEFINIR", "OK", "CONFIRMAR"):
        if clicar_desc(d, texto):
            lg.info(f"picker confirmado ({texto})")
            return
    _adb(d, "shell", "input", "keyevent", "66", timeout=20)
    time.sleep(0.3)
    if _picker_aberto(d):
        _adb(d, "shell", "input", "keyevent", "4", timeout=20)
    lg.info("picker confirmado (enter/back)")


# --- estado ----------------------------------------------------------------- #

def estado_path(serial):
    return PASTA / f"state_{slug(serial)}.json"


def salvar_estado(serial, passo_idx, dados_extra=None):
    dados = {"passo_idx": passo_idx}
    if dados_extra:
        dados.update(dados_extra)
    estado_path(serial).write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def carregar_estado(serial):
    p = estado_path(serial)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def app_foco(d):
    """Pacote em primeiro plano (string vazia se ilegivel)."""
    saida = _adb(d, "shell", "dumpsys window | grep -i mCurrentFocus", timeout=20) or ""
    m = re.search(r"u0 ([\w\.]+)/", saida)
    return m.group(1) if m else ""


def esperar_ig_front(d, lg, timeout=90):
    """Garante IG em primeiro plano (home + relancamento, com retries)."""
    fim = time.time() + timeout
    tentou = 0
    while time.time() < fim:
        if app_foco(d) == PKG:
            return True
        if tentou < 6:
            _adb(d, "shell", "input", "keyevent", "KEYCODE_HOME", timeout=20)
            time.sleep(0.4)
            _adb(d, "shell", "am", "start", "-n",
                 "com.instagram.android/com.instagram.mainactivity.InstagramMainActivity",
                 timeout=30)
            _adb(d, "shell", "monkey", "-p", PKG, "-c",
                 "android.intent.category.LAUNCHER", "1", timeout=30)
            lg.info("app_start reemitido")
            tentou += 1
        time.sleep(1.5)
    return False


def esperar_ancoras_interno(d, ancoras, timeout, lg=None, etapa_cb=None):
    """Versão autocurante: se IG sair do foreground durante a espera, reabre."""
    from estado_exec import etapa as _et
    cb = etapa_cb or _et
    fim = time.time() + timeout
    vazios = 0
    while time.time() < fim:
        try:
            if app_foco(d) != PKG:
                esperar_ig_front(d, logging.getLogger("auto"), timeout=30)
        except Exception:
            pass
        xml = dump_xml(d)
        if xml:
            # diálogo 'Você está tentando entrar?' surge de forma assíncrona;
            # dispensa clicando 'Continuar a criar conta' e segue esperando
            if "continuar a criar conta" in xml.lower():
                try:
                    clicar_desc(d, "Continuar a criar conta")
                    logging.getLogger("auto.dlg").info("diálogo 'tentando entrar' dispensado")
                except Exception:
                    pass
                time.sleep(POLL)
                continue
            # dialog Google Play 'pedindo sua faixa etaria' -> Agora nao
            baixo = xml.lower()
            if "pedindo sua faixa" in baixo or "compartilhar faixa" in baixo:
                try:
                    bx_an = bounds_de(d, "Agora não")
                    if bx_an:
                        _tap_arvore(d, *bx_an)
                        logging.getLogger("auto.dlg").info("dialog 'faixa etaria' -> Agora nao")
                except Exception:
                    pass
                time.sleep(POLL)
                continue
            if _tem_ancora(xml, ancoras):
                return xml
            vazios = 0
        else:
            vazios += 1
            if vazios == 3:
                lg2 = logging.getLogger("auto.dump")
                lg2.warning("dump vazio x3 — curando rede/túnel")
                try:
                    serial = getattr(d, "serial", None)
                    if serial:
                        from tunel import garantir_para_serial
                        garantir_para_serial(str(serial), PASTA / "devices.json")
                except Exception:
                    pass
        time.sleep(POLL)
    raise RuntimeError(f"timeout aguardando {ancoras}")


def salvar_dump_falha(serial, paso, d):
    (PASTA / "falhas").mkdir(exist_ok=True)
    xml = dump_xml(d)
    (PASTA / "falhas" / f"{slug(serial)}_{paso}.xml").write_text(xml, encoding="utf-8")


# --- pipeline ---------------------------------------------------------------- #

def rodar_fluxo(d, dados, lg, etapa=None):
    etapa = etapa or (lambda m, n="info": None)
    nome = dados["nome"]
    email = dados["email"]
    senha = dados["senha"]
    dd, mm, aaaa = (re.split(r"[/\-.]", dados.get("nascimento", "17/02/2001")) + ["17", "02", "2001"])[:3]
    # IG exige +18: se a persona tiver menos, recua o ano
    _ano_lim = time.localtime().tm_year - 18
    if int(aaaa) > _ano_lim:
        aaaa = str(_ano_lim - 1)
    hints_email = (email.split("@")[0] or "").split("+")[0]

    def esperar(ancoras, timeout=TEMPO_ANCORA):
        return esperar_ancoras_interno(d, ancoras, timeout, lg, etapa)

    def esperar_varias(listas, timeout=TEMPO_ANCORA):
        """Espera até UMA das listas casar; retorna (índice, xml) — tolerante a
        transições lentas/retomada: reconhece estágios posteriores e pula adiante."""
        fim = time.time() + timeout
        while time.time() < fim:
            xml = dump_xml(d)
            if xml:
                for i, a in enumerate(listas):
                    if _tem_ancora(xml, a):
                        return i, xml
            time.sleep(POLL)
        raise RuntimeError(f"timeout aguardando uma de {[a[0] if a else '?' for a in listas]}")

    POS_EMAIL = [ANC_CODIGO, ANC_SENHA, ANC_NASC_LABEL, ANC_NOME, ANC_USER, ANC_TERMS]

    # [0] retomada inteligente: se a tela ja esta alem do email, nao refaz
    # login/email/codigo (evita queimar codigo e cair no "tentando entrar?")
    idx = None
    xml0 = dump_xml(d)
    if xml0 and "esqueceu a senha" not in xml0.lower():
        for i, alvo in enumerate(POS_EMAIL):
            if _tem_ancora(xml0, alvo):
                idx = i
                break

    if idx is not None and idx >= 1:
        rotulo = {1: "senha", 2: "data de nascimento", 3: "nome completo",
                  4: "nome de usuario", 5: "termos"}.get(idx, str(idx))
        lg.info(f"retomada direta: tela ja em '{rotulo}' (pula login/email/codigo)")
        etapa(f"retomada: tela ja em '{rotulo}' — seguindo daqui")
    else:
        idx = None
        # [1] login — tolerante a ja estar adiante (retomada pos-falha)
        try:
            esperar(ANC_LOGIN, 14)
        except RuntimeError:
            etapa("login ausente — retomando do estado atual")
        # tela NOVA do IG (aparece apos criar varias contas): 'Participe do Instagram'
        _passar_boas_vindas(d, lg)
        # teclado aberto esconde o botao: fecha antes de clicar
        xml_kb = dump_xml(d)
        if xml_kb and "área de transferência" in xml_kb.lower():
            _adb(d, "shell", "input", "keyevent", "4", timeout=20)
            time.sleep(0.5)
        try:
            clicar_desc(d, "Criar nova conta")
            lg.info("login -> Cadastro")
        except Exception:
            pass
        etapa("tela: Criar nova conta ok")

        # [2] escolha metodo — toque com verificacao (o IG engole toque seco
        # em transicao de tela). Sai do login -> contorna a tela de telefone
        # e vai para o cadastro por email.
        def na_tela():
            x = dump_xml(d) or ""
            return (_tem_ancora(x, ANC_EMAIL) or _tem_ancora(x, ANC_TELEFONE))

        fim_metodo = time.time() + 60
        while time.time() < fim_metodo and not na_tela():
            # handler: dialog "Ocorreu um erro - Instagram em Portugues"
            xml_err = dump_xml(d) or ""
            if "ocorreu um erro" in xml_err.lower() and "portugu" in xml_err.lower():
                lg.warning("dialog 'Ocorreu um erro - Portugues' -> Tentar novamente")
                etapa("IG erro de idioma -> tentando novamente")
                # procura botao "Tentar novamente"
                bx_tn = bounds_de(d, "Tentar novamente")
                if bx_tn:
                    toque_firme(d, (bx_tn[0] + bx_tn[2]) // 2, (bx_tn[1] + bx_tn[3]) // 2, 2.0, na_tela)
                    time.sleep(3)
                    continue
            if _passar_boas_vindas(d, lg):
                continue
            bx = bounds_de(d, "Criar nova conta")
            if bx:
                lg.info("toque em 'Criar nova conta'")
                toque_firme(d, (bx[0] + bx[2]) // 2, (bx[1] + bx[3]) // 2, 2.0, na_tela)
            else:
                time.sleep(0.5)
        for _ in range(8):
            xml = dump_xml(d)
            if xml and _tem_ancora(xml, ANC_EMAIL):
                break
            bx = bounds_de(d, "Cadastrar-se com o email")
            if bx:
                lg.info("metodo: email")
                toque_firme(d, (bx[0] + bx[2]) // 2, (bx[1] + bx[3]) // 2, 2.0,
                            lambda: _tem_ancora(dump_xml(d) or "", ANC_EMAIL))
        esperar(ANC_EMAIL, 30)

        # [3] email — saneia alias (IG rejeita '.'/'_' dentro do +tag)
        m_alias = re.match(r"^([^+@]+)\+([^@]+)@(.+)$", email)
        if m_alias:
            tag_limpo = re.sub(r"[^a-z0-9]", "", m_alias.group(2).lower())
            email_sanitizado = f"{m_alias.group(1)}+{tag_limpo}@{m_alias.group(3)}"
            if email_sanitizado != email:
                lg.info(f"alias saneado: {email} -> {email_sanitizado}")
                etapa(f"alias ajustado: +{tag_limpo}")
                email = email_sanitizado
        def saiu_do_email():
            x = dump_xml(d) or ""
            return _tem_ancora(x, POS_EMAIL) or _tem_ancora(x, ANC_TELEFONE_POS)

        def email_em_uso(xml_t):
            b = (xml_t or "").lower()
            return ("mesmo email" in b or "já está em uso" in b or "em uso" in b
                    or "inválida" in b or " outra conta" in b)

        for tent_email in range(5):
            preencher_campo(d, "email", email, lg)
            time.sleep(0.5)   # IG habilita o Avançar depois de validar o campo
            avancar(d, lg, saiu_do_email)
            if saiu_do_email():
                break
            xml_e = dump_xml(d) or ""
            if email_em_uso(xml_e):
                # alias queimado: gera outra tag em cima da mesma base
                base_e, resto = email.split("@", 1)
                base_limpa = base_e.split("+")[0]
                marca = re.sub(r'[^a-z0-9]', '', nome.lower())[:8] or "conta"
                nova_tag = f"{marca}{int(time.time()) % 10000}"
                email = f"{base_limpa}+{nova_tag}@{resto}"
                lg.warning(f"email em uso; trocando alias -> {email}")
                etapa(f"alias trocado: {email}")
                time.sleep(0.8)
            time.sleep(0.5)
            xml_v = dump_xml(d)
            if xml_v and "inválida" in xml_v.lower():
                lg.warning("IG disse email invalido; reaguardando campo p/ redigitar")
                time.sleep(0.8)
                continue
            break
        lg.info(f"email enviado: {email}")
        etapa(f"email enviado: {email}")

        # [3.5] dialogo 'Voce esta tentando entrar?' — sempre seguir criando
        xml_dlg = dump_xml(d)
        if xml_dlg and ("continuar a criar conta" in xml_dlg.lower()
                        or "ajude-me a entrar" in xml_dlg.lower()):
            clicar_desc(d, "Continuar a criar conta")
            lg.info("dialogo 'tentando entrar' -> Continuar a criar conta")
            etapa("dialogo email existente -> continuar criando")

        # [3.6] rate-limit do IG ('Aguarde alguns minutos antes de tentar novamente')
        xml_rl = dump_xml(d)
        if xml_rl and ("aguarde alguns minutos" in xml_rl.lower()
                       or "tente novamente" in xml_rl.lower()):
            etapa("rate-limit do IG atingido neste email/device — aguarde uns minutos", "erro")
            lg.warning("rate-limit IG detectado na tela de email")
            raise RuntimeError("rate_limit_ig: aguarde alguns minutos")

        # [4] codigo — tolerante: pode ja ter passado (retomada)
        idx, _ = esperar_varias(POS_EMAIL, 60)
        if idx > 0:
            lg.info(f"retomada: estagio pos-email #{idx}")
            etapa(f"retomada em estagio {idx}")
        else:
            import mailbox
            tag = ""
            m = re.match(r"^[^+]+\+([^@]+)@", email)
            if m:
                tag = m.group(1)
            codigo = mailbox.esperar_codigo(email, timeout=180, intervalo=5)
            lg.info(f"codigo recebido: {codigo} (tag={tag})")
            etapa(f"codigo recebido do Gmail: {codigo}")
            fechar_ajuda_codigo(d, lg)
            # digita o codigo com verificacao de tela: se o IG auto-avancar
            # entre retries, NAO redigitar (senao cai no campo de senha)
            _cod_ok = False
            for _tc in range(3):
                xml_cod = dump_xml(d) or ""
                if _tem_ancora(xml_cod, POS_EMAIL[1:]):
                    lg.info("codigo aceito (IG auto-avancou)")
                    _cod_ok = True
                    break
                try:
                    preencher_campo(d, "", codigo, lg, tentativas=1)
                    break
                except RuntimeError:
                    lg.warning(f"codigo nao confirmou (tent {_tc+1}), re-checando tela")
            fechar_ajuda_codigo(d, lg)
            if not _cod_ok:
                xml_pos = dump_xml(d) or ""
                if _tem_ancora(xml_pos, POS_EMAIL[1:]):
                    lg.info("codigo aceito apos digitacao (tela ja avancou)")
                else:
                    avancar(d, lg, lambda: _tem_ancora(dump_xml(d) or "", POS_EMAIL[1:]))
            lg.info("codigo submetido")
            idx, _ = esperar_varias(POS_EMAIL[1:], 90)  # proxima tela pos-codigo
            idx += 1  # reindexa contra POS_EMAIL

    # [5] senha
    if idx <= 1:
        esperar(ANC_SENHA, 60)
        for tent_senha in range(3):
            preencher_campo(d, "senha", senha, lg)
            # conferência: o campo deve ter EXATAMENTE len(senha) chars (bullets contam)
            xml_chk = dump_xml(d)
            n_bullets = 0
            if xml_chk:
                arv_c = carregar_conteudo(xml_chk)
                for no_c in arv_c.iter():
                    if "EditText" not in (no_c.attrib.get("class") or ""):
                        continue
                    tx_c = no_c.attrib.get("text") or ""
                    ds_c = no_c.attrib.get("content-desc") or ""
                    conteudo = tx_c or ds_c.replace("Senha,", "").strip()
                    if conteudo and "•" in conteudo or (tx_c and conteudo):
                        n_bullets = len(conteudo)
                        break
            if n_bullets and abs(n_bullets - len(senha)) <= 1:
                lg.info(f"senha confere: campo tem {n_bullets} chars, gerada tem {len(senha)}")
                etapa(f"senha confere ({n_bullets}/{len(senha)} chars)", "ok")
            else:
                lg.warning(f"senha DUVIDOSA: campo={n_bullets} vs gerada={len(senha)}")
                etapa(f"atenção: campo senha tem {n_bullets} chars, esperado {len(senha)}", "erro")
            avancar(d, lg)
            xml_now = dump_xml(d)
            fim_v = time.time() + 8
            avancou = False
            while time.time() < fim_v:
                xml_now = dump_xml(d)
                if xml_now and (_tem_ancora(xml_now, POS_EMAIL[2:])
                                or _tem_ancora(xml_now, ["política de privacidade", "termos"])):
                    avancou = True
                    break
                # erro de vazio? sai pra redigitar
                if xml_now and "em branco" in xml_now.lower():
                    break
                time.sleep(POLL)
            if avancou:
                idx, _ = esperar_varias(POS_EMAIL[2:], 30)
                idx += 2
                break
            lg.warning(f"senha tentativa {tent_senha+1}: IG reclamou; redigitando")
        else:
            raise RuntimeError("senha nao foi aceita em 3 tentativas")
        etapa("senha definida")

    # [6] nascimento
    if idx <= 2:
        esperar(ANC_NASC_LABEL, 60)
        # abre o datepicker: se vier o explicativo, fecha e clica no campo
        aberto = False
        for tent_pick in range(5):
            if _picker_aberto(d):
                aberto = True
                break
            xml_t = dump_xml(d) or ""
            # "Saiba mais" / explicativo na frente: fecha e volta
            if "saiba mais" in xml_t.lower() and "data de nascimento (" not in xml_t.lower():
                clicar_desc(d, "Fechar")
                time.sleep(0.4)
            if "ao informar sua data de nascimento" in xml_t.lower() and "ignorar" in xml_t.lower():
                clicar_desc(d, "Ignorar")
                time.sleep(0.4)
            _abrir_campo_data(d, xml_t)
            for _ in range(8):
                if _picker_aberto(d):
                    aberto = True
                    break
                time.sleep(0.3)
            if aberto:
                break
            lg.warning(f"datepicker nao abriu (tent {tent_pick+1})")
            time.sleep(0.5)
        if not aberto:
            raise RuntimeError("datepicker nao abriu (campo de data)")
        # grava e CONFERE o resumo do card antes de seguir (sem isso o IG
        # as vezes segue com a data default e a conta fica com 0 anos)
        for tent_data in range(3):
            definir_data_picker(d, dd, mm, aaaa, lg)
            esperado = f"{int(dd)} de {MESES_LONGOS[int(mm)-1]} de {int(aaaa)}"
            xml_d = dump_xml(d) or ""
            if esperado in xml_d.lower():
                lg.info(f"data gravada e conferida: {esperado}")
                etapa(f"nascimento gravado: {esperado}", "ok")
                break
            lg.warning(f"data nao conferiu (tent {tent_data+1}); refazendo picker")
        else:
            raise RuntimeError("data de nascimento nao confirmou no card")
        avancar(d, lg)
        lg.info(f"nascimento: {dd}/{mm}/{aaaa}")
        idx, _ = esperar_varias(POS_EMAIL[3:], 60)
        idx += 3
    etapa(f"nascimento: {dd}/{mm}/{aaaa}")

    # [7] nome completo
    if idx <= 3:
        esperar(ANC_NOME, 60)
        preencher_campo(d, "nome completo", nome, lg)
        avancar(d, lg)
        etapa(f"nome completo: {nome}")
        idx, _ = esperar_varias(POS_EMAIL[4:], 60)
        idx += 4

    # [8] USERNAME — tenta até aceitar (o IG sugere e recusa os "limpos":
    # sempre manda a variante com sufixo numerico do usernames.py)
    username_final = None
    tt = usernames.Tentativas(PASTA / "user_tentativas.json")
    base_ind = tt.proximo_indice(nome)
    if idx > 4:
        # retomada direto no termos/concordo — username ja foi aceito antes
        try:
            if base_ind > 0:
                username_final = usernames.gerar(nome, base_ind - 1, semente=dados.get("serial", ""))
                lg.info(f"retomada: username previamente aceito (ultimo queimado): {username_final}")
                etapa(f"retomada: username previamente aceito: {username_final}")
        except Exception:
            pass
        if not username_final:
            username_final = f"{re.sub(r'[^a-z0-9]', '', nome.lower())}_resumido"
            lg.warning(f"retomada sem username salvo; usando placeholder: {username_final}")
    if idx <= 4:
        esperar(ANC_USER, 60)

        def _saiu_do_username():
            x = dump_xml(d) or ""
            b = x.lower()
            return ("concordo" in b or "termos" in b or "política de cookies" in b
                    or "política de privacidade" in b
                    or "qual é seu gênero" in b or "qual e seu genero" in b)

        def _tentar(cand):
            """Preenche, avanca e devolve (aceito, recusado)."""
            preencher_campo(d, "nome de usuário", cand, lg)
            fechar_teclado(d, lg)
            time.sleep(0.3)
            bx = bounds_de(d, "Avançar")
            if bx:
                _tap_arvore(d, *bx)
            fim = time.time() + 8
            while time.time() < fim:
                xml = dump_xml(d) or ""
                if not xml:
                    time.sleep(POLL)
                    continue
                if erro_username(xml):
                    return False, True
                if _saiu_do_username():
                    return True, False
                # botao sumiu sem erro e sem avancar: IG validando
                if not bounds_de(d, "Avançar") and not erro_username(xml):
                    time.sleep(POLL)
                    continue
                time.sleep(POLL)
            return False, False

        for k in range(MAX_USER_TENTATIVAS):
            # semente=serial: usernames unicos por device -> evita colisao
            # quando 2+ instancias criam a mesma persona simultaneamente
            cand = usernames.gerar(nome, base_ind + k, semente=dados.get("serial", ""))
            if not cand:
                continue
            etapa(f"username tentativa {k+1}: {cand}")
            aceito, recusado = _tentar(cand)
            tt.marcar_queimado(nome, base_ind + k)
            if aceito:
                lg.info(f"USERNAME ACEITO: {cand}")
                username_final = cand
                etapa(f"username aceito: {cand}", "ok")
                break
            if recusado:
                lg.info(f"user {cand} recusado; proximo")
                # aproveita a sugestao do proprio IG antes de gerar outra
                sug = [x for x in sugestoes_username(dump_xml(d) or "")
                       if x.lower() not in (cand.lower(),)]
                if sug:
                    cand = sug[0]
                    lg.info(f"usando sugestao do IG: {cand}")
                    aceito, _ = _tentar(cand)
                    if aceito:
                        lg.info(f"USERNAME ACEITO (sugestao IG): {cand}")
                        username_final = cand
                        etapa(f"username aceito: {cand}", "ok")
                        break
                continue
            lg.warning(f"user {cand}: sinal ambiguo; tenta o proximo")
        else:
            raise RuntimeError(f"nenhum username aceito em {MAX_USER_TENTATIVAS} tentativas")

    # SALVA CREDENCIAIS IMEDIATAMENTE APOS USERNAME ACEITO
    # (se travar no captcha/onboarding depois, as credenciais nao se perdem)
    if username_final:
        try:
            # PENDENTE: username aceito, mas a conta ainda NAO terminou de criar.
            # So vira CONFIRMADA quando chegar no feed/perfil (mais abaixo).
            destino_cred = salvar_credenciais(dados, username_final, confirmada=False)
            lg.info(f"credenciais salvas em {destino_cred} (PENDENTE - so username aceito)")
            etapa(f"username aceito (pendente): {username_final}", "ok")
        except Exception as _exc_s:
            lg.warning(f"falha salvar credenciais pendente: {_exc_s}")

    # [8.5] Gênero — tela nova do IG (opcional: pode não aparecer)
    xml_gen = dump_xml(d) or ""
    if any(a in xml_gen.lower() for a in ANC_GENERO):
        lg.info("tela de genero detectada")
        bx_fem = bounds_de(d, "Feminino")
        if bx_fem:
            _tap_arvore(d, *bx_fem)
            time.sleep(0.4)
        avancar(d, lg)
        etapa("genero: Feminino")
        time.sleep(1)

    # [9] Concordo
    esperar(ANC_TERMS + ["política de cookies"], 40)
    bx_t = bounds_de(d, "Concordo")
    if bx_t:
        _tap_arvore(d, *bx_t)
    else:
        clicar_desc(d, "Concordo")
    time.sleep(1.5)

    # [10] pos-cadastro: onboarding. Ordem real observada no aparelho:
    #   (as vezes) "Voce enviou uma apelacao/Continuar" -> Concordo ->
    #   notificacoes (PERMITIR) -> contatos (Avançar + PERMITIR) ->
    #   sugestoes de amigos (Pular) -> perfil (Pular) -> telefone (Pular) -> feed
    # Cada tela e opcional: para quando o feed/perfil aparece.
    def _no_app():
        return app_foco(d) == PKG

    def _perfil_ou_feed():
        x = dump_xml(d) or ""
        b = x.lower()
        if "editar perfil" in b or "compartilhar perfil" in b or "bandeja de reels" in b:
            return True
        # feed: barra inferior com as 5 abas + sugestoes
        return b.count('content-desc="perfil"') >= 1 and (
            "sugest" in b or "inicio" in b or "pesquisar" in b)

    def _texto_do_botao(x, textos, qualquer=False):
        for m in re.finditer(r"<node[^>]*?/?>", x):
            f = m.group(0)
            if not qualquer and 'clickable="true"' not in f:
                continue
            t = ((re.search(r'text="([^"]*)"', f) or [None, ""])[1] + " " +
                 (re.search(r'content-desc="([^"]*)"', f) or [None, ""])[1]).lower()
            if any(k in t for k in textos):
                mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
                if mb:
                    l, t_, r_, b_ = map(int, mb.groups())
                    if r_ > l and b_ > t_:
                        return l, t_, r_, b_
        return None

    def _tocar(xml_atual, textos):
        # qualquer=True: acha o botao por TEXTO/desc mesmo sem clickable="true".
        # _tap_arvore: detecta se o dialog eh arvore 1:1 (PermissionController)
        # ou arvore grande (IG) e aplica _FATOR corretamente. Sem isso, dialogs
        # do sistema minimizavam o IG (Sarah ficava em loop na tela contatos).
        bx = _texto_do_botao(xml_atual, textos, qualquer=True)
        if not bx:
            return False
        _tap_arvore(d, *bx)
        return True

    # o IG as vezes devolve pro cadastro ("Insira o email") quando algo falha;
    # nesse caso reinicia o cadastro na mesma sessao em vez de abortar
    def _voltou_pro_cadastro():
        b = (dump_xml(d) or "").lower()
        return "qual é seu email" in b or "insira seu email" in b

    def _botoes(x):
        vis = []
        for _m in re.finditer(r"<node[^>]*?/?>", x):
            _f = _m.group(0)
            if 'clickable="true"' not in _f:
                continue
            _t = ((re.search(r'text="([^"]*)"', _f) or [None, ""])[1] or
                  (re.search(r'content-desc="([^"]*)"', _f) or [None, ""])[1]).strip()
            if _t and _t not in vis:
                vis.append(_t)
        return vis[:8]

    _it = 0
    _last_sig = None
    _same_count = 0
    for _ in range(80):
        if not _no_app():
            esperar_ig_front(d, lg, timeout=20)
        if _perfil_ou_feed():
            break
        if _voltou_pro_cadastro():
            lg.warning("IG voltou para o cadastro; refazendo email")
            raise RuntimeError("cadastro_reiniciado")
        xml = dump_xml(d) or ""
        baixo = xml.lower()
        if not xml:
            time.sleep(0.5)
            continue
        _it += 1
        lg.info(f"onboarding[{_it}] botoes={_botoes(xml)}")

        # Caiu nas configuracoes do Android (fora do IG): BACK e volta pro IG
        if ("com.android.settings" in baixo
                or "configurações de notificação" in baixo
                or "configuracoes de notificacao" in baixo):
            lg.info("tela Settings Android detectada — BACK pra voltar ao IG")
            for _k in range(3):
                _adb(d, "shell", "input", "keyevent", "4", timeout=20)
                time.sleep(0.6)
            esperar_ig_front(d, lg, timeout=10)
            time.sleep(0.8)
            continue

        # TELA "Permitir que o Instagram acesse seu dispositivo" (notificacoes +
        # contatos): USUARIO PEDIU — considera CRIADA aqui e desliga p/ ele
        # finalizar manual (so recusar/aceitar os 2 permissoes = feed).
        # Salva como CONFIRMADA, grava flag e retorna.
        if ("permitir que o instagram acesse seu dispositivo" in baixo
                or "permitir que o instagram acesse o" in baixo):
            lg.warning("TELA NOTIFICACOES atingida — CONTA CRIADA; user finaliza manual")
            etapa("CONTA CRIADA na tela de notificacoes — user finaliza manual", "ok")
            try:
                salvar_credenciais(dados, username_final, confirmada=True)
            except Exception:
                pass
            try:
                serial_s = getattr(d, "serial", None) or _serial_global
                marca = PASTA / "finalizar_notificacao"
                marca.mkdir(exist_ok=True)
                (marca / f"{slug(serial_s)}.flag").write_text(
                    f"{dados.get('nome','')} | {dados.get('email','')} | {username_final} | finalizar_notificacao\n",
                    encoding="utf-8")
            except Exception:
                pass
            return

        # CHECK DE VERIFICACAO HUMANA (humano/captcha): conta JA salva.
        # Para JA no 1o sinal (nao fica brigando com o usuario).
        # IMPORTANTE: "selfie" sozinho NAO dispara — a tela "Adicione uma foto
        # de perfil" tem "fazer uma selfie" como opcao, e nao e verificacao.
        # Verificacao humana real sempre tem "confirme", "humano", "captcha"
        # ou algo bem especifico.
        _vh = ("confirme que você é humano" in baixo
               or "confirme que voce e humano" in baixo
               or "confirme sua identidade" in baixo
               or "verifique que você é" in baixo or "verifique que voce e" in baixo
               or ("selfie" in baixo and ("verificar" in baixo or "identidade" in baixo
                                          or "humano" in baixo or "video selfie" in baixo
                                          or "vídeo selfie" in baixo))
               or "código da imagem" in baixo or "codigo da imagem" in baixo
               or ("gravar vídeo" in baixo and "selfie" in baixo)
               or ("gravar video" in baixo and "selfie" in baixo))
        if _vh:
            lg.warning("VERIFICACAO HUMANA detectada — conta salva; instancia LIGADA p/ voce + ALARME")
            etapa("VERIFICACAO HUMANA: conta criada, instancia fica LIGADA p/ voce", "ok")
            try:
                serial_s = getattr(d, "serial", None) or _serial_global
                marca = PASTA / "verificacao_humana"
                marca.mkdir(exist_ok=True)
                (marca / f"{slug(serial_s)}.flag").write_text(
                    f"{dados.get('nome','')} | {dados.get('email','')} | {username_final} | verificacao\n",
                    encoding="utf-8")
            except Exception:
                pass
            try:
                import subprocess as _spx
                _ps1 = PASTA / "alarme_selfie.ps1"
                if _ps1.exists():
                    _spx.Popen(["powershell", "-ExecutionPolicy", "Bypass",
                                "-WindowStyle", "Hidden", "-File", str(_ps1)],
                               creationflags=0x00000008)  # DETACHED_PROCESS
            except Exception:
                pass
            return

        # RATE LIMIT do IG: dialog "Tente novamente mais tarde / Limitamos a
        # frequencia..." — proxy queimada hoje. ABORTA com sinal especial p/
        # orquestrador desligar instancia e passar pra proxima.
        if ("tente novamente mais tarde" in baixo
                or "limitamos a frequ" in baixo
                or "relatar problema" in baixo):
            lg.warning("RATE LIMIT detectado (IG limitou cadastros nessa proxy)")
            etapa("RATE LIMIT: proxy queimada, aborta p/ proxima instancia", "erro")
            try:
                serial_s = getattr(d, "serial", None) or _serial_global
                marca = PASTA / "rate_limit"
                marca.mkdir(exist_ok=True)
                (marca / f"{slug(serial_s)}.flag").write_text(
                    f"{dados.get('nome','')} | {dados.get('email','')} | rate_limit\n",
                    encoding="utf-8")
            except Exception:
                pass
            raise RuntimeError("rate_limit_proxy")

        # assinatura do estado (pra detectar loop): tela IG "permitir acesse
        # seu dispositivo" + sem dialog PERMITIR = travado esperando algo
        _tem_dialog = "permissioncontroller" in baixo or (
            "permitir" in baixo and "não permitir" in baixo)
        _tela_disp = ("permitir que o instagram acesse seu dispositivo" in baixo
                      or "permitir que o instagram acesse o" in baixo)
        _sig = (_tela_disp, _tem_dialog, "avançar" in baixo, "concordo" in baixo)
        if _sig == _last_sig:
            _same_count += 1
        else:
            _same_count = 0
        _last_sig = _sig

        # "Pular" tem prioridade: e o caminho mais curto em todas as telas
        bx_pular = _texto_do_botao(xml, ["pular"], qualquer=True)
        if "apela" in baixo and ("continuar" in baixo or "concluir" in baixo):
            _tocar(xml, ["continuar", "concluir"])
        elif _tem_dialog:
            # dialog PermissionController aberto: PERMITIR
            # (prioridade sobre "concordo" e sobre Avançar da tela IG atrás)
            bx = _texto_do_botao(xml, ["permitir"], qualquer=True)
            if bx:
                _tap_arvore(d, *bx)
                time.sleep(1.5)  # espera dialog fechar antes do proximo dump
        elif _tela_disp and not _tem_dialog:
            # tela IG "Permitir que o Instagram acesse seu dispositivo?" SEM
            # dialog PermissionController aberto. Texto diz "Em seguida,
            # permita o acesso OU PULE ESSAS ETAPAS" — entao "Avançar" aqui
            # pula. O botao real e um View com resource-id="igds_button"
            # (clickable=true) que envolve o texto "Avançar". Clica nele.
            _bx_btn = None
            for _m in re.finditer(r'<node[^>]*?/?>', xml):
                _f = _m.group(0)
                if 'igds_button' in _f and 'clickable="true"' in _f:
                    _mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', _f)
                    if _mb:
                        _l, _t, _r, _b = map(int, _mb.groups())
                        # pega o botao mais BAIXO na tela (Avançar fica embaixo)
                        if _bx_btn is None or _t > _bx_btn[1]:
                            _bx_btn = (_l, _t, _r, _b)
            if _bx_btn:
                lg.info(f"tela Dispositivo: clicando igds_button Avançar em {_bx_btn}")
                _tap_arvore(d, *_bx_btn)
                time.sleep(1.5)
            elif _texto_do_botao(xml, ["avançar", "avan"], qualquer=True):
                _tocar(xml, ["avançar", "avan"])
        elif "concordo" in baixo:
            _tocar(xml, ["concordo"])
        elif bx_pular:
            _tap_arvore(d, *bx_pular)
        elif _texto_do_botao(xml, ["avançar", "avan"], qualquer=True):
            _tocar(xml, ["avançar", "avan"])
        elif _texto_do_botao(xml, ["continuar"], qualquer=True):
            # tela generica so com "Continuar" (ex.: permissoes) — ja passou pelo
            # _vh acima, entao aqui e seguro avancar
            _tocar(xml, ["continuar"])
        elif "celular" in baixo:
            # dialogo de telefone insistindo: fecha e pula
            caixa_cancelar = _texto_do_botao(xml, ["cancelar"], qualquer=True)
            if caixa_cancelar:
                _tap_arvore(d, *caixa_cancelar)
                time.sleep(0.8)
            _adb(d, "shell", "input", "tap", "968", "156", timeout=20)
        else:
            time.sleep(0.5)
            continue
        lg.info("onboarding: acao aplicada")
        time.sleep(0.8)

    # CONFIRMACAO: chegar no FEED ja conta como conta criada (nao exige a aba
    # perfil aberta). Se ainda nao detectou, espera curto a tela de perfil/feed.
    lg.info(f"onboarding FIM do loop; feed/perfil={_perfil_ou_feed()}")
    if not _perfil_ou_feed():
        try:
            esperar(ANC_PERFIL, 40)
        except Exception:
            if not _perfil_ou_feed():
                raise RuntimeError("onboarding_nao_chegou_no_feed")
    lg.info("CONTA CRIADA - feed/perfil visivel")
    destino = salvar_credenciais(dados, username_final)
    # perfil da modelo (foto/bio/story de CTA) — pulado se --sem-perfil/SEM_PERFIL
    if os.environ.get("SEM_PERFIL") == "1" or dados.get("sem_perfil"):
        lg.info("SEM_PERFIL: pulando aplicacao de perfil (so criar conta)")
        etapa("conta criada (perfil pulado)", "ok")
    else:
        try:
            import midias as _midias
            import perfil_modelo as _pm
            if (_midias.caminho_midia(dados["nome"], "perfil") or
                    _midias.caminho_midia(dados["nome"], "cta") or
                    dados.get("bio") or dados.get("destaque_titulo")):
                _r = _pm.aplicar(dados["serial"], dados)
                lg.info(f"perfil aplicado: {_r}")
                etapa(f"perfil: foto={_r['foto']} bio={_r['bio']} "
                      f"story={_r['story']} destaque={_r['destaque']}")
        except Exception as exc:
            lg.warning(f"perfil falhou (conta ja criada): {exc}")
    lg.info(f"credenciais salvas em {destino.parent.name}/{destino.name}")
    return True

def main():
    argv = sys.argv[1:]
    if len(argv) < 2:
        print("uso: python create_account.py <serial> --json '{...}' | <email> <senha> <nome> [dd/mm/aaaa]")
        return 2
    serial = argv[0]
    _serial_global = serial
    dados = {}
    if argv[1].startswith("--json"):
        dados = json.loads(argv[2]) if len(argv) > 2 else json.loads(sys.stdin.read())
    else:
        _, email, senha, nome = argv[:4]
        dados = {"email": email, "senha": senha, "nome": nome,
                 "nascimento": argv[4] if len(argv) > 4 else "17/02/2001"}
    dados.setdefault("nascimento", "17/02/2001")
    dados["serial"] = serial

    lg = logger_do(serial)
    lg.info(f"INICIO {serial} {dados['email']} user_perfil='{dados['nome']}'")
    try:
        from estado_exec import etapa
        etapa(f"[{dados.get('nome','?')}] criando conta: {dados['email']}")
    except Exception:
        def etapa(m, n="info"): pass
    from tunel import garantir_para_serial
    garantir_para_serial(serial, PASTA / "devices.json")
    # mata uiautomator residual de sessoes anteriores (evita "already registered")
    try:
        import subprocess as _sp
        _sp.run([ADB_EXE, "-s", serial, "shell",
                 "pkill -9 -f uiautomator; pkill -9 -f uia2; pkill -9 -f wetest; true"],
                capture_output=True, timeout=15)
        time.sleep(1)
    except Exception:
        pass
    d = None
    for _tc in range(3):
        try:
            d = u2.connect(serial)
            break
        except Exception as _e:
            try:
                _sp.run([ADB_EXE, "-s", serial, "shell",
                         "pkill -9 -f uiautomator; pkill -9 -f uia2; true"],
                        capture_output=True, timeout=15)
            except Exception:
                pass
            time.sleep(3)
    if d is None:
        raise RuntimeError("u2.connect falhou apos 3 tentativas")
    _calc_fator(d)
    etapa("limpando cache/dados do Instagram...")
    _adb(d, "shell", "am", "force-stop", PKG, timeout=20)
    _adb(d, "shell", "pm", "clear", PKG, timeout=30)
    time.sleep(1)
    etapa("garantindo Instagram em primeiro plano...")
    if not esperar_ig_front(d, lg, timeout=90):
        etapa("IG não abriu em 90s", "erro")
        salvar_dump_falha(serial, "app_nao_abriu", d)
        return 1
    etapa("Instagram em primeiro plano")
    time.sleep(1.5)

    # keepalive: um "echo" a cada 10s mantem o canal adb/tunel quente
    # (sem isso o device cai como 'offline' no meio do fluxo)
    _parar_ka = threading.Event()

    def _keepalive():
        while not _parar_ka.is_set():
            _adb(d, "shell", "echo", ".", timeout=20, tentativas=1)
            _parar_ka.wait(10)

    threading.Thread(target=_keepalive, daemon=True).start()

    for tent in range(1, RETENTATIVAS_PASSO + 1):
        try:
            garantir_para_serial(serial, PASTA / "devices.json")  # tunel pode ter caido
            # mata uiautomator residual antes de conectar
            try:
                import subprocess as _sp2
                _sp2.run([ADB_EXE, "-s", serial, "shell",
                          "pkill -9 -f uiautomator; pkill -9 -f uia2; true"],
                         capture_output=True, timeout=15)
                time.sleep(1)
            except Exception:
                pass
            d = None
            for _rc in range(3):
                try:
                    d = u2.connect(serial)
                    break
                except Exception:
                    try:
                        _sp2.run([ADB_EXE, "-s", serial, "shell",
                                  "pkill -9 -f uiautomator; pkill -9 -f uia2; true"],
                                 capture_output=True, timeout=15)
                    except Exception:
                        pass
                    time.sleep(3)
            if d is None:
                raise RuntimeError("u2.connect falhou apos 3 tentativas")
            rodar_fluxo(d, dados, lg, etapa)
            lg.info("FIM OK")
            etapa(f"CONTA CRIADA ({dados['email']})", "ok")
            salvar_estado(serial, 99)
            return 0
        except Exception as exc:
            lg.error(f"tentativa {tent} falhou: {type(exc).__name__}: {exc}")
            etapa(f"tentativa {tent} falhou: {exc}", "erro")
            salvar_dump_falha(serial, f"tent{tent}", d)
            # rate_limit_proxy: IG bloqueou cadastros nessa proxy hoje.
            # ABORTA create_account imediatamente (nao retenta 6x queimando creditos).
            # O orquestrador le a flag rate_limit/ e desliga a instancia.
            if "rate_limit_proxy" in str(exc):
                lg.warning("rate_limit detectado -> encerrando create_account (sem novas tentativas)")
                etapa("rate_limit: encerra agora, orquestrador desliga", "erro")
                return 2
            time.sleep(3)
    salvar_estado(serial, -1)
    etapa(f"ABORTOU: {dados['email']}", "erro")
    return 1


if __name__ == "__main__":
    sys.exit(main())
