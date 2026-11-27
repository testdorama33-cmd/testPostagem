import io

p = "create_account.py"
L = io.open(p, encoding="utf-8").read().splitlines(True)

if "import threading" not in "".join(L):
    L.insert(29, "import threading\n")

idx = next(i for i, l in enumerate(L) if l.startswith("    for tent in range(1, RETENTATIVAS_PASSO"))
bloco = '''    # keepalive: um "echo" a cada 10s mantem o canal adb/tunel quente
    # (sem isso o device cai como 'offline' no meio do fluxo)
    _parar_ka = threading.Event()

    def _keepalive():
        while not _parar_ka.is_set():
            try:
                subprocess.run([ADB_EXE, "-s", serial, "shell", "echo", "."],
                               capture_output=True, timeout=12)
            except Exception:
                pass
            _parar_ka.wait(10)

    threading.Thread(target=_keepalive, daemon=True).start()

'''
L[idx:idx] = bloco.splitlines(True)
io.open(p, "w", encoding="utf-8", newline="").write("".join(L))
print("ok")
