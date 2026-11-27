"""Diagnostico: como ler o valor central da roda e como cada swipe muda o valor."""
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

p = d(className="android.widget.NumberPicker", instance=0)
b = p.info["bounds"]
print("bounds roda dia:", b)
cx, meio = (b["left"] + b["right"]) // 2, (b["top"] + b["bottom"]) // 2
passo = max(30, int((b["bottom"] - b["top"]) * 0.16))

for nome, cmd in (("baseline", None),
                  ("swipe CIMA (baixo->cima)", "up"),
                  ("swipe BAIXO (cima->baixo)", "down")):
    if cmd == "up":
        d.swipe(cx, b["bottom"] - passo, cx, b["top"] + passo, 0.08)
    elif cmd == "down":
        d.swipe(cx, b["top"] + passo, cx, b["bottom"] - passo, 0.08)
    time.sleep(0.9)
    xml = d.dump_hierarchy()
    print(f"\n[{nome}] dump={len(xml)}")
    dentro = [(t, nb) for t, nb in _nos_no_xml(xml)
              if b["left"] <= (nb["left"] + nb["right"]) // 2 <= b["right"]
              and b["top"] - 10 <= (nb["top"] + nb["bottom"]) // 2 <= b["bottom"] + 10]
    for t, nb in dentro:
        cy = (nb["top"] + nb["bottom"]) // 2
        print(f"   y={cy} {t!r}")
    print("   valor_no_centro:", _valor_no_centro(xml, b))
