"""Gira as rodas no picker aberto (sem u2 concorrente) e confere por dump+print."""
import re
import subprocess
import time

import uiautomator2 as u2

from create_account import MES_ABREV, _rodar_roda, _valor_no_centro
from phonegrid import criar_cliente
from tunel import abrir_da_listagem

ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"


class LG:
    def info(self, m): print("  ", m)
    def warning(self, m): print("  WARN", m)


pg = criar_cliente()
it = next(x for x in pg.listar()["dataList"] if (x.get("envName") or "") == "nova")
ctx = abrir_da_listagem(it)
subprocess.run([ADB, "connect", ctx["serial"]], capture_output=True)
time.sleep(1)
d = u2.connect(ctx["serial"])

if d(className="android.widget.NumberPicker").count < 2:
    print("picker fechado; abrindo pelo campo")
    bt = d(className="android.widget.Button", descriptionContains="Data de nascimento")
    print("botoes com 'Data de nascimento':", bt.count)
    if bt.count:
        bt[0].click()
    time.sleep(2.5)
print("pickers:", d(className="android.widget.NumberPicker").count)
if d(className="android.widget.NumberPicker").count < 2:
    raise SystemExit("nao abriu")

xml = d.dump_hierarchy()
for i in range(3):
    b = d(className="android.widget.NumberPicker", instance=i).info["bounds"]
    print(f"roda {i}: {b} centro lido={_valor_no_centro(xml, b)}")

lg = LG()
print("dia -> 17:", _rodar_roda(d, 0, "17", [str(i).zfill(2) for i in range(1, 32)], lg))
print("mes -> fev.:", _rodar_roda(d, 1, "fev.", MES_ABREV, lg))
print("ano -> 2001:", _rodar_roda(d, 2, "2001", [str(a) for a in range(1900, 2029)], lg))
subprocess.run([ADB, "-s", ctx["serial"], "exec-out", "screencap", "-p"],
               stdout=open("_roda.png", "wb"))
print("print salvo em _roda.png")
