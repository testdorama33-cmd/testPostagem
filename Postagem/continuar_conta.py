"""Continua uma conta IG que travou no onboarding.
Clica Avancar/Permitir/Pular ate chegar no feed, salva credenciais e aplica perfil."""
import sys, time, re, json
from pathlib import Path

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))

from phonegrid import criar_cliente

DEV_ID = "1738135971715235"
SERIAL = "127.0.0.1:50662"

EMAIL = "carretafuracao994+sarahmedeiros80192@gmail.com"
SENHA = "Sara.Medei_494&fj"
USERNAME = "sarah.medeiros514"
NOME = "Sarah Medeiros"
NASC = "12/06/1994"

pg = criar_cliente()


def sh(cmd, timeout=30):
    return pg.shell(DEV_ID, cmd, timeout=timeout)


def dump_xml_dev():
    sh("pkill -f uiautomator 2>/dev/null; sleep 0.5; uiautomator dump /sdcard/u.xml", timeout=30)
    out = sh("cat /sdcard/u.xml", timeout=30)
    if isinstance(out, bytes):
        out = out.decode("utf-8", errors="replace")
    return out or ""


def tap(x, y):
    sh(f"input tap {x} {y}")


def find_button(xml, textos, qualquer=False):
    """Procura botao clickable com algum dos textos. Retorna (cx, cy) ou None."""
    for m in re.finditer(r'<node[^>]*>', xml):
        f = m.group(0)
        if not qualquer and 'clickable="true"' not in f:
            continue
        text = (re.search(r'text="([^"]*)"', f) or ['', ''])[1]
        desc = (re.search(r'content-desc="([^"]*)"', f) or ['', ''])[1]
        combo = (text + " " + desc).lower()
        if any(t.lower() in combo for t in textos):
            mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
            if mb:
                l, t_, r_, b_ = map(int, mb.groups())
                return (l + r_) // 2, (t_ + b_) // 2
    return None


def tem_texto(xml, textos):
    baixo = xml.lower()
    return any(t.lower() in baixo for t in textos)


def na_tela_perfil_ou_feed(xml):
    b = xml.lower()
    if "editar perfil" in b or "compartilhar perfil" in b:
        return True
    if "bandeja de reels" in b:
        return True
    # feed = barra inferior com 5 abas
    return b.count('content-desc="perfil"') >= 1 and (
        "sugest" in b or "início" in b or "pesquisar" in b)


def salvar_credenciais():
    pasta_persona = PASTA / "contas" / NOME.replace(" ", "_")
    pasta_persona.mkdir(parents=True, exist_ok=True)
    txt = pasta_persona / "contas.txt"
    linha = (f"{time.strftime('%Y-%m-%d %H:%M')} | {NOME} | {USERNAME} | "
             f"{EMAIL} | {SENHA} | nasc {NASC}\n")
    with txt.open("a", encoding="utf-8") as f:
        f.write(linha)
    # json com dados completos
    dados = {"email": EMAIL, "senha": SENHA, "nome": NOME, "nascimento": NASC,
             "username": USERNAME}
    (pasta_persona / f"{USERNAME}.json").write_text(
        json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[OK] credenciais salvas em {txt}")


def onboarding_loop():
    """Clica Avancar/Permitir/Pular ate chegar no feed. Max 40 iteracoes."""
    for i in range(40):
        xml = dump_xml_dev()
        if not xml:
            time.sleep(1)
            continue
        if na_tela_perfil_ou_feed(xml):
            print(f"[{i}] feed/perfil detectado")
            return True
        # tenta botoes de avancar
        for nomes in (
            ["avançar"],
            ["permitir"],
            ["pular"],
            ["continuar"],
            ["ok"],
            ["agora não", "agora nao", "não permitir", "nao permitir"],
            ["fechar"],
        ):
            bx = find_button(xml, nomes)
            if bx:
                print(f"[{i}] clicando {nomes[0]} em ({bx[0]},{bx[1]})")
                tap(bx[0], bx[1])
                time.sleep(2)
                break
        else:
            # nenhum botao conhecido: espera e tenta de novo
            print(f"[{i}] nenhum botao conhecido na tela, aguardando...")
            # dica do texto da tela
            texts = re.findall(r'text="([^"]+)"', xml)
            for t in texts[:10]:
                if t.strip():
                    print(f'     "{t[:80]}"')
            time.sleep(2)
    print("timeout no onboarding")
    return False


def main():
    print(f"continuando conta {USERNAME} ({EMAIL})")
    # primeiro: traz IG pro primeiro plano
    sh("monkey -p com.instagram.android -c android.intent.category.LAUNCHER 1")
    time.sleep(2)
    ok = onboarding_loop()
    if ok:
        print("[OK] chegou no feed/perfil")
    else:
        print("[WARN] onboarding nao completou, salvando credenciais mesmo assim")
    salvar_credenciais()
    print("[FEITO] agora rode perfil_modelo.py manualmente ou pelo painel")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
