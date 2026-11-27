import io

p = "create_account.py"
s = io.open(p, encoding="utf-8").read()

antigo = """            arv = carregar_conteudo(xml)
            no = achar(arv, texto=alvo, contains=contains)
            if no is not None:
                clicar(d, no)
                return True"""
assert antigo in s
novo = """            arv = carregar_conteudo(xml)
            alvo_l = alvo.lower()
            cands = []
            for no in arv.iter():
                txt = (no.attrib.get("text") or "").lower()
                dsc = (no.attrib.get("content-desc") or "").lower()
                if alvo_l in txt or alvo_l in dsc:
                    cands.append(no)
            # prefere node realmente clicavel (o titulo da tela tambem casa o texto)
            clicaveis = [n for n in cands if n.attrib.get("clickable") == "true"]
            no = (clicaveis or cands or [None])[0]
            if no is not None:
                clicar(d, no)
                return True"""
s = s.replace(antigo, novo)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
