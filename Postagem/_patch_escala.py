import io
import re

p = "create_account.py"
s = io.open(p, encoding="utf-8").read()

# 1) fator de escala global (a arvore reporta em 3024 de altura, a tela tem 2520)
s = s.replace(
    '_serial_global = None  # setado no main(); usado pelo fallback de visão',
    '''_serial_global = None  # setado no main(); usado pelo fallback de visão
_FATOR = 1.0  # arvore uiautomator vem em resolucao maior que a tela real


def _calc_fator(d):
    """Calcula escala arvore -> tela (wm size vs bounds da raiz do dump)."""
    global _FATOR
    try:
        xml = dump_xml(d)
        m = re.search(r'bounds="\\[0,0\\]\\[(\\d+),(\\d+)\\]"', xml or "")
        if not m or not _serial_global:
            return
        alt_arvore = int(m.group(2))
        saida = subprocess.run([ADB_EXE, "-s", _serial_global, "shell", "wm", "size"],
                               capture_output=True, text=True, timeout=15).stdout
        m2 = re.search(r"(\\d+)x(\\d+)", saida)
        if not m2:
            return
        alt_tela = int(m2.group(2))
        if alt_arvore > alt_tela > 0:
            _FATOR = alt_tela / alt_arvore
    except Exception:
        pass


def _clicar_bounds(d, b):
    """Clica no centro do bounds informado, ja convertido p/ coordenada de tela."""
    x1, y1, x2, y2 = b
    d.click(int(((x1 + x2) / 2) * _FATOR), int(((y1 + y2) / 2) * _FATOR))''')

# 2) clicar_desc: clicar por bounds escalados em vez de uidump.clicar
antigo = """            no = (clicaveis or cands or [None])[0]
            if no is not None:
                clicar(d, no)
                return True"""
novo = """            no = (clicaveis or cands or [None])[0]
            if no is not None:
                m = re.search(r"\\[(\\d+),(\\d+)\\]\\[(\\d+),(\\d+)\\]",
                              no.attrib.get("bounds") or "")
                if m:
                    _clicar_bounds(d, tuple(map(int, m.groups())))
                else:
                    clicar(d, no)
                return True"""
assert antigo in s
s = s.replace(antigo, novo)

# 3) preencher_campo: bounds escalados
antigo = """                    x1, y1, x2, y2 = map(int, m.groups())
                    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                    d.click(cx, cy)"""
novo = """                    _clicar_bounds(d, tuple(map(int, m.groups())))"""
assert antigo in s
s = s.replace(antigo, novo)

# 4) _rodar_roda: escala os bounds da roda
antigo = """    if not b:
        return False
    altura = b["bottom"] - b["top"]"""
novo = """    if not b:
        return False
    b = {k: int(v * _FATOR) for k, v in b.items()}
    altura = b["bottom"] - b["top"]"""
assert antigo in s
s = s.replace(antigo, novo)

# 5) Definir/DEFINIR: clicar nos botoes tambem precisa de escala
antigo = """    for texto in ("DEFINIR", "OK", "CONFIRMAR"):
        if d(text=texto).exists:
            d(text=texto).click()"""
novo = """    for texto in ("DEFINIR", "OK", "CONFIRMAR"):
        if d(text=texto).exists:
            bx = d(text=texto)[0].info["bounds"]
            _clicar_bounds(d, (bx["left"], bx["top"], bx["right"], bx["bottom"]))"""
assert antigo in s
s = s.replace(antigo, novo)

antigo = """        if d(description=texto).exists:
            d(description=texto).click()"""
novo = """        if d(description=texto).exists:
            bx = d(description=texto)[0].info["bounds"]
            _clicar_bounds(d, (bx["left"], bx["top"], bx["right"], bx["bottom"]))"""
assert antigo in s
s = s.replace(antigo, novo)

# 6) campo de data no passo de nascimento: clique escalado
antigo = """            bt = d(className="android.widget.Button",
                   descriptionContains="Data de nascimento")
            if bt.count:
                bt[0].click()
            else:
                clicar_desc(d, "Data de nascimento")"""
novo = """            bt = d(className="android.widget.Button",
                   descriptionContains="Data de nascimento")
            if bt.count:
                bx = bt[0].info["bounds"]
                _clicar_bounds(d, (bx["left"], bx["top"], bx["right"], bx["bottom"]))
            else:
                clicar_desc(d, "Data de nascimento")"""
assert antigo in s
s = s.replace(antigo, novo)

# 7) calcula o fator logo apos conectar
antigo = """    _parar_ka = threading.Event()"""
novo = """    _parar_ka = threading.Event()"""
s = s.replace('    d = u2.connect(serial)\n    etapa("garantindo Instagram em primeiro plano...")',
              '    d = u2.connect(serial)\n    _calc_fator(d)\n    etapa("garantindo Instagram em primeiro plano...")')

io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
