import io

p = "create_account.py"
s = io.open(p, encoding="utf-8").read()
s = s.replace('ANC_EMAIL = ["cadastrar-se com o número do celular"]     # tela q tem EditText Email',
              'ANC_EMAIL = ["email,"]   # EditText "Email," da tela de email')

antigo = """        xml = dump_xml(d)
        if _tem_ancora(xml, ANC_ESCOLHA_EMAIL):
            clicar_desc(d, "Cadastrar-se com o email")
            lg.info("metodo: email")
        esperar(ANC_EMAIL, 30)"""
novo = """        for _ in range(4):
            xml = dump_xml(d)
            if xml and _tem_ancora(xml, ANC_EMAIL):
                break
            if xml and _tem_ancora(xml, ANC_ESCOLHA_EMAIL):
                clicar_desc(d, "Cadastrar-se com o email")
                lg.info("metodo: email")
            time.sleep(1.5)
        esperar(ANC_EMAIL, 30)"""
assert antigo in s
s = s.replace(antigo, novo)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
