"""Inspeciona o datepicker aberto AGORA e testa os seletores reais (descartavel)."""
import re

from tunel import garantir_para_serial
import uiautomator2 as u2

garantir_para_serial("127.0.0.1:63749", "devices.json")
d = u2.connect("127.0.0.1:63749")
print("activity:", d.app_current().get("activity"))
xml = d.dump_hierarchy()
open("_picker.xml", "w", encoding="utf-8").write(xml)

# classes dos elementos relevantes (picker wheels e botoes)
classes = {}
for m in re.finditer(r'class="([^"]+)"', xml):
    c = m.group(1)
    classes[c] = classes.get(c, 0) + 1
print("classes:", dict(sorted(classes.items(), key=lambda kv: -kv[1])[:12]))

print("\nButtons com texto/desc:")
for m in re.finditer(r'<node[^>]*class="android.widget.Button"[^>]*/?>', xml):
    f = m.group(0)
    tx = (re.search(r'text="([^"]*)"', f) or [None, ""])[1] if re.search(r'text="([^"]*)"', f) else ""
    ds = (re.search(r'content-desc="([^"]*)"', f).group(1) if re.search(r'content-desc="([^"]*)"', f) else "")
    cl = (re.search(r'class="([^"]*)"', f).group(1))
    print(f"  text={tx!r} desc={ds!r}")

print("\nElementos scrollable:")
for m in re.finditer(r'<node[^>]*scrollable="true"[^>]*/?>', xml):
    f = m.group(0)
    cl = re.search(r'class="([^"]*)"', f).group(1)
    ds = re.search(r'content-desc="([^"]*)"', f)
    tx = re.search(r'text="([^"]*)"', f)
    bd = re.search(r'bounds="([^"]*)"', f).group(1)
    print(f"  class={cl} desc={ds.group(1) if ds else ''!r} text={tx.group(1) if tx else ''!r} bounds={bd}")

# testes dos seletores que o codigo usa
print("\nTESTES:")
for expr, label in [
    ('d(className="android.widget.NumberPicker")', "NumberPicker count"),
]:
    try:
        el = d(className="android.widget.NumberPicker")
        print(f"  {label}: {el.count}")
    except Exception as exc:
        print(f"  {label}: ERRO {type(exc).__name__}: {exc}")

for t in ("OK", "CANCELAR", "Cancelar"):
    try:
        print(f"  d(text={t!r}).exists -> {d(text=t).exists}")
    except Exception as exc:
        print(f"  d(text={t!r}) ERRO {type(exc).__name__}: {exc}")

try:
    el = d(scrollable=True)
    print("  d(scrollable=True).count ->", el.count)
except Exception as exc:
    print("  scrollable seletor ERRO:", type(exc).__name__, exc)
