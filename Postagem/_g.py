for i, l in enumerate(open("create_account.py", encoding="utf-8"), 1):
    if "_calc_fator" in l or "_FATOR" in l:
        print(i, l.rstrip())
