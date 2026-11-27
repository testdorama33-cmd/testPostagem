import io

p = "create_account.py"
s = io.open(p, encoding="utf-8").read()

s = s.replace('''def _clicar_bounds(d, b):
    """Clica no centro do bounds informado, ja convertido p/ coordenada de tela."""
    x1, y1, x2, y2 = b
    d.click(int(((x1 + x2) / 2) * _FATOR), int(((y1 + y2) / 2) * _FATOR))''',
'''def _clicar_bounds(d, b, fy=0.5):
    """Clica no bounds informado (fy = fracao da altura), convertendo p/ tela."""
    x1, y1, x2, y2 = b
    y = y1 + (y2 - y1) * fy
    d.click(int(((x1 + x2) / 2) * _FATOR), int(y * _FATOR))''')

antigo = """            if bt.count:
                bx = bt[0].info["bounds"]
                _clicar_bounds(d, (bx["left"], bx["top"], bx["right"], bx["bottom"]))"""
novo = """            if bt.count:
                bx = bt[0].info["bounds"]
                # 60% da altura = linha da DATA (o centro/label abre o "Saiba mais")
                _clicar_bounds(d, (bx["left"], bx["top"], bx["right"], bx["bottom"]), 0.62)"""
assert antigo in s
s = s.replace(antigo, novo)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
