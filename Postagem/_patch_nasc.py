import io

p = "create_account.py"
L = io.open(p, encoding="utf-8").read().splitlines(True)
assert "Data de nascimento" in L[674], L[674]
novo = '''        for tent_pick in range(3):
            clicar_desc(d, "Data de nascimento")
            aberto = False
            for _ in range(16):
                if d(className="android.widget.NumberPicker").count >= 2:
                    aberto = True
                    break
                time.sleep(0.5)
            if aberto:
                break
            lg.warning(f"datepicker nao abriu (tent {tent_pick+1}); clicando de novo")
            time.sleep(1.5)
'''
L[674:675] = novo.splitlines(True)
io.open(p, "w", encoding="utf-8", newline="").write("".join(L))
print("ok")
