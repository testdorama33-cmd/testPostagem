import re
import sys

x = open(sys.argv[1], encoding="utf-8").read()
for f in re.findall(r"<node[^>]*/?>", x):
    t = re.search(r'text="([^"]*)"', f)
    dd = re.search(r'content-desc="([^"]*)"', f)
    c = re.search(r'class="([^"]*)"', f)
    b = re.search(r'bounds="([^"]*)"', f)
    if (t and t.group(1)) or (dd and dd.group(1)):
        print(c.group(1) if c else "?", "|", t.group(1) if t else "", "|",
              dd.group(1) if dd else "", "|", b.group(1) if b else "")
