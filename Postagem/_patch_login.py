import io

p = "create_account.py"
s = io.open(p, encoding="utf-8").read()

antigo = """    if xml0:
        for i, alvo in enumerate(POS_EMAIL):
            if _tem_ancora(xml0, alvo):
                idx = i
                break"""
novo = """    if xml0 and "esqueceu a senha" not in xml0.lower():
        for i, alvo in enumerate(POS_EMAIL):
            if _tem_ancora(xml0, alvo):
                idx = i
                break"""
assert antigo in s
s = s.replace(antigo, novo)

antigo = """        try:
            esperar(ANC_LOGIN, 14)
        except RuntimeError:
            etapa("login ausente — retomando do estado atual")
        try:
            clicar_desc(d, "Criar nova conta")"""
novo = """        try:
            esperar(ANC_LOGIN, 14)
        except RuntimeError:
            etapa("login ausente — retomando do estado atual")
        # teclado aberto esconde o botao: fecha antes de clicar
        xml_kb = dump_xml(d)
        if xml_kb and "área de transferência" in xml_kb.lower():
            d.press("back")
            time.sleep(1.2)
        try:
            clicar_desc(d, "Criar nova conta")"""
assert antigo in s
s = s.replace(antigo, novo)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
