"""Com o picker ABERTO: aplica escala, gira as 3 rodas e confere por print."""
import subprocess
import time

import uiautomator2 as u2

import create_account as ca
from phonegrid import criar_cliente
from tunel import abrir_da_listagem

ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"

pg = criar_cliente()
it = next(x for x in pg.listar()["dataList"] if (x.get("envName") or "") == "nova")
ctx = abrir_da_listagem(it)
subprocess.run([ADB, "connect", ctx["serial"]], capture_output=True)
time.sleep(1)
d = u2.connect(ctx["serial"])
ca._serial_global = ctx["serial"]
ca._calc_fator(d)
print("FATOR:", ca._FATOR)
print("pickers:", d(className="android.widget.NumberPicker").count)


class LG:
    def info(self, m): print("  ", m)
    def warning(self, m): print("  WARN", m)


lg = LG()
print("dia:", ca._rodar_roda(d, 0, "17", [str(i).zfill(2) for i in range(1, 32)], lg))
print("mes:", ca._rodar_roda(d, 1, "fev.", ca.MES_ABREV, lg))
print("ano:", ca._rodar_roda(d, 2, "2001", [str(a) for a in range(1900, 2029)], lg))
subprocess.run([ADB, "-s", ctx["serial"], "exec-out", "screencap", "-p"],
               stdout=open("_fim.png", "wb"))
print("print em _fim.png")
