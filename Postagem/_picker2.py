"""Abre o datepicker real e inspeciona a estrutura (descartavel)."""
import re
import time

import campanha
import uiautomator2 as u2

SERIAL = campanha.preparar_device("nova")
print("serial:", SERIAL)
d = u2.connect(SERIAL)
print("activity:", d.app_current().get("activity"))

# abre o picker
el = d(descriptionContains="Data de nascimento")
print("alvo count:", el.count)
if el.count:
    el[0].click()
time.sleep(2.5)

xml = d.dump_hierarchy()
open("_picker.xml", "w", encoding="utf-8").write(xml)
print("dump len:", len(xml))

print("\nnodes (class | text | desc | bounds | scrollable):")
for m in re.finditer(r"<node[^>]*/?>", xml):
    f = m.group(0)
    def g(k):
        mm = re.search(k + r'="([^"]*)"', f)
        return mm.group(1) if mm else ""
    cl = g("class")
    if cl.endswith(".FrameLayout") or cl.endswith(".View") or "DecorView" in cl:
        continue
    print(f"  {cl} | {g('text')!r} | {g('content-desc')!r} | {g('bounds')} | scroll={g('scrollable')}")

print("\nNumberPicker count:", d(className="android.widget.NumberPicker").count)
print("EditText count:", d(className="android.widget.EditText").count)
for t in ("OK", "CANCELAR", "Cancelar"):
    print(f"text={t!r}.exists ->", d(text=t).exists)
print("scrollable count:", d(scrollable=True).count)
