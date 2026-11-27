"""Testa definir_data_picker real (arrasto) ate 17/fev/2001 e confirma."""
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
it = next(d for d in pg.listar()["dataList"] if (d.get("envName") or "") == "nova")
ctx = abrir_da_listagem(it)
subprocess.run([ADB, "connect", ctx["serial"]], capture_output=True)
time.sleep(1.5)
d = u2.connect(ctx["serial"])

if d(className="android.widget.NumberPicker").count < 2:
    d.click(540, 952)
    time.sleep(2.5)
print("pickers abertos:", d(className="android.widget.NumberPicker").count)

definir_data_picker(d, "17", "02", "2001", LG())
time.sleep(1.2)
print("activity:", d.app_current().get("activity"))
print("data na tela:", re.findall(r'text="([^"]*de [a-z]+\.? de \d{4}[^"]*)"', d.dump_hierarchy()))
print("Avançar:", d(descriptionContains="Avançar").count)
