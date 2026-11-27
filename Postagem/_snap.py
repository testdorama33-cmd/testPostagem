import re, sys
from tunel import garantir_para_serial
import uiautomator2 as u2
S = "127.0.0.1:50662"
garantir_para_serial(S, "devices.json")
d = u2.connect(S)
print("cur:", d.app_current())
xml = d.dump_hierarchy()
open("_now.xml","w",encoding="utf-8").write(xml)
for m in re.finditer(r'<node[^>]*/?>', xml):
    f=m.group(0)
    def g(k):
        mm=re.search(k+r'="([^"]*)"',f); return mm.group(1) if mm else ''
    if g('clickable')=='true' or g('text') or g('content-desc'):
        print(g('class'),'|',repr(g('text')),'|',repr(g('content-desc')),'|',g('bounds'))
