"""Leva o fluxo ate a tela de nascimento e testa o picker (sem criar conta)."""
import logging, re, sys, time
from tunel import garantir_para_serial
import uiautomator2 as u2
import create_account as ca

S = "127.0.0.1:50662"
ca._serial_global = S
lg = ca.logger_do(S)
garantir_para_serial(S, "devices.json")
d = u2.connect(S)
ca._calc_fator(d)
ca.esperar_ig_front(d, lg)

# chega na tela de data
ca.esperar(ca.ANC_LOGIN, 20) if hasattr(ca, "esperar") else None
ca.clicar_desc(d, "Criar nova conta")
time.sleep(3)
if ca._tem_ancora(ca.dump_xml(d) or "", ca.ANC_ESCOLHA_EMAIL):
    ca.clicar_desc(d, "Cadastrar-se com o email")
    time.sleep(3)
ca.esperar_ancoras_interno(d, ca.ANC_EMAIL, 30, lg)
email = "fcarreta986+testepicker@gmail.com"
ca.preencher_campo(d, "email", email, lg)
ca.clicar_desc(d, "Avançar")
time.sleep(2)
x = ca.dump_xml(d) or ""
if "continuar a criar conta" in x.lower():
    ca.clicar_desc(d, "Continuar a criar conta"); time.sleep(2)
import mailbox
cod = mailbox.esperar_codigo(email, timeout=180, intervalo=5)
lg.info(f"codigo {cod}")
ca.preencher_campo(d, "", cod, lg)
ca.clicar_desc(d, "Avançar")
ca.esperar_ancoras_interno(d, ca.ANC_SENHA, 60, lg)
ca.preencher_campo(d, "senha", "Teste2026#ab", lg)
ca.clicar_desc(d, "Avançar")
ca.esperar_ancoras_interno(d, ca.ANC_NASC_LABEL, 60, lg)
lg.info("TELA DE NASCIMENTO")

# abre o picker
bt = d(className="android.widget.Button", descriptionContains="Data de nascimento")
if bt.count:
    bx = bt[0].info["bounds"]
    ca._clicar_bounds(d, (bx["left"], bx["top"], bx["right"], bx["bottom"]), 0.62)
else:
    ca.clicar_desc(d, "Data de nascimento")
for _ in range(20):
    if d(className="android.widget.NumberPicker").count >= 2:
        break
    time.sleep(0.5)
print("pickers:", d(className="android.widget.NumberPicker").count)
cols = ca._picker_colunas(d)
for i, c in enumerate(cols):
    print(i, "texto=", repr(c["texto"]), "edit=", c["edit"], "mais=", c["y_mais"], "menos=", c["y_menos"])
open("_picker_teste.xml","w",encoding="utf-8").write(ca.dump_xml(d) or "")
