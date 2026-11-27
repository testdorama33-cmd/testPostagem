"""Abre tunel fresco (sem reiniciar o app) e testa o datepicker digitando."""
import re
import subprocess
import time

import uiautomator2 as u2

from phonegrid import criar_cliente
from tunel import abrir_da_listagem

ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"
pg = criar_cliente()
lista = pg.listar()
item = next((d for d in lista.get("dataList") or []
             if (d.get("envName") or "").strip() == "nova"), None)
print("achou device:", bool(item), "envStatus:", item and item.get("envStatus"))
ctx = abrir_da_listagem(item)
subprocess.run([ADB, "connect", ctx["serial"]], capture_output=True)
time.sleep(1.5)
print(subprocess.run([ADB, "devices"], capture_output=True, text=True).stdout)

d = u2.connect(ctx["serial"])
print("activity:", d.app_current().get("activity"))

# abre o picker se ainda nao estiver aberto
if d(className="android.widget.NumberPicker").count < 2:
    alvo = d(descriptionContains="Data de nascimento")
    print("alvos:", alvo.count)
    alvo[0].click()
    time.sleep(2.5)

xml = d.dump_hierarchy()
eds = [tuple(map(int, m.groups())) for m in re.finditer(
    r'class="android.widget.EditText"[^>]*bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', xml)]
eds.sort(key=lambda b: b[0])
print("edittexts:", eds)

for (l, t, r, b), valor in zip(eds, ("17", "nov.", "2001")):
    x, y = (l + r) // 2, (t + b) // 2
    print("digitando", repr(valor))
    d.click(x, y)
    time.sleep(0.4)
    try:
        d.send_keys(valor, clear=True)
    except TypeError:
        d.send_keys(valor)
    time.sleep(0.6)
    d.press("enter")
    time.sleep(0.7)

xml2 = d.dump_hierarchy()
print("centrais agora:", [m.group(1) for m in re.finditer(r'class="android.widget.EditText"[^>]*text="([^"]*)"', xml2)])
print("DEFINIR existe:", d(text="DEFINIR").exists)
if d(text="DEFINIR").exists:
    d(text="DEFINIR").click()
    time.sleep(1.5)
    print("activity:", d.app_current().get("activity"))
    xml3 = d.dump_hierarchy()
    print("nascimento na tela:", re.findall(r'text="([^"]*de [a-z]+\.? de \d{4}[^"]*)"', xml3))
    print("Avançar count:", d(descriptionContains="Avançar").count)
