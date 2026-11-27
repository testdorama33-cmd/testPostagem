"""Probe: o que abre ao clicar na LINHA DA DATA dentro do campo?"""
import re
import subprocess
import time

import uiautomator2 as u2

from phonegrid import criar_cliente
from tunel import abrir_da_listagem

ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"

pg = criar_cliente()
it = next(d for d in pg.listar()["dataList"] if (d.get("envName") or "") == "nova")
ctx = abrir_da_listagem(it)
subprocess.run([ADB, "connect", ctx["serial"]], capture_output=True)
time.sleep(1)
d = u2.connect(ctx["serial"])
xml = d.dump_hierarchy()
print("pick:", d(className="android.widget.NumberPicker").count)
print("fechar:", d(description="Fechar").exists, "ignorar:", d(text="Ignorar").exists)

alvo = None
for m in re.finditer(r"<node[^>]*/?>", xml):
    f = m.group(0)
    t = re.search(r'text="([^"]*)"', f)
    if t and re.search(r"\d{1,2} de .+ de \d{4}", t.group(1)):
        b = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        print("linha da data:", t.group(1), b.group(0))
        alvo = tuple(map(int, b.groups()))
if alvo:
    l, t2, r, b2 = alvo
    d.click((l + r) // 2, (t2 + b2) // 2)
    time.sleep(3)
    print("depois -> pick:", d(className="android.widget.NumberPicker").count,
          "definir:", d(text="DEFINIR").exists)
