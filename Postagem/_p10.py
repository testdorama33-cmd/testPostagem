"""Diagnostico da roda de ANO: bounds por instancia e leitura do centro."""
import re
import subprocess
import time

import uiautomator2 as u2

from create_account import _valor_no_centro, _nos_no_xml
from phonegrid import criar_cliente
from tunel import abrir_da_listagem

ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"

pg = criar_cliente()
it = next(d for d in pg.listar()["dataList"] if (d.get("envName") or "") == "nova")
ctx = abrir_da_listagem(it)
subprocess.run([ADB, "connect", ctx["serial"]], capture_output=True)
time.sleep(1.5)
d = u2.connect(ctx["serial"])

if d(className="android.widget.NumberPicker").count < 2:
    d.click(540, 952)
    time.sleep(2.5)

for i in range(3):
    p = d(className="android.widget.NumberPicker", instance=i)
    print(i, p.info["bounds"])

xml = d.dump_hierarchy()
print("\nTODOS os textos em x>600:")
for t, nb in _nos_no_xml(xml):
    if nb["left"] > 600:
        print(f"   y={(nb['top'] + nb['bottom']) // 2} {t!r} {nb}")

b2 = d(className="android.widget.NumberPicker", instance=2).info["bounds"]
print("\nleitura centro roda 2:", _valor_no_centro(xml, b2))

print("\nswipe para BAIXO (deve diminuir):")
cx = (b2["left"] + b2["right"]) // 2
d.swipe(cx, b2["top"] + 40, cx, b2["bottom"] - 40, 0.09)
time.sleep(1.0)
xml2 = d.dump_hierarchy()
print("  centros agora:", [t for t, nb in _nos_no_xml(xml2) if nb["left"] > 600])
print("  leitura:", _valor_no_centro(xml2, b2))
