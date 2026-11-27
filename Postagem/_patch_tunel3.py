import io

p = "tunel.py"
s = io.open(p, encoding="utf-8").read()

antigo = '''            if len(partes) >= 5 and partes[0] == "TCP" and partes[1].endswith(f":{porta}") \\
                    and partes[3] == "LISTENING":
                _sp.run(["taskkill", "/F", "/PID", partes[4]], capture_output=True, timeout=15)
                time.sleep(0.8)
                return True'''
novo = '''            if len(partes) >= 5 and partes[0] == "TCP" and partes[1].endswith(f":{porta}") \\
                    and partes[3] == "LISTENING":
                pid = int(partes[4])
                if pid == os.getpid():
                    # tunel deste processo: fecha pelos objetos (nao pode se matar)
                    for srv in list(_SERVIDORES):
                        try:
                            srv.stop()
                        except Exception:
                            pass
                    _SERVIDORES.clear()
                else:
                    _sp.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, timeout=15)
                time.sleep(0.8)
                return True'''
assert antigo in s
s = s.replace(antigo, novo)
s = s.replace("import socket", "import os\nimport socket")
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
