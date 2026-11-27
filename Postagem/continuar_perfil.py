"""Aplica bio + story CTA + destaque na conta JA CRIADA e LOGADA.

Usa resource IDs e bounds exatos extraidos da gravacao em
dumps/nova_perfil/ (feita pelo usuario). Nao mexe em login/cadastro.

Uso:
    python continuar_perfil.py <serial>
"""
from __future__ import annotations
import sys, re, time, json, subprocess
from pathlib import Path

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))

from phonegrid import criar_cliente

DEV_ID_PADRAO = "1738135971715235"   # nova
SERIAL_PADRAO = "127.0.0.1:50662"

ADB_EXE = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"
PKG = "com.instagram.android"

# ------------- persona (lido do campanha.json) -------------
def carregar_persona():
    cfg = json.loads((PASTA / "campanha.json").read_text(encoding="utf-8"))
    return cfg["personas"][0]

# ------------- clientes -------------
PG = criar_cliente()

def cid_do_serial(serial):
    devs = json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))
    for d in devs:
        if d["adb_serial"] == serial:
            return d["id"]
    raise RuntimeError(f"serial {serial} nao encontrado em devices.json")

# ------------- shell wrappers -------------
def sh(cid, cmd, timeout=40):
    out = PG.shell(cid, cmd, timeout=timeout)
    if isinstance(out, bytes):
        out = out.decode("utf-8", errors="replace")
    return out or ""

def dump(cid, timeout=50):
    """Dump XML inteiro (nao trunca em 5000 como cat direto)."""
    sh(cid, "pkill -9 -f uiautomator 2>/dev/null; true", timeout=15)
    sh(cid, "uiautomator dump /sdcard/u.xml >/dev/null 2>&1", timeout=timeout)
    # ler em pedacos ate acabar
    partes = []
    skip = 0
    while True:
        p = sh(cid, f"tail -c +{skip+1} /sdcard/u.xml | head -c 5000", timeout=15)
        if not p:
            break
        partes.append(p)
        if len(p) < 4500:
            break
        skip += len(p)
    return "".join(partes)

def tap(cid, x, y):
    sh(cid, f"input tap {x} {y}", timeout=10)

def swipe(cid, x1, y1, x2, y2, ms=400):
    sh(cid, f"input swipe {x1} {y1} {x2} {y2} {ms}", timeout=15)

def digitar(serial, texto):
    """Usa adb shell input text — escapa espacos."""
    esc = texto.replace(" ", "%s").replace("'", "\\'").replace('"', '\\"')
    subprocess.run([ADB_EXE, "-s", serial, "shell", f"input text '{esc}'"],
                   capture_output=True, timeout=30)

def push_foto(serial, caminho_local, nome_remoto=None):
    nome_remoto = nome_remoto or Path(caminho_local).name
    destino = f"/sdcard/Download/{nome_remoto}"
    subprocess.run([ADB_EXE, "-s", serial, "push", caminho_local, destino],
                   capture_output=True, timeout=120)
    # notifica o media scanner
    sh(cid_global, f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{destino}", timeout=30)
    time.sleep(1.5)
    return destino

# ------------- helpers de busca no XML -------------
def bounds_por_rid(xml, rid_frag):
    """Retorna (cx, cy) do primeiro node com resource-id contendo rid_frag."""
    for m in re.finditer(r"<node[^>]*>", xml):
        f = m.group(0)
        rid = (re.search(r'resource-id="([^"]*)"', f) or ['', ''])[1]
        if rid_frag not in rid:
            continue
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if mb:
            l, t, r, b = map(int, mb.groups())
            return ((l + r) // 2, (t + b) // 2), (l, t, r, b)
    return None, None

def bounds_por_texto_exato(xml, texto, clickable_only=True):
    """Match EXATO em text ou content-desc (sem substring)."""
    alvo = texto.lower()
    for m in re.finditer(r"<node[^>]*>", xml):
        f = m.group(0)
        if clickable_only and 'clickable="true"' not in f:
            continue
        txt = (re.search(r'text="([^"]*)"', f) or ['', ''])[1]
        desc = (re.search(r'content-desc="([^"]*)"', f) or ['', ''])[1]
        if txt.lower() == alvo or desc.lower() == alvo:
            mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
            if mb:
                l, t, r, b = map(int, mb.groups())
                return ((l + r) // 2, (t + b) // 2), (l, t, r, b)
    return None, None

def esperar_rid(cid, rid_frag, timeout=20):
    fim = time.time() + timeout
    while time.time() < fim:
        xml = dump(cid)
        c, _ = bounds_por_rid(xml, rid_frag)
        if c:
            return xml
        time.sleep(1)
    return None

def esperar_texto(cid, texto, timeout=20, exato=True):
    fim = time.time() + timeout
    while time.time() < fim:
        xml = dump(cid)
        if exato:
            c, _ = bounds_por_texto_exato(xml, texto)
            if c:
                return xml
        else:
            if texto.lower() in xml.lower():
                return xml
        time.sleep(1)
    return None

# ------------- acoes -------------
cid_global = None
serial_global = None

def ir_pro_perfil(cid):
    """Toca na aba perfil (profile_tab) na barra inferior."""
    for _ in range(3):
        xml = dump(cid)
        c, _ = bounds_por_rid(xml, "profile_tab")
        if c:
            tap(cid, c[0], c[1])
            time.sleep(2.5)
            xml2 = dump(cid)
            if bounds_por_rid(xml2, "reel_empty_badge")[0] or \
               bounds_por_texto_exato(xml2, "Editar perfil")[0]:
                return True
        time.sleep(1)
    return False

def aplicar_bio(cid, bio):
    print("[bio] indo pro perfil...")
    if not ir_pro_perfil(cid):
        print("[bio] FALHA: nao chegou no perfil")
        return False
    print("[bio] clicando Editar perfil...")
    xml = dump(cid)
    c, _ = bounds_por_texto_exato(xml, "Editar perfil")
    if not c:
        print("[bio] FALHA: sem botao Editar perfil")
        return False
    tap(cid, c[0], c[1])
    time.sleep(2.5)
    # tela de editar perfil: procura o item "Bio" (texto exato)
    xml = dump(cid)
    c, _ = bounds_por_texto_exato(xml, "Bio", clickable_only=False)
    if not c:
        # scroll e tenta de novo
        swipe(cid, 540, 1800, 540, 600, 400)
        time.sleep(1)
        xml = dump(cid)
        c, _ = bounds_por_texto_exato(xml, "Bio", clickable_only=False)
    if not c:
        print("[bio] FALHA: sem item Bio")
        return False
    tap(cid, c[0], c[1])
    time.sleep(2)
    # tela Bio: procura o campo (prism_form_field_container)
    xml = esperar_rid(cid, "prism_form_field_container", timeout=10)
    if not xml:
        print("[bio] FALHA: editor bio nao abriu")
        return False
    c, bx = bounds_por_rid(xml, "prism_form_field_container")
    tap(cid, c[0], c[1])
    time.sleep(1)
    # limpa o campo (seleciona tudo e deleta)
    sh(cid, "input keyevent KEYCODE_MOVE_END", timeout=5)
    sh(cid, "input keyevent " + " ".join(["67"] * 300), timeout=20)
    time.sleep(0.5)
    # digita bio
    digitar(serial_global, bio)
    time.sleep(1.5)
    # Concluir (action_bar_button_action)
    xml = dump(cid)
    c, _ = bounds_por_rid(xml, "action_bar_button_action")
    if not c:
        c, _ = bounds_por_texto_exato(xml, "Concluir")
    if c:
        tap(cid, c[0], c[1])
        time.sleep(2)
    print("[bio] OK")
    return True

def criar_story_cta(cid, caminho_foto, titulo, link):
    """1) Push foto, 2) Adicionar ao story no perfil, 3) Galeria, 4) Figurinhas>Link, 5) URL + CTA, 6) Seu story."""
    if not Path(caminho_foto).exists():
        print(f"[story] foto nao existe: {caminho_foto}")
        return False
    print(f"[story] push {caminho_foto}")
    push_foto(serial_global, caminho_foto)
    # vai pro perfil
    if not ir_pro_perfil(cid):
        return False
    # clica Adicionar ao story (reel_empty_badge)
    xml = dump(cid)
    c, _ = bounds_por_rid(xml, "reel_empty_badge")
    if not c:
        c, _ = bounds_por_texto_exato(xml, "Adicionar ao story", clickable_only=False)
    if not c:
        # fallback: toca no proprio avatar
        c, _ = bounds_por_rid(xml, "row_profile_header_imageview_frame_")
    if not c:
        print("[story] FALHA: sem botao Adicionar ao story")
        return False
    print("[story] clicando Adicionar ao story...")
    tap(cid, c[0], c[1])
    time.sleep(3)
    # pode abrir dialog de permissao de fotos
    xml = dump(cid)
    if "PERMITIR TUDO" in xml.upper() or "permitir tudo" in xml.lower():
        print("[story] dialog galeria -> PERMITIR TUDO")
        c, _ = bounds_por_texto_exato(xml, "PERMITIR TUDO")
        if c:
            tap(cid, c[0], c[1])
            time.sleep(2.5)
    # tela pre-capture ou galeria: procura primeira miniatura
    # IG abre diretamente na galeria (grid de fotos). Primeira foto geralmente
    # no topo esquerdo apos a lista de aba.
    xml = dump(cid)
    foto_bx = None
    for m in re.finditer(r'<node[^>]*>', xml):
        f = m.group(0)
        if "ImageView" not in f:
            continue
        if "ic_" in f or "icon" in f.lower() or 'content-desc=""' not in f and 'content-desc="Mídia' not in f:
            pass
        # procura imagens grandes (>300px)
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if not mb:
            continue
        l, t, r, b = map(int, mb.groups())
        if r - l < 300 or b - t < 300:
            continue
        if t < 200 or t > 2000:   # tem que estar na area da galeria
            continue
        foto_bx = ((l + r) // 2, (t + b) // 2)
        break
    if foto_bx:
        print(f"[story] tocando primeira foto em {foto_bx}")
        tap(cid, foto_bx[0], foto_bx[1])
        time.sleep(2.5)
    else:
        print("[story] nenhuma miniatura obvia encontrada; seguindo mesmo assim")

    # agora deve estar no story editor (ou passou direto)
    # clica em Figurinhas (asset_button @ [906,186][1050,330] centro=[978,258])
    xml = esperar_rid(cid, "asset_button", timeout=15) or dump(cid)
    c, _ = bounds_por_rid(xml, "asset_button")
    if not c:
        # fallback: coord gravada
        c = (978, 258)
    print(f"[story] clicando Figurinhas em {c}")
    tap(cid, c[0], c[1])
    time.sleep(2)
    # lista de figurinhas: procurar "Link" (texto EXATO)
    xml = dump(cid)
    c, _ = bounds_por_texto_exato(xml, "Link")
    if not c:
        # scroll pra baixo pra achar
        for _ in range(4):
            swipe(cid, 540, 1800, 540, 800, 300)
            time.sleep(0.8)
            xml = dump(cid)
            c, _ = bounds_por_texto_exato(xml, "Link")
            if c:
                break
    if not c:
        print("[story] FALHA: sem figurinha Link")
        return False
    print(f"[story] clicando figurinha Link em {c}")
    tap(cid, c[0], c[1])
    time.sleep(2)
    # link editor: campo URL (link_sticker_list_web_url_edit_text)
    xml = esperar_rid(cid, "link_sticker_list_web_url_edit_text", timeout=10)
    if not xml:
        print("[story] FALHA: editor de link nao abriu")
        return False
    c, _ = bounds_por_rid(xml, "link_sticker_list_web_url_edit_text")
    tap(cid, c[0], c[1])
    time.sleep(1)
    sh(cid, "input keyevent KEYCODE_MOVE_END", timeout=5)
    sh(cid, "input keyevent " + " ".join(["67"] * 60), timeout=15)
    time.sleep(0.5)
    digitar(serial_global, link)
    time.sleep(1.5)
    # personalizar texto da figurinha (link_sticker_custom_cta_row)
    if titulo:
        xml = dump(cid)
        c, _ = bounds_por_rid(xml, "link_sticker_custom_cta_row")
        if c:
            print("[story] abrindo Personalizar texto...")
            tap(cid, c[0], c[1])
            time.sleep(2)
            xml = dump(cid)
            # procura EditText vazio
            for m in re.finditer(r'<node[^>]*>', xml):
                f = m.group(0)
                if "EditText" not in f:
                    continue
                mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
                if mb:
                    l, t, r, b = map(int, mb.groups())
                    tap(cid, (l + r) // 2, (t + b) // 2)
                    time.sleep(0.6)
                    sh(cid, "input keyevent " + " ".join(["67"] * 30), timeout=10)
                    digitar(serial_global, titulo)
                    time.sleep(1)
                    break
            # Concluir (botao done canto superior direito ~ [924,513][1068,657])
            tap(cid, 996, 585)
            time.sleep(2)
    # confirma link (botao done se nao foi no passo anterior)
    xml = dump(cid)
    if "link_sticker_list_web_url_edit_text" in xml:
        tap(cid, 996, 585)
        time.sleep(2)
    # story editor com sticker: centraliza o sticker (drag pro meio)
    # (opcional - pode ja estar no meio)
    # publica: Seu story (your_story_share_shortcut_button @ [36,2217][456,2349])
    xml = esperar_rid(cid, "your_story_share_shortcut_button", timeout=10) or dump(cid)
    c, _ = bounds_por_rid(xml, "your_story_share_shortcut_button")
    if not c:
        c, _ = bounds_por_texto_exato(xml, "Seu story")
    if not c:
        print("[story] FALHA: sem botao Seu story")
        return False
    print("[story] publicando (Seu story)...")
    tap(cid, c[0], c[1])
    time.sleep(5)
    print("[story] OK")
    return True

def destacar_story(cid, titulo):
    # apos publicar, IG mostra tela do story publicado com botao Destacar
    # mas pode voltar pro perfil primeiro
    print("[destaque] procurando botao Destacar...")
    xml = esperar_rid(cid, "toolbar_highlights_button", timeout=15)
    if not xml:
        # ir pro perfil e abrir o story
        if not ir_pro_perfil(cid):
            return False
        xml = dump(cid)
        # toca no avatar (story ativo)
        c, _ = bounds_por_rid(xml, "row_profile_header_imageview_frame_")
        if c:
            tap(cid, c[0], c[1])
            time.sleep(3)
        xml = esperar_rid(cid, "toolbar_highlights_button", timeout=10)
    if not xml:
        print("[destaque] FALHA: sem toolbar Destacar")
        return False
    c, _ = bounds_por_rid(xml, "toolbar_highlights_button")
    tap(cid, c[0], c[1])
    time.sleep(3)
    # tela de destaque: digita titulo
    xml = dump(cid)
    for m in re.finditer(r'<node[^>]*>', xml):
        f = m.group(0)
        if "EditText" not in f:
            continue
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if mb:
            l, t, r, b = map(int, mb.groups())
            tap(cid, (l + r) // 2, (t + b) // 2)
            time.sleep(0.5)
            sh(cid, "input keyevent " + " ".join(["67"] * 30), timeout=10)
            digitar(serial_global, titulo)
            time.sleep(1)
            break
    # Avançar / Adicionar
    xml = dump(cid)
    for alvo in ("Adicionar", "Avançar", "Concluir"):
        c, _ = bounds_por_texto_exato(xml, alvo)
        if c:
            tap(cid, c[0], c[1])
            time.sleep(3)
            break
    # tela final: Ver no perfil ou Concluir (negative_button)
    xml = esperar_rid(cid, "negative_button", timeout=10) or dump(cid)
    c, _ = bounds_por_rid(xml, "negative_button")
    if not c:
        c, _ = bounds_por_texto_exato(xml, "Concluir")
    if c:
        tap(cid, c[0], c[1])
        time.sleep(2)
    print("[destaque] OK")
    return True

def main():
    global cid_global, serial_global
    argv = sys.argv[1:]
    serial = argv[0] if argv else SERIAL_PADRAO
    serial_global = serial
    cid_global = cid_do_serial(serial) if any(d.get("adb_serial") == serial for d in json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))) else DEV_ID_PADRAO
    cid = cid_global
    print(f"[init] serial={serial} cid={cid}")

    persona = carregar_persona()
    nome = persona["nome"]
    print(f"[init] persona={nome}")

    # 1) bio
    bio = persona.get("bio", "")
    if bio:
        aplicar_bio(cid, bio)
    else:
        print("[bio] sem bio configurada")

    # 2) story cta
    foto_cta = PASTA / "midias" / nome.replace(" ", "_") / persona.get("foto_cta", "")
    if foto_cta.exists():
        ok_story = criar_story_cta(cid, str(foto_cta),
                                    persona.get("cta_titulo", ""),
                                    persona.get("cta_link", ""))
    else:
        print(f"[story] foto CTA nao existe: {foto_cta}")
        ok_story = False

    # 3) destaque (so se story publicado)
    if ok_story and persona.get("destaque_titulo"):
        destacar_story(cid, persona["destaque_titulo"])
    else:
        print("[destaque] pulando (story nao publicado ou sem titulo)")

    print("[FIM]")
    return 0

if __name__ == "__main__":
    sys.exit(main())
