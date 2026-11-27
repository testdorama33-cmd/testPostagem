"""perfil_modelo.py — aplica foto de perfil, bio e story CTA numa conta IG recem-criada.

Uso:
    python perfil_modelo.py <serial> --json '<persona_json>'

Persona JSON (campos relevantes):
    nome, bio, cta_titulo, cta_link, foto_perfil, foto_cta, destaque_titulo

Fluxos mapeados via dumps/nova_perfil/ (gravacao do recorder.py):
    FOTO    : Perfil -> Editar perfil -> Editar foto ou avatar -> Escolher da biblioteca -> primeira miniatura -> Concluir
    BIO     : Perfil -> Editar perfil -> Bio (row) -> digita -> Concluir
    STORY   : Perfil -> Criar novo (+) -> Criar novo story -> PERMITIR TUDO (galeria) ->
              primeira miniatura -> Figurinhas (asset_button) -> "Figurinha de link" ->
              URL em link_sticker_list_web_url_edit_text -> Personalizar texto da figurinha ->
              link_sticker_custom_cta_edit_tex -> Done (link_sticker_list_done_icon_button) ->
              Seu story (your_story_share_shortcut_button)
    DESTAQUE: best-effort. IG bloqueia abrir reel viewer do proprio user em contas novas
              nessa versao. Se falhar, pula e deixa pro usuario fazer manual.
"""
from __future__ import annotations
import sys, re, time, json, subprocess
from pathlib import Path

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))
import midias
from phonegrid import criar_cliente

ADB_EXE = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"

# --------------------------------------------------- sessao
_pg = None
_cid_cache = {}

def pg():
    global _pg
    if _pg is None:
        _pg = criar_cliente()
    return _pg

def cid_do_serial(serial):
    if serial in _cid_cache:
        return _cid_cache[serial]
    devs = json.loads((PASTA / "devices.json").read_text(encoding="utf-8"))
    for d in devs:
        if d.get("adb_serial") == serial:
            _cid_cache[serial] = d["id"]
            return d["id"]
    raise RuntimeError(f"serial {serial} nao em devices.json")

# --------------------------------------------------- shell / dump / taps
def sh(serial, cmd, timeout=40):
    cid = cid_do_serial(serial)
    out = pg().shell(cid, cmd, timeout=timeout)
    if isinstance(out, bytes):
        out = out.decode("utf-8", errors="replace")
    return out or ""

def dump(serial, timeout=50):
    cid = cid_do_serial(serial)
    pg().shell(cid, "pkill -9 -f uiautomator 2>/dev/null; true", timeout=15)
    pg().shell(cid, "uiautomator dump /sdcard/u.xml >/dev/null 2>&1", timeout=timeout)
    parts, skip = [], 0
    while True:
        p = pg().shell(cid, f"tail -c +{skip+1} /sdcard/u.xml | head -c 5000", timeout=15)
        if not p:
            break
        parts.append(p if isinstance(p, str) else p.decode("utf-8", errors="replace"))
        if len(p) < 4500:
            break
        skip += len(p)
    return "".join(parts)

def tap(serial, x, y):
    sh(serial, f"input tap {x} {y}", timeout=10)

def swipe(serial, x1, y1, x2, y2, ms=400):
    sh(serial, f"input swipe {x1} {y1} {x2} {y2} {ms}", timeout=15)

def back(serial):
    sh(serial, "input keyevent 4", timeout=5)

def _tem_unicode_fora_ascii(s):
    """True se o texto tem caracter fora do ASCII (emoji, acento especial, etc)."""
    return any(ord(c) > 127 for c in s)

def _digitar_clipboard(serial, texto):
    """Cola texto via clipboard. Suporta emoji e todo unicode.
    Setpoint o clipboard via `service call clipboard` e cola com KEYCODE_PASTE (279)."""
    # metodo robusto: usa cmd clipboard set-primary (API 29+); fallback via am broadcast
    import base64 as _b64, json as _json
    try:
        # cmd disponivel em Android 10+
        # escape single quotes no shell
        esc = texto.replace("'", "'\\''")
        # usa echo -n + pipe | xclip-like isnt available; vamos usar cmd se existir
        # tentativa 1: service call clipboard
        # mais confiavel: usar `am start` com Intent.ACTION_PROCESS_TEXT nao ajuda
        # abordagem: escrever num arquivo no device e usar Content Provider do clipboard
        # Simplificação: usa "input text" com escape %s pra espacos.
        # Pra emoji, usa setprop + cat
        # Caminho final: usa "cmd clipboard set-primary" (Android 10+)
        import subprocess as _sp
        _sp.run([ADB_EXE, "-s", serial, "shell",
                 f"cmd clipboard set-primary '{esc}'"],
                capture_output=True, timeout=15)
        time.sleep(0.3)
        # cola (KEYCODE_PASTE = 279)
        _sp.run([ADB_EXE, "-s", serial, "shell", "input keyevent 279"],
                capture_output=True, timeout=10)
        return True
    except Exception:
        return False

def digitar(serial, texto):
    """Digita via adb shell input text. Se tiver unicode fora ASCII, usa clipboard."""
    if _tem_unicode_fora_ascii(texto):
        if _digitar_clipboard(serial, texto):
            return
    # fallback ASCII via input text
    s = texto.replace(" ", "%s")
    for c in "&?#()<>|;*$`":
        s = s.replace(c, chr(92) + c)
    try:
        subprocess.run([ADB_EXE, "-s", serial, "shell", "input", "text", s],
                       capture_output=True, timeout=30)
    except Exception:
        pass

def push_foto(serial, caminho_local):
    nome = Path(caminho_local).name
    destino = f"/sdcard/Download/{nome}"
    subprocess.run([ADB_EXE, "-s", serial, "push", caminho_local, destino],
                   capture_output=True, timeout=120)
    sh(serial, f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{destino}",
       timeout=30)
    time.sleep(2)
    return destino

# --------------------------------------------------- busca no XML
def bounds_por_rid(xml, rid_frag, want_click=True):
    for m in re.finditer(r"<node[^>]*>", xml):
        f = m.group(0)
        rid = (re.search(r'resource-id="([^"]*)"', f) or ["", ""])[1]
        if rid_frag not in rid:
            continue
        if want_click and 'clickable="true"' not in f:
            continue
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if mb:
            l, t, r, b = map(int, mb.groups())
            return ((l + r) // 2, (t + b) // 2), (l, t, r, b)
    return None, None

def bounds_por_texto_exato(xml, texto, want_click=True):
    alvo = texto.lower()
    for m in re.finditer(r"<node[^>]*>", xml):
        f = m.group(0)
        if want_click and 'clickable="true"' not in f:
            continue
        txt = (re.search(r'text="([^"]*)"', f) or ["", ""])[1]
        desc = (re.search(r'content-desc="([^"]*)"', f) or ["", ""])[1]
        if txt.lower() == alvo or desc.lower() == alvo:
            mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
            if mb:
                l, t, r, b = map(int, mb.groups())
                return ((l + r) // 2, (t + b) // 2), (l, t, r, b)
    return None, None

def texto_em(xml, texto):
    """Busca substring. Retorna (center, bounds) do node clickable que CONTEM o texto ou None."""
    for m in re.finditer(r"<node[^>]*>", xml):
        f = m.group(0)
        if 'clickable="true"' not in f:
            continue
        txt = (re.search(r'text="([^"]*)"', f) or ["", ""])[1]
        desc = (re.search(r'content-desc="([^"]*)"', f) or ["", ""])[1]
        if texto.lower() in (txt + " " + desc).lower():
            mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
            if mb:
                l, t, r, b = map(int, mb.groups())
                return ((l + r) // 2, (t + b) // 2), (l, t, r, b)
    return None, None

def esperar_rid(serial, rid_frag, timeout=20):
    fim = time.time() + timeout
    while time.time() < fim:
        xml = dump(serial)
        c, _ = bounds_por_rid(xml, rid_frag)
        if c:
            return xml
        time.sleep(1)
    return None

def esperar_texto(serial, texto, timeout=20, exato=True):
    fim = time.time() + timeout
    while time.time() < fim:
        xml = dump(serial)
        if exato:
            c, _ = bounds_por_texto_exato(xml, texto)
            if c:
                return xml
        else:
            if texto.lower() in xml.lower():
                return xml
        time.sleep(1)
    return None

# --------------------------------------------------- navegacao
def ir_pro_perfil(serial):
    """Toca na aba Perfil. Confirma via Editar perfil visivel."""
    for _ in range(4):
        xml = dump(serial)
        c, _ = bounds_por_rid(xml, "profile_tab")
        if c:
            tap(serial, *c)
            time.sleep(3)
            xml2 = dump(serial)
            if bounds_por_texto_exato(xml2, "Editar perfil")[0]:
                return True
        time.sleep(1)
    return False

def ir_pra_edicao_perfil(serial):
    """Entra em Editar perfil."""
    if not ir_pro_perfil(serial):
        return False
    xml = dump(serial)
    c, _ = bounds_por_texto_exato(xml, "Editar perfil")
    if not c:
        return False
    tap(serial, *c)
    time.sleep(3)
    return esperar_texto(serial, "Editar perfil", timeout=10, exato=True) is not None or \
           esperar_rid(serial, "change_avatar_button", timeout=5) is not None

# --------------------------------------------------- ACAO 1: FOTO DE PERFIL
def aplicar_foto_perfil(serial, caminho_foto):
    """Perfil -> Editar perfil -> Editar foto ou avatar -> Escolher da biblioteca -> primeira miniatura -> Concluir."""
    if not caminho_foto or not Path(caminho_foto).exists():
        print(f"[foto] foto nao existe: {caminho_foto}")
        return False
    print(f"[foto] push {Path(caminho_foto).name}")
    push_foto(serial, caminho_foto)
    if not ir_pra_edicao_perfil(serial):
        print("[foto] nao abriu edit perfil")
        return False
    # change_avatar_button
    xml = dump(serial)
    c, _ = bounds_por_rid(xml, "change_avatar_button")
    if not c:
        c, _ = bounds_por_texto_exato(xml, "Editar foto ou avatar")
    if not c:
        print("[foto] sem botao Editar foto ou avatar")
        return False
    tap(serial, *c); time.sleep(3)
    # bottom sheet com "Escolher da biblioteca"
    xml = dump(serial)
    c, _ = bounds_por_texto_exato(xml, "Escolher da biblioteca")
    if not c:
        print("[foto] sem Escolher da biblioteca")
        return False
    tap(serial, *c); time.sleep(4)
    # galeria aberta - primeira foto geralmente em (136, 1613) ou similar; usa gallery_grid_item_thumbnail
    xml = dump(serial)
    primeiro_thumb = None
    for m in re.finditer(r"<node[^>]*>", xml):
        f = m.group(0)
        rid = (re.search(r'resource-id="([^"]*)"', f) or ["", ""])[1]
        if "gallery_grid_item_thumbnail" not in rid:
            continue
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if mb:
            l, t, r, b = map(int, mb.groups())
            primeiro_thumb = ((l + r) // 2, (t + b) // 2)
            break
    if not primeiro_thumb:
        print("[foto] sem miniaturas na galeria")
        return False
    tap(serial, *primeiro_thumb); time.sleep(2)
    # Concluir no topo direito
    xml = dump(serial)
    c, _ = bounds_por_texto_exato(xml, "Concluir")
    if c:
        tap(serial, *c); time.sleep(4)
    else:
        tap(serial, 996, 156); time.sleep(4)
    print("[foto] OK")
    return True

# --------------------------------------------------- ACAO 2: BIO
def aplicar_bio(serial, bio):
    """Perfil -> Editar perfil -> Bio -> digita -> Concluir.
    Usa texto EXATO 'Bio' pra evitar clicar em 'Bio e links' ou similar."""
    if not bio:
        return False
    if not ir_pra_edicao_perfil(serial):
        print("[bio] nao abriu edit perfil")
        return False
    xml = dump(serial)
    # procura primeiro rid=bio (clickable ou nao), pega o row pai clickable
    bio_bounds = None
    for m in re.finditer(r"<node[^>]*>", xml):
        f = m.group(0)
        rid = (re.search(r'resource-id="([^"]*)"', f) or ["", ""])[1]
        if rid.endswith(":id/bio"):
            mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
            if mb:
                l, t, r, b = map(int, mb.groups())
                bio_bounds = ((l + r) // 2, (t + b) // 2)
                break
    if not bio_bounds:
        # fallback: clica na linha que contem texto "Bio" exato num cell
        c, _ = bounds_por_texto_exato(xml, "Bio", want_click=False)
        if c:
            bio_bounds = c
    if not bio_bounds:
        print("[bio] sem campo Bio")
        return False
    tap(serial, *bio_bounds); time.sleep(3)
    # tela Bio editor: prism_form_field_container
    xml = esperar_rid(serial, "prism_form_field_container", timeout=10)
    if not xml:
        # pode ter aberto direto com teclado - tenta mesmo assim
        xml = dump(serial)
    c, _ = bounds_por_rid(xml, "prism_form_field_container")
    if c:
        tap(serial, *c); time.sleep(1)
    # limpa campo
    sh(serial, "input keyevent KEYCODE_MOVE_END", timeout=5)
    sh(serial, "input keyevent " + " ".join(["67"] * 300), timeout=20)
    time.sleep(0.5)
    # digita
    # troca \n por tecla ENTER
    partes = bio.split("\n")
    for i, p in enumerate(partes):
        if p:
            digitar(serial, p)
        if i < len(partes) - 1:
            sh(serial, "input keyevent 66", timeout=5)  # ENTER
            time.sleep(0.3)
    time.sleep(1)
    # Concluir (action_bar_button_action)
    xml = dump(serial)
    c, _ = bounds_por_rid(xml, "action_bar_button_action")
    if not c:
        c, _ = bounds_por_texto_exato(xml, "Concluir")
    if c:
        tap(serial, *c); time.sleep(3)
    print("[bio] OK")
    return True

# --------------------------------------------------- ACAO 3: STORY CTA
def criar_story_cta(serial, caminho_foto, cta_titulo, cta_link):
    """Perfil -> Criar novo -> Criar novo story -> galeria -> figurinha Link -> URL+CTA -> Seu story."""
    if not caminho_foto or not Path(caminho_foto).exists():
        print(f"[story] foto cta nao existe: {caminho_foto}")
        return False
    if not cta_link:
        print("[story] sem link cta")
        return False
    print(f"[story] push {Path(caminho_foto).name}")
    push_foto(serial, caminho_foto)
    # forca fechar qq modal e abre perfil
    for _ in range(3):
        back(serial); time.sleep(0.5)
    if not ir_pro_perfil(serial):
        print("[story] nao abriu perfil")
        return False
    # Criar novo (+ canto esq topo)
    xml = dump(serial)
    c, _ = bounds_por_rid(xml, "profile_header_create_button")
    if not c:
        c = (72, 156)
    tap(serial, *c); time.sleep(3)
    # bottom sheet: "Criar novo story"
    xml = esperar_texto(serial, "Criar novo story", timeout=8) or dump(serial)
    c, _ = bounds_por_texto_exato(xml, "Criar novo story", want_click=False)
    if not c:
        print("[story] sem opcao Criar novo story")
        return False
    tap(serial, *c); time.sleep(4)
    # dialog galeria "PERMITIR TUDO"
    xml = dump(serial)
    c, _ = bounds_por_texto_exato(xml, "PERMITIR TUDO")
    if c:
        print("[story] permitindo galeria")
        tap(serial, *c); time.sleep(4)
    # galeria aberta: primeira miniatura (push foi recente, deve estar no topo)
    xml = esperar_rid(serial, "gallery_grid_item_thumbnail", timeout=10) or dump(serial)
    primeiro = None
    for m in re.finditer(r"<node[^>]*>", xml):
        f = m.group(0)
        rid = (re.search(r'resource-id="([^"]*)"', f) or ["", ""])[1]
        if "gallery_grid_item_thumbnail" not in rid:
            continue
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if mb:
            l, t, r, b = map(int, mb.groups())
            primeiro = ((l + r) // 2, (t + b) // 2)
            break
    if not primeiro:
        print("[story] sem miniaturas na galeria")
        return False
    tap(serial, *primeiro); time.sleep(3)
    # story editor: asset_button (figurinhas)
    xml = esperar_rid(serial, "asset_button", timeout=10) or dump(serial)
    c, _ = bounds_por_rid(xml, "asset_button")
    if not c:
        c = (978, 258)
    print("[story] abrindo figurinhas")
    tap(serial, *c); time.sleep(3)
    # lista figurinhas: "Figurinha de link" (content-desc)
    xml = dump(serial)
    link_bounds = None
    for m in re.finditer(r"<node[^>]*>", xml):
        f = m.group(0)
        desc = (re.search(r'content-desc="([^"]*)"', f) or ["", ""])[1]
        if desc.lower() == "figurinha de link":
            mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
            if mb:
                l, t, r, b = map(int, mb.groups())
                link_bounds = ((l + r) // 2, (t + b) // 2)
                break
    if not link_bounds:
        # scroll pra baixo pra achar
        for _ in range(4):
            swipe(serial, 540, 1800, 540, 800, 300); time.sleep(0.8)
            xml = dump(serial)
            for m in re.finditer(r"<node[^>]*>", xml):
                f = m.group(0)
                desc = (re.search(r'content-desc="([^"]*)"', f) or ["", ""])[1]
                if desc.lower() == "figurinha de link":
                    mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
                    if mb:
                        l, t, r, b = map(int, mb.groups())
                        link_bounds = ((l + r) // 2, (t + b) // 2)
                        break
            if link_bounds:
                break
    if not link_bounds:
        print("[story] sem figurinha de link")
        return False
    print("[story] clicando figurinha link")
    tap(serial, *link_bounds); time.sleep(3)
    # link editor: campo URL
    xml = esperar_rid(serial, "link_sticker_list_web_url_edit_text", timeout=10)
    if not xml:
        print("[story] editor link nao abriu")
        return False
    c, _ = bounds_por_rid(xml, "link_sticker_list_web_url_edit_text")
    tap(serial, *c); time.sleep(1)
    sh(serial, "input keyevent KEYCODE_MOVE_END", timeout=5)
    sh(serial, "input keyevent " + " ".join(["67"] * 60), timeout=15)
    time.sleep(0.5)
    print(f"[story] digitando URL: {cta_link[:50]}...")
    digitar(serial, cta_link)
    time.sleep(1.5)
    # personaliza texto
    if cta_titulo:
        xml = dump(serial)
        c, _ = bounds_por_rid(xml, "link_sticker_custom_cta_row")
        if c:
            tap(serial, *c); time.sleep(2)
            # procura link_sticker_custom_cta_edit_tex
            xml = esperar_rid(serial, "link_sticker_custom_cta_edit_tex", timeout=5) or dump(serial)
            c, _ = bounds_por_rid(xml, "link_sticker_custom_cta_edit_tex")
            if not c:
                # fallback: maior EditText
                maior = None; max_area = 0
                for m in re.finditer(r"<node[^>]*>", xml):
                    f = m.group(0)
                    if "EditText" not in f:
                        continue
                    mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
                    if mb:
                        l, t, r, b = map(int, mb.groups())
                        area = (r - l) * (b - t)
                        if area > max_area:
                            max_area = area
                            maior = ((l + r) // 2, (t + b) // 2)
                c = maior
            if c:
                tap(serial, *c); time.sleep(0.8)
                sh(serial, "input keyevent " + " ".join(["67"] * 30), timeout=10)
                print(f"[story] digitando CTA: {cta_titulo}")
                digitar(serial, cta_titulo)
                time.sleep(1)
    # Done do link
    xml = dump(serial)
    c, _ = bounds_por_rid(xml, "link_sticker_list_done_icon_button")
    if c:
        tap(serial, *c)
    else:
        tap(serial, 996, 585)
    time.sleep(3)
    # publica: your_story_share_shortcut_button
    xml = esperar_rid(serial, "your_story_share_shortcut_button", timeout=10) or dump(serial)
    c, _ = bounds_por_rid(xml, "your_story_share_shortcut_button")
    if not c:
        c, _ = bounds_por_texto_exato(xml, "Seu story")
    if not c:
        print("[story] sem botao Seu story")
        return False
    print("[story] publicando")
    tap(serial, *c); time.sleep(6)
    print("[story] OK")
    return True

# --------------------------------------------------- ACAO 4: DESTAQUE (best-effort)
def destacar_story(serial, titulo):
    """Tenta destacar o story. O IG bloqueia abrir reel viewer do proprio user via ADB
    em contas novas - se falhar, retorna False silenciosamente (usuario faz manual)."""
    if not titulo:
        return False
    # Volta pro perfil
    if not ir_pro_perfil(serial):
        return False
    # Tenta clicar no avatar frame
    xml = dump(serial)
    c, _ = bounds_por_rid(xml, "row_profile_header_imageview_frame_layout")
    if not c:
        return False
    tap(serial, *c); time.sleep(5)
    # procura toolbar_highlights_button (aparece no reel viewer)
    xml = esperar_rid(serial, "toolbar_highlights_button", timeout=5)
    if not xml:
        # sai desta tela pra nao deixar modal aberto
        for _ in range(3):
            back(serial); time.sleep(0.5)
        print("[destaque] reel viewer nao abriu (IG bloqueia nessa versao) - pulando")
        return False
    c, _ = bounds_por_rid(xml, "toolbar_highlights_button")
    tap(serial, *c); time.sleep(3)
    # digita titulo no primeiro EditText
    xml = dump(serial)
    for m in re.finditer(r"<node[^>]*>", xml):
        f = m.group(0)
        if "EditText" not in f:
            continue
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if mb:
            l, t, r, b = map(int, mb.groups())
            tap(serial, (l + r) // 2, (t + b) // 2); time.sleep(0.5)
            sh(serial, "input keyevent " + " ".join(["67"] * 30), timeout=10)
            digitar(serial, titulo); time.sleep(1)
            break
    # Avançar/Adicionar/Concluir
    xml = dump(serial)
    for alvo in ("Adicionar", "Avançar", "Concluir"):
        c, _ = bounds_por_texto_exato(xml, alvo)
        if c:
            tap(serial, *c); time.sleep(3)
            break
    # Tela final: Concluir
    xml = esperar_rid(serial, "negative_button", timeout=10) or dump(serial)
    c, _ = bounds_por_rid(xml, "negative_button")
    if not c:
        c, _ = bounds_por_texto_exato(xml, "Concluir")
    if c:
        tap(serial, *c); time.sleep(2)
    print("[destaque] OK")
    return True

# --------------------------------------------------- orquestracao
def aplicar(serial, persona):
    nome = (persona or {}).get("nome", "")
    out = {"foto": False, "bio": False, "story": False, "destaque": False, "erro": None}
    try:
        foto = midias.caminho_midia(nome, "perfil") if nome else None
        if foto:
            out["foto"] = aplicar_foto_perfil(serial, foto)
    except Exception as e:
        out["erro"] = f"foto: {type(e).__name__}: {e}"
        print(f"[foto] ERRO: {e}")
    try:
        bio = persona.get("bio")
        if bio:
            out["bio"] = aplicar_bio(serial, bio)
    except Exception as e:
        out["erro"] = (out["erro"] or "") + f" bio: {type(e).__name__}: {e}"
        print(f"[bio] ERRO: {e}")
    try:
        cta = midias.caminho_midia(nome, "cta") if nome else None
        if cta:
            out["story"] = criar_story_cta(serial, cta,
                                            persona.get("cta_titulo", ""),
                                            persona.get("cta_link", ""))
    except Exception as e:
        out["erro"] = (out["erro"] or "") + f" story: {type(e).__name__}: {e}"
        print(f"[story] ERRO: {e}")
    try:
        if out["story"] and persona.get("destaque_titulo"):
            out["destaque"] = destacar_story(serial, persona["destaque_titulo"])
    except Exception as e:
        out["erro"] = (out["erro"] or "") + f" destaque: {type(e).__name__}: {e}"
        print(f"[destaque] ERRO: {e}")
    return out

def main():
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", line_buffering=True)
    argv = sys.argv[1:]
    if not argv:
        print(__doc__)
        return 2
    serial = argv[0]
    persona = {}
    if "--json" in argv:
        persona = json.loads(argv[argv.index("--json") + 1])
    elif "--persona-file" in argv:
        pfile = argv[argv.index("--persona-file") + 1]
        persona = json.loads(Path(pfile).read_text(encoding="utf-8"))
    nome = persona.get("nome", "")
    if nome and not persona.get("bio"):
        for arq in (PASTA / "contas" / midias.slug_persona(nome)).glob("*.json"):
            try:
                persona.update(json.loads(arq.read_text(encoding="utf-8")))
                break
            except Exception:
                pass
    print(f"[init] serial={serial} persona={nome}")
    res = aplicar(serial, persona)
    print(f"[FIM] {json.dumps(res, ensure_ascii=False)}")
    return 0 if any((res["foto"], res["bio"], res["story"])) else 1

if __name__ == "__main__":
    sys.exit(main())
