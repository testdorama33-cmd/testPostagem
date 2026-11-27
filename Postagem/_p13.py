"""Aplica a data (17/02/2001) no picker ABERTO e confirma, com prints."""
import re
import subprocess
import time

import uiautomator2 as u2

from create_account import definir_data_picker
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
print("pickers:", d(className="android.widget.NumberPicker").count)
for i in range(3):
    try:
        print(i, d(className="android.widget.NumberPicker", instance=i).info["bounds"])
    except Exception as e:
        print(i, "erro", e)
print("DEFINIR:", d(text="DEFINIR").exists)

definir_data_picker(d, "17", "02", "2001", LG())
time.sleep(1)
print("depois -> pickers:", d(className="android.widget.NumberPicker").count)
print("data na tela:", re.findall(r'text="([^"]*de [a-z]+\.? de \d{4}[^"]*)"', d.dump_hierarchy()))
