"""Abre o tunel, fecha a folha e TATEIA qual y abre o picker (com print a cada tentativa)."""
import subprocess
import time

import uiautomator2 as u2

from phonegrid import criar_cliente
from tunel import abrir_da_listagem

ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"

pg = criar_cliente()
it = next(x for x in pg.listar()["dataList"] if (x.get("envName") or "") == "nova")
ctx = abrir_da_listagem(it)
subprocess.run([ADB, "connect", ctx["serial"]], capture_output=True)
time.sleep(1)
d = u2.connect(ctx["serial"])


def printar(nome):
    subprocess.run([ADB, "-s", ctx["serial"], "exec-out", "screencap", "-p"],
                   stdout=open(nome, "wb"))


def estado(rot):
    print(f"[{rot}] pick={d(className='android.widget.NumberPicker').count} "
          f"folha={d(description='Fechar').exists}")
    printar(f"_{rot}.png")


estado("00inicio")

# fecha a folha pelo X
if d(description="Fechar").exists:
    d(description="Fechar")[0].click()
    time.sleep(1.5)
estado("01fechada")

for y in (985, 1005, 930, 1040, 1090):
    d.click(540, y)
    time.sleep(2.0)
    n = d(className="android.widget.NumberPicker").count
    print(f"clique y={y} -> pickers={n}")
    if n >= 2:
        printar(f"_abriu_{y}.png")
        print("ABRIU com y =", y)
        break
    if d(description="Fechar").exists:
        d(description="Fechar")[0].click()
        time.sleep(1.2)
