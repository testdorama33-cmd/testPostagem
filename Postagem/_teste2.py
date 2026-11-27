"""Teste do picker pela nova infra (API), sem u2."""
import time
import create_account as ca
S="127.0.0.1:50662"; ca._serial_global=S
ca._FATOR=1.0
lg=ca.logger_do(S)
x=ca.dump_xml(None) or ""
print("tela:", __import__("re").findall(r'content-desc="([^"]{4,30})"', x)[:5])
