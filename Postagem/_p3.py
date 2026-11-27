"""Clica no campo Data de nascimento por bounds e inspeciona o que abre."""
import re
import time

from tunel import garantir_para_serial
import uiautomator2 as u2

S = "127.0.0.1:63749"
garantir_para_serial(S, "devices.json")
d = u2.connect(S)
xml = d.dump_hierarchy()
open("_antes.xml", "w", encoding="utf-8").write(xml)

alvo = None
for m in re.finditer(r"<node[^>]*/?>", xml):
    f = m.group(0)
    if "Data de nascimento" not in f:
        continue
    mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
    cl = re.search(r'class="([^"]*)"', f).group(1)
    clic = re.search(r'clickable="([^"]*)"', f).group(1)
    print("node:", cl, "clickable=" + clic, mb.group(0))
    if clic == "true" and alvo is None:
        alvo = tuple(map(int, mb.groups()))

if not alvo:
    print("nenhum node clickable com esse texto")
else:
    l, t, r, b = alvo
    print("clicando em", (l + r) // 2, (t + b) // 2)
    d.click((l + r) // 2, (t + b) // 2)
    time.sleep(2.5)
    xml2 = d.dump_hierarchy()
    open("_depois.xml", "w", encoding="utf-8").write(xml2)
    print("dump depois:", len(xml2))
    print("NumberPicker:", d(className="android.widget.NumberPicker").count)
    print("EditText:", d(className="android.widget.EditText").count)
    for m in re.finditer(r'<node[^>]*text="[^"]+"[^>]*/?>', xml2):
        f = m.group(0)
        tx = re.search(r'text="([^"]*)"', f).group(1)
        cl = re.search(r'class="([^"]*)"', f).group(1)
        bd = re.search(r'bounds="([^"]*)"', f)
        print(" ", cl, repr(tx), bd.group(1) if bd else "")
