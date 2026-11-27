import io

p = "tunel.py"
s = io.open(p, encoding="utf-8").read()

s = s.replace('''def garantir_para_serial''', '''def _matar_listener(porta: int):
    """Mata o processo que segura a porta local (tunel morto em LISTEN)."""
    import subprocess as _sp
    try:
        saida = _sp.run(["netstat", "-ano"], capture_output=True, text=True, timeout=15).stdout
        for linha in saida.splitlines():
            partes = linha.split()
            if len(partes) >= 5 and partes[0] == "TCP" and partes[1].endswith(f":{porta}") \\
                    and partes[3] == "LISTENING":
                _sp.run(["taskkill", "/F", "/PID", partes[4]], capture_output=True, timeout=15)
                time.sleep(0.8)
                return True
    except Exception:
        pass
    return False


def garantir_para_serial''')

antigo = """        # porta morta? reabre o tunel
        if not _porta_aberta(int(ctx["serial"].split(":")[1]), espera=1.0):"""
novo = """        # canal morto: a porta fica em LISTEN mas o adbd nao responde -> mata e reabre
        porta_local = int(ctx["serial"].split(":")[1])
        if _porta_aberta(porta_local, espera=0.8):
            _matar_listener(porta_local)
        if not _porta_aberta(porta_local, espera=1.0):"""
assert antigo in s
s = s.replace(antigo, novo)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
