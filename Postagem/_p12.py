"""Probe 2: fecha a folha no scrim e tenta abrir o picker pelo campo."""
import re
import subprocess
import time

import uiautomator2 as u2

from phonegrid import criar_cliente
from tunel import abrir_da_listagem

ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"


def estado(d, rot):
    xml = d.dump_hierarchy()
    print(f"[{rot}] pick={d(className='android.widget.NumberPicker').count} "
          f"fechar={d(description='Fechar').exists}")
    print("   ", re.findall(r'text="([^"]*)"', xml)[:12])
    return xml


pg = criar_cliente()
it = next(x for x in pg.listar()["dataList"] if (x.get("envName") or "") == "nova")
ctx = abrir_da_listagem(it)
subprocess.run([ADB, "connect", ctx["serial"]], capture_output=True)
time.sleep(1)
d = u2.connect(ctx["serial"])
estado(d, "inicio")

print("clique no scrim (540,300)")
d.click(540, 300)
time.sleep(1.5)
estado(d, "apos scrim")

print("clique no campo (540,952)")
d.click(540, 952)
time.sleep(2.5)
xml = estado(d, "apos campo")
if d(className="android.widget.NumberPicker").count >= 2:
    print("PICKER ABRIU")
