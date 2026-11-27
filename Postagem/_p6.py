"""Probe passo a passo do NumberPicker: tap no centro, dumps, teclado."""
import re
import subprocess
import time

import uiautomator2 as u2

from phonegrid import criar_cliente
from tunel import abrir_da_listagem

ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"


def dump(d, nome):
    xml = d.dump_hierarchy()
    open(nome, "w", encoding="utf-8").write(xml)
    print(f"  [{nome}] len={len(xml)}")
    print("   centros:", [m.group(1) for m in re.finditer(r'class="android.widget.EditText"[^>]*text="([^"]*)"', xml)])
    print("   pickers:", len(re.findall(r'NumberPicker', xml)))


pg = criar_cliente()
item = next(d for d in pg.listar()["dataList"] if (d.get("envName") or "") == "nova")
ctx = abrir_da_listagem(item)
subprocess.run([ADB, "connect", ctx["serial"]], capture_output=True)
time.sleep(1.5)
d = u2.connect(ctx["serial"])

if d(className="android.widget.NumberPicker").count < 2:
    d(descriptionContains="Data de nascimento")[0].click()
    time.sleep(2.5)

dump(d, "_s0.xml")

print("tap no dia (288,1268)")
d.click(288, 1268)
time.sleep(0.8)
dump(d, "_s1.xml")
print("foco:", d(className="android.widget.EditText").count)
xml = d.dump_hierarchy()
for m in re.finditer(r'<node[^>]*EditText[^>]*/?>', xml):
    f = m.group(0)
    print("  ed:", re.findall(r'(focused|text|bounds)="([^"]*)"', f))

print("apaga e digita 17 via adb")
subprocess.run([ADB, "-s", ctx["serial"], "shell", "input", "keyevent", "123"], capture_output=True)
time.sleep(0.3)
subprocess.run([ADB, "-s", ctx["serial"], "shell", "input", "text", "17"], capture_output=True)
time.sleep(0.8)
dump(d, "_s2.xml")
subprocess.run([ADB, "-s", ctx["serial"], "shell", "input", "keyevent", "66"], capture_output=True)
time.sleep(1.0)
dump(d, "_s3.xml")
print("texto da tela:", re.findall(r'text="([^"]*de [a-z]+\.? de \d{4})"', d.dump_hierarchy()))
