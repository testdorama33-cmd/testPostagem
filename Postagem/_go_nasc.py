"""Navega da tela atual ate o picker de data (para teste)."""
import time
from tunel import garantir_para_serial
import uiautomator2 as u2
import mailbox, create_account as ca
S="127.0.0.1:50662"; ca._serial_global=S
lg=ca.logger_do(S); garantir_para_serial(S,"devices.json")
d=u2.connect(S); ca._calc_fator(d)
email="fcarreta986+pickteste4@gmail.com"
if ca._tem_ancora(ca.dump_xml(d) or "", ca.ANC_EMAIL):
    ca.preencher_campo(d,"email",email,lg); ca.avancar(d,lg); time.sleep(3)
x=ca.dump_xml(d) or ""
if "continuar a criar conta" in x.lower():
    ca.clicar_desc(d,"Continuar a criar conta"); time.sleep(2)
cod=mailbox.esperar_codigo(email,timeout=200,intervalo=5); lg.info(f"cod {cod}")
ca.preencher_campo(d,"",cod,lg); ca.avancar(d,lg)
ca.esperar_ancoras_interno(d,ca.ANC_SENHA,90,lg)
ca.preencher_campo(d,"senha","Teste2026A7",lg); ca.avancar(d,lg)
ca.esperar_ancoras_interno(d,ca.ANC_NASC_LABEL,90,lg)
lg.info("NA TELA DE NASCIMENTO")
bt=d(className="android.widget.Button",descriptionContains="Data de nascimento")
bx=bt[0].info["bounds"]; ca._clicar_bounds(d,(bx["left"],bx["top"],bx["right"],bx["bottom"]),0.62)
for _ in range(20):
    if d(className="android.widget.NumberPicker").count>=2: break
    time.sleep(0.5)
print("PICKER ABERTO", d(className="android.widget.NumberPicker").count)
