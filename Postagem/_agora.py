"""Snapshot urgente: o que esta na tela AGORA (descartavel)."""
import re

from tunel import garantir_para_serial
import uiautomator2 as u2

garantir_para_serial("127.0.0.1:63749", "devices.json")
d = u2.connect("127.0.0.1:63749")
print("pkg/activity:", d.app_current())
xml = d.dump_hierarchy()
open("_agora.xml", "w", encoding="utf-8").write(xml)
print("dump len:", len(xml))
textos = [t for t in re.findall(r'text="([^"]{2,50})"', xml) if t.strip()]
descs = [t for t in re.findall(r'content-desc="([^"]{2,50})"', xml) if t.strip()]
print("TEXTO:", list(dict.fromkeys(textos))[:16])
print("DESC:", list(dict.fromkeys(descs))[:16])
for m in re.finditer(r'<node[^>]*EditText[^>]*/?>', xml):
    f = m.group(0)
    tx = re.search(r'text="([^"]*)"', f).group(1)
    ds = re.search(r'content-desc="([^"]*)"', f).group(1)
    fo = re.search(r'focused="(\w+)"', f).group(1)
    bd = re.search(r'bounds="([^"]*)"', f).group(1)
    pw = re.search(r'password="(\w+)"', f)
    print(f"EDIT text={tx!r} desc={ds!r} foc={fo} pwd={pw.group(1) if pw else '?'} bounds={bd}")
