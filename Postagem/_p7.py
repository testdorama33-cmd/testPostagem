"""Testa girar as rodas do datepicker por arrasto (como o usuario faz)."""
import re
import subprocess
import time

import uiautomator2 as u2

from create_account import MES_ABREV, _rodar_roda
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
    d.click(540, 952)  # campo Data de nascimento
    time.sleep(2.5)
print("pickers abertos:", d(className="android.widget.NumberPicker").count)

class LG:
    def info(self, m): print("  ", m)
    def warning(self, m): print("  WARN", m)

lg = LG()
ano_lista = [str(a) for a in range(1900, 2031)]
print("dia -> 17:", _rodar_roda(d, 0, "17", [str(i) for i in range(1, 32)], lg))
print("mes -> fev.:", _rodar_roda(d, 1, "fev.", MES_ABREV, lg))
print("ano -> 2001:", _rodar_roda(d, 2, "2001", ano_lista, lg))

xml = d.dump_hierarchy()
print("centrais finais:", [m.group(1) for m in re.finditer(r'class="android.widget.EditText"[^>]*text="([^"]*)"', xml)])
print("DEFINIR:", d(text="DEFINIR").exists)
if d(text="DEFINIR").exists:
    d(text="DEFINIR").click()
    time.sleep(1.8)
    print("activity:", d.app_current().get("activity"))
    print("data na tela:", re.findall(r'text="([^"]*de [a-z]+\.? de \d{4})"', d.dump_hierarchy()))
    print("Avançar:", d(descriptionContains="Avançar").count)
