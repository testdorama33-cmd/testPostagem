"""
recorder.py — Grava o fluxo enquanto VOCÊ faz na mão.

Usa o mesmo caminho do create_account.py (PhoneGrid API), não uiautomator2 direto.
Detecta mudança de tela por hash, salva XML + screenshot só quando muda.
Printa na tela qual etapa foi detectada.

Uso:
    python recorder.py <serial>
    python recorder.py <serial> --pasta minha_sessao

Salva em:
    dumps/<slug>/<0001_nome_etapa>.xml
    dumps/<slug>/<0001_nome_etapa>.png
    dumps/<slug>/sessao.json   (resumo de todas as telas)

Ctrl+C encerra com flush.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

PASTA_RAIZ = Path(__file__).resolve().parent
ADB_EXE = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"
PKG = "com.instagram.android"
INTERVALO_POLL = 0.4   # segundos entre checks
HASH_MIN_DELTA = 8     # chars que precisam mudar no hash para contar como nova tela


# --------------------------------------------------------------------------- #
# Âncoras: (nome_etapa, lista_de_fragmentos_no_xml)
# --------------------------------------------------------------------------- #
ETAPAS = [
    ("login",           ["criar nova conta", "entrar"]),
    ("escolha_metodo",  ["cadastrar-se com o email", "usar número de celular"]),
    ("telefone",        ["qual é o número do seu celular"]),
    ("email",           ["email,", "endereço de email"]),
    ("codigo",          ["insira o código de confirmação", "não recebi o código",
                         "campo de entrada de código"]),
    ("senha",           ["crie uma senha", "mostrar senha"]),
    ("nascimento",      ["data de nascimento"]),
    ("datepicker",      ["android.widget.datepicker", "numberpicker"]),
    ("nome",            ["nome completo"]),
    ("username",        ["crie um nome de usuário", "nome de usuário"]),
    ("termos",          ["concordo", "política de privacidade"]),
    ("notificacoes",    ["ativar notificações", "enviar notificações"]),
    ("contatos",        ["encontre pessoas conhecidas", "conectar contatos"]),
    ("amigos",          ["não, pular", "sim, seguir amigos"]),
    ("perfil_foto",     ["adicionar foto", "pular"]),
    ("perfil_ok",       ["editar perfil", "compartilhar perfil", "bandeja de reels"]),
    ("dialogo",         ["continuar a criar conta", "ajude-me a entrar"]),
    ("rate_limit",      ["aguarde alguns minutos", "tente novamente"]),
    ("erro_generico",   ["algo deu errado", "tente mais tarde"]),
]


def detectar_etapa(xml: str) -> str:
    baixo = (xml or "").lower()
    for nome, fragmentos in ETAPAS:
        if any(f.lower() in baixo for f in fragmentos):
            return nome
    return "desconhecida"


# --------------------------------------------------------------------------- #
# PhoneGrid shell (mesmo caminho do create_account)
# --------------------------------------------------------------------------- #

def _cid_do_serial(serial: str, devices_json: Path) -> str | None:
    try:
        devs = json.loads(devices_json.read_text(encoding="utf-8"))
        for dv in devs:
            if dv.get("adb_serial") == str(serial):
                return dv.get("id")
    except Exception:
        pass
    return None


def pg_shell(cid: str, cmd: str, timeout: int = 50) -> str | None:
    try:
        from phonegrid import criar_cliente
        dados = criar_cliente().shell(cid, cmd, timeout=timeout)
        if isinstance(dados, dict):
            dados = dados.get("output") or dados.get("result") or dados.get("data") or ""
        return "" if dados is None else str(dados)
    except Exception:
        return None


def dump_xml(cid: str) -> str:
    """XML via uiautomator dump → gzip → base64 (igual ao create_account)."""
    for _ in range(2):
        pg_shell(cid, "pkill -9 -f uiautomator; true", timeout=15)
        saida = pg_shell(cid,
            "uiautomator dump /sdcard/_ui.xml >/dev/null 2>&1; "
            "gzip -c /sdcard/_ui.xml | base64 -w0", timeout=55)
        if saida and "compressed" not in saida:
            try:
                xml = gzip.decompress(base64.b64decode("".join(saida.split()))).decode("utf-8", "replace")
                if "<hierarchy" in xml:
                    return xml
            except Exception:
                pass
        time.sleep(0.8)
    # fallback: cat direto
    saida = pg_shell(cid, "uiautomator dump /sdcard/_ui.xml >/dev/null 2>&1; cat /sdcard/_ui.xml", timeout=45)
    return saida if saida and "<hierarchy" in saida else ""


def screencap(serial: str) -> bytes | None:
    """PNG via adb exec-out (mesma abordagem do vision.py)."""
    try:
        r = subprocess.run(
            [ADB_EXE, "-s", serial, "exec-out", "screencap", "-p"],
            capture_output=True, timeout=30)
        if r.returncode == 0 and r.stdout.startswith(b"\x89PNG"):
            return r.stdout
    except Exception:
        pass
    return None


# --------------------------------------------------------------------------- #
# Análise específica: datepicker
# --------------------------------------------------------------------------- #

def analisar_datepicker(xml: str) -> dict:
    """Extrai estrutura dos NumberPickers para debug."""
    info = {"pickers": [], "colunas_edittext": []}
    for m in re.finditer(r"<node[^>]*NumberPicker[^>]*>", xml):
        f = m.group(0)
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if mb:
            info["pickers"].append(list(map(int, mb.groups())))
    for m in re.finditer(r"<node[^>]*EditText[^>]*>", xml):
        f = m.group(0)
        if PKG not in f:
            continue
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        mt = re.search(r'text="([^"]*)"', f)
        if mb:
            info["colunas_edittext"].append({
                "bounds": list(map(int, mb.groups())),
                "text": (mt.group(1) if mt else ""),
            })
    return info


def analisar_clicaveis(xml: str) -> list[dict]:
    """Lista todos os nós clicáveis com texto/desc e bounds."""
    nos = []
    for m in re.finditer(r"<node[^>]*/?>", xml):
        f = m.group(0)
        if 'clickable="true"' not in f:
            continue
        txt  = (re.search(r'text="([^"]*)"',         f) or [None, ""])[1]
        desc = (re.search(r'content-desc="([^"]*)"', f) or [None, ""])[1]
        cls  = (re.search(r'class="([^"]*)"',         f) or [None, ""])[1]
        mb   = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if not mb:
            continue
        l, t, r, b = map(int, mb.groups())
        if r <= l or b <= t:
            continue
        label = (txt or desc or "").strip()
        if label or "EditText" in cls:
            nos.append({"label": label[:60], "class": cls.split(".")[-1],
                        "bounds": [l, t, r, b]})
    return nos


# --------------------------------------------------------------------------- #
# Comparação de XML: detecta mudança de tela
# --------------------------------------------------------------------------- #

def _hash_tela(xml: str) -> str:
    """Hash leve: só o esqueleto dos nós (ignora atributos de scroll/foco)."""
    linhas = []
    for m in re.finditer(r"<node[^>]*/?>", xml or ""):
        f = m.group(0)
        cls  = (re.search(r'class="([^"]*)"',         f) or [None, ""])[1]
        txt  = (re.search(r'text="([^"]*)"',           f) or [None, ""])[1]
        desc = (re.search(r'content-desc="([^"]*)"',   f) or [None, ""])[1]
        linhas.append(f"{cls}|{txt[:20]}|{desc[:20]}")
    return hashlib.md5("\n".join(linhas).encode()).hexdigest()


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

def main() -> int:
    argv = sys.argv[1:]
    if not argv:
        print("uso: python recorder.py <serial> [--pasta nome]")
        return 2

    serial = argv[0]
    slug = serial.replace(":", "_")
    pasta_nome = slug
    if "--pasta" in argv:
        idx = argv.index("--pasta")
        if idx + 1 < len(argv):
            pasta_nome = argv[idx + 1]

    devices_json = PASTA_RAIZ / "devices.json"
    cid = _cid_do_serial(serial, devices_json)
    if not cid:
        print(f"[!] serial {serial!r} não encontrado em devices.json — rode prepare.py")
        return 1

    pasta = PASTA_RAIZ / "dumps" / pasta_nome
    pasta.mkdir(parents=True, exist_ok=True)
    sessao_path = pasta / "sessao.json"

    # garante túnel antes de começar
    try:
        from tunel import garantir_para_serial
        garantir_para_serial(serial, devices_json)
        print(f"[✓] túnel ok — {serial}")
    except Exception as exc:
        print(f"[!] túnel: {exc}")

    sessao: list[dict] = []
    contador = 0
    hash_anterior = ""
    etapa_anterior = ""

    print(f"[*] gravando em {pasta}")
    print(f"[*] faz o fluxo no celular agora — Ctrl+C encerra\n")

    try:
        while True:
            t0 = time.time()

            xml = dump_xml(cid)
            if not xml:
                time.sleep(0.5)
                continue

            hash_atual = _hash_tela(xml)
            if hash_atual == hash_anterior:
                time.sleep(max(0.0, INTERVALO_POLL - (time.time() - t0)))
                continue

            hash_anterior = hash_atual
            etapa = detectar_etapa(xml)
            contador += 1
            ts = time.strftime("%H:%M:%S")

            # nome de arquivo: 0012_datepicker
            base = f"{contador:04d}_{etapa}"
            xml_path = pasta / f"{base}.xml"
            png_path = pasta / f"{base}.png"

            # salva XML
            xml_path.write_text(xml, encoding="utf-8")

            # screenshot (best-effort)
            png = screencap(serial)
            if png:
                png_path.write_bytes(png)

            # análise da tela
            clicaveis = analisar_clicaveis(xml)
            registro: dict = {
                "i": contador,
                "ts": ts,
                "etapa": etapa,
                "xml": base + ".xml",
                "clicaveis": clicaveis,
            }

            if etapa == "datepicker" or "numberpicker" in xml.lower():
                dp = analisar_datepicker(xml)
                registro["datepicker"] = dp
                print(f"\n{'='*56}")
                print(f"[{ts}] #{contador:04d} → DATEPICKER DETECTADO")
                print(f"  NumberPickers: {len(dp['pickers'])}")
                for j, col in enumerate(dp["colunas_edittext"]):
                    print(f"  coluna {j}: bounds={col['bounds']}  valor={col['text']!r}")
                print(f"{'='*56}\n")
            else:
                mudou = etapa != etapa_anterior
                marcador = " ◄ NOVA TELA" if mudou else ""
                print(f"[{ts}] #{contador:04d} → {etapa}{marcador}")
                if mudou and clicaveis:
                    print(f"       clicáveis visíveis:")
                    for no in clicaveis[:8]:
                        print(f"         [{no['class'][:12]}] {no['label']!r:40s}  {no['bounds']}")

            sessao.append(registro)
            sessao_path.write_text(json.dumps(sessao, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
            etapa_anterior = etapa

            restante = INTERVALO_POLL - (time.time() - t0)
            if restante > 0:
                time.sleep(restante)

    except KeyboardInterrupt:
        print(f"\n[*] encerrado")

    # --- relatório final ---
    print(f"\n{'='*56}")
    print(f"SESSÃO: {contador} snapshots em {pasta}")
    print(f"{'='*56}")
    etapas_vistas = []
    for r in sessao:
        e = r["etapa"]
        if not etapas_vistas or etapas_vistas[-1] != e:
            etapas_vistas.append(e)
    print(f"Etapas: {' → '.join(etapas_vistas)}")

    # avisa sobre telas com problema
    problemas = [r for r in sessao if r["etapa"] in ("desconhecida", "erro_generico")]
    if problemas:
        print(f"\n[!] {len(problemas)} tela(s) não reconhecida(s):")
        for p in problemas:
            print(f"    #{p['i']:04d}  {p['xml']}")
    print(f"\nRelatório completo: {sessao_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
