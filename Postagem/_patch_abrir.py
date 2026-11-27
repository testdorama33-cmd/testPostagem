import io

p = "create_account.py"
L = io.open(p, encoding="utf-8").read().splitlines(True)

# acha o bloco atual do datepicker
i = next(i for i, l in enumerate(L) if "for tent_pick in range(3):" in l)
j = next(j for j in range(i, len(L)) if "definir_data_picker(d, dd, mm, aaaa, lg)" in L[j])

novo = '''        # abre o datepicker: se vier o explicativo, fecha e clica no campo
        aberto = False
        for tent_pick in range(5):
            if d(className="android.widget.NumberPicker").count >= 2:
                aberto = True
                break
            if d(description="Fechar").exists or d(text="Fechar").exists:
                (d(description="Fechar") or d(text="Fechar"))[0].click()
                time.sleep(1.0)
            if d(descriptionContains="Ao informar sua data de nascimento").exists:
                if d(text="Ignorar").exists:
                    d(text="Ignorar").click()
                time.sleep(1.0)
            bt = d(className="android.widget.Button",
                   descriptionContains="Data de nascimento")
            if bt.count:
                bt[0].click()
            else:
                clicar_desc(d, "Data de nascimento")
            for _ in range(16):
                if d(className="android.widget.NumberPicker").count >= 2:
                    aberto = True
                    break
                time.sleep(0.5)
            if aberto:
                break
            lg.warning(f"datepicker nao abriu (tent {tent_pick+1})")
            time.sleep(1.2)
        if not aberto:
            raise RuntimeError("datepicker nao abriu (campo de data)")
'''
L[i:j] = novo.splitlines(True)
io.open(p, "w", encoding="utf-8", newline="").write("".join(L))
print("ok")
