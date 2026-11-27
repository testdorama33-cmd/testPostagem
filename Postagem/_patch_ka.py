import io

p = "create_account.py"
s = io.open(p, encoding="utf-8").read()

antigo = """    for tent in range(1, RETENTATIVAS_PASSO + 1):
        try:
            garantir_para_serial(serial, PASTA / \"devices.json\")  # tunel pode ter caido
            d = u2.connect(serial)  # reconexao fresca a cada tentativa"""
assert antigo in s
novo = """    # keepalive: um \"echo\" a cada 10s mantem o canal adb/tunel quente
    # (sem isso o device cai como 'offline' no meio do fluxo)
    _parar_ka = threading.Event()
    adb_exe = r\"C:\\Users\\Matheus\\platform-tools-dl\\platform-tools\\adb.exe\"

    def _keepalive():
        while not _parar_ka.is_set():
            try:
                subprocess.run([adb_exe, \"-s\", serial, \"shell\", \"echo\", \".\"],
                               capture_output=True, timeout=12)
            except Exception:
                pass
            _parar_ka.wait(10)

    threading.Thread(target=_keepalive, daemon=True).start()

    for tent in range(1, RETENTATIVAS_PASSO + 1):
        try:
            garantir_para_serial(serial, PASTA / \"devices.json\")  # tunel pode ter caido
            d = u2.connect(serial)  # reconexao fresca a cada tentativa"""
s = s.replace(antigo, novo)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
