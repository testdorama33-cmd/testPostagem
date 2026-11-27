import io

p = "tunel.py"
s = io.open(p, encoding="utf-8").read()

antigo = """    srv.start()
    if not srv.local_bind_ports:"""
novo = """    srv.start()
    # confirma que a porta local realmente entrou em LISTEN (bind pode falhar mudo)
    if not _porta_aberta(porta, espera=6.0):
        try:
            srv.stop()
        except Exception:
            pass
        srv = SSHTunnelForwarder(
            (host_ssh, porta_ssh),
            ssh_username=user_ssh,
            ssh_password=senha,
            remote_bind_address=(remoto_host, remoto_porta),
            local_bind_address=("127.0.0.1", porta),
            allow_agent=False,
            ssh_config_file=None,
            set_keepalive=15.0,
        )
        srv.start()
        if not _porta_aberta(porta, espera=6.0):
            try:
                srv.stop()
            except Exception:
                pass
            raise RuntimeError(f"tunel {serial} nao ficou ouvindo")
    if not srv.local_bind_ports:"""
assert antigo in s
s = s.replace(antigo, novo, 1)

# garantir_para_serial: teste real por 'shell echo' e poll mais curto
antigo2 = """    _sp.run([adb_exe, "disconnect", ctx["serial"]], capture_output=True, timeout=15)
    fim = time.time() + 45
    estado = "desconhecido"
    while time.time() < fim:
        _sp.run([adb_exe, "connect", ctx["serial"]], capture_output=True, timeout=15)
        saida = _sp.run([adb_exe, "devices"], capture_output=True, text=True, timeout=15).stdout
        for linha in saida.splitlines()[1:]:
            partes = linha.split()
            if len(partes) >= 2 and partes[0] == ctx["serial"]:
                estado = partes[1]
        if estado == "device":
            break
        time.sleep(2)"""
novo2 = """    _sp.run([adb_exe, "disconnect", ctx["serial"]], capture_output=True, timeout=15)
    fim = time.time() + 40
    estado = "desconhecido"
    while time.time() < fim:
        _sp.run([adb_exe, "connect", ctx["serial"]], capture_output=True, timeout=15)
        teste = _sp.run([adb_exe, "-s", ctx["serial"], "shell", "echo", "."],
                        capture_output=True, text=True, timeout=12)
        estado = "device" if teste.returncode == 0 and "." in (teste.stdout or "") else "offline"
        if estado == "device":
            break
        # porta morta? reabre o tunel
        if not _porta_aberta(int(ctx["serial"].split(":")[1]), espera=1.0):
            try:
                abrir_tunel({"adbPort": ctx["porta"],
                             "adbPassword": alvo.get("tunel_senha"),
                             "command": f"ssh s@{alvo.get('tunel_host')} -p "
                                        f"{alvo.get('tunel_porta_ssh')} -L {ctx['porta']}:localhost:1 -Nf"})
            except Exception:
                pass
        time.sleep(1.5)"""
assert antigo2 in s
s = s.replace(antigo2, novo2, 1)

io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
