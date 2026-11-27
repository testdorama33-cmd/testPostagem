import collections
import re

x = open("_tela.xml", encoding="utf-8").read()
print("len", len(x))
print(collections.Counter(re.findall(r'class="([^"]*)"', x)).most_common(8))
for n in re.findall(r"<node[^>]{0,150}", x)[:6]:
    print(n)
