"""login_verify.py — prova se uma conta existe: liga a instancia, faz LOGIN no IG
com as credenciais e tira screenshots. Tudo num processo so (mantem o tunel vivo).

Uso: python login_verify.py <nome_device> <usuario> <senha>
Saida: screenshots em monitor_shots/LOGIN_*.png + veredito (FEED / ERRO / ?).
"""
import sys, json, time, subprocess
import create_account as ca
from phonegrid import criar_cliente
import prepare as pp

ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"

class Dev:
    def __init__(self, serial): self.serial = serial

def shot(serial, nome):
    try:
        r = subprocess.run([ADB, "-s", serial, "exec-out", "screencap", "-p"],
                           capture_output=True, timeout=25)
        if r.returncode == 0 and len(r.stdout) > 2000:
            open(f"monitor_shots/{nome}.png", "wb").write(r.stdout)
            print(f"  shot {nome}.png ({len(r.stdout)//1024}KB)", flush=True)
            return True
    except Exception as e:
        print("  shot erro", e, flush=True)
    return False

def main():
    nome, usuario, senha = sys.argv[1], sys.argv[2], sys.argv[3]
    pg = criar_cliente()
    devs = json.load(open("devices.json", encoding="utf-8"))
    dev = [d for d in devs if d["nome"] == nome][0]
    print(f"preparando {nome}...", flush=True)
    ok, msg = pp.preparar_dispositivo(pg, dev)
    print("prepare:", ok, msg, flush=True)
    if not ok:
        return 1
    serial = dev["adb_serial"]
    ca._serial_global = serial
    d = Dev(serial)
    ca._calc_fator(d)

    # IG do zero
    ca._adb(d, "shell", f"am force-stop {ca.PKG}", timeout=20)
    ca._adb(d, "shell", f"pm clear {ca.PKG}", timeout=30)
    time.sleep(2)
    ca._adb(d, "shell", f"monkey -p {ca.PKG} -c android.intent.category.LAUNCHER 1", timeout=20)
    # espera o IG CARREGAR de verdade (ate 40s): loop ate aparecer a tela inicial
    pronto = False
    for i in range(20):
        time.sleep(3)
        x = (ca.dump_xml(d) or "").lower()
        if any(k in x for k in ("criar nova conta", "já tenho", "ja tenho", "entrar",
                                 "participe do instagram", "começar", "comece")):
            pronto = True
            print(f"IG pronto apos ~{(i+1)*3}s", flush=True)
            break
    shot(serial, "LOGIN_1_abriu")
    if not pronto:
        print("IG nao mostrou tela inicial em 60s", flush=True)

    # tela inicial -> botao de login. Inclui 'Já tenho um perfil' (tela nova)
    for alvo in ("Já tenho uma conta", "Ja tenho uma conta", "Já tenho um perfil",
                 "Ja tenho um perfil", "Entrar", "Fazer login", "entrar na conta"):
        if ca.clicar_desc(d, alvo):
            print(f"toquei '{alvo}'", flush=True)
            break
    time.sleep(5)
    shot(serial, "LOGIN_2_tela_login")

    # preenche usuario e senha: acha os EditTexts (usuario em cima, senha embaixo)
    xml = ca.dump_xml(d) or ""
    import re
    campos = []
    for m in re.finditer(r"<node[^>]*?/?>", xml):
        f = m.group(0)
        if "EditText" not in f:
            continue
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if mb:
            l, t, r_, b = map(int, mb.groups())
            campos.append((t, (l, t, r_, b)))
    campos.sort()
    print(f"{len(campos)} campos de texto na tela de login", flush=True)
    if len(campos) >= 2:
        # usuario
        l, t, r_, b = campos[0][1]
        ca.tap(d, ((l+r_)//2)*ca._FATOR, ((t+b)//2)*ca._FATOR); time.sleep(0.6)
        ca.digitar(d, usuario); time.sleep(0.5)
        # senha
        l, t, r_, b = campos[1][1]
        ca.tap(d, ((l+r_)//2)*ca._FATOR, ((t+b)//2)*ca._FATOR); time.sleep(0.6)
        ca.digitar(d, senha); time.sleep(0.5)
        shot(serial, "LOGIN_3_preenchido")
        # tocar Entrar
        for alvo in ("Entrar", "Fazer login", "Continuar"):
            if ca.clicar_desc(d, alvo):
                print(f"toquei '{alvo}' p/ logar", flush=True)
                break
    else:
        print("NAO achei 2 campos de login — ver LOGIN_2_tela_login.png", flush=True)

    # espera o resultado
    time.sleep(10)
    shot(serial, "LOGIN_4_resultado")
    # dispensa 'Salvar login?' se aparecer
    for alvo in ("Agora não", "Agora nao", "Salvar", "Não salvar"):
        if ca.clicar_desc(d, alvo):
            time.sleep(3)
            break
    time.sleep(3)
    shot(serial, "LOGIN_5_final")

    xml2 = (ca.dump_xml(d) or "").lower()
    if any(k in xml2 for k in ("senha incorreta", "não encontramos", "nao encontramos",
                               "não foi possível", "tente novamente mais tarde")):
        print("VEREDITO: ERRO DE LOGIN (conta pode nao existir ou senha errada)", flush=True)
    elif any(k in xml2 for k in ("início", "inicio", "pesquisar", "reels", "perfil",
                                 "sua story", "o que há de novo", "editar perfil")):
        print("VEREDITO: LOGOU -> FEED/PERFIL (A CONTA EXISTE!)", flush=True)
    else:
        print("VEREDITO: ? (olhe LOGIN_5_final.png)", flush=True)
    print("FIM", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
