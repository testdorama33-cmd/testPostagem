"""Escreve email/senha navegando a tela atual (uso manual)."""
import sys, time
from tunel import garantir_para_serial
import uiautomator2 as u2
import create_account as ca
S="127.0.0.1:50662"; ca._serial_global=S
lg=ca.logger_do(S); garantir_para_serial(S,"devices.json")
d=u2.connect(S); ca._calc_fator(d)
acao=sys.argv[1]
if acao=="email":
    ca.preencher_campo(d,"email",sys.argv[2],lg); ca.clicar_desc(d,"Avançar")
elif acao=="cod":
    ca.preencher_campo(d,"",sys.argv[2],lg); ca.clicar_desc(d,"Avançar")
elif acao=="senha":
    ca.preencher_campo(d,"senha",sys.argv[2],lg); ca.clicar_desc(d,"Avançar")
elif acao=="pick":
    bt=d(className="android.widget.Button",descriptionContains="Data de nascimento")
    if bt.count:
        bx=bt[0].info["bounds"]
        ca._clicar_bounds(d,(bx["left"],bx["top"],bx["right"],bx["bottom"]),0.62)
    else:
        ca.clicar_desc(d,"Data de nascimento")
time.sleep(int(sys.argv[3]) if len(sys.argv)>3 else 4)
x=ca.dump_xml(d) or ""
print("tela:", [t for t in __import__("re").findall(r'content-desc="([^"]{3,45})"',x) if t][:10])
