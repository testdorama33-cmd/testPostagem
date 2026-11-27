import base64, gzip, sys
from phonegrid import criar_cliente
pg = criar_cliente(); S = "1738135971715235"
pg.shell(S, "screencap -p /sdcard/s.png; toybox gzip -c /sdcard/s.png | toybox base64 > /sdcard/s.b64")
tam = int((pg.shell(S, "toybox stat -c %s /sdcard/s.b64") or "0").strip() or 0)
partes, off = [], 0
while off < tam:
    b = pg.shell(S, f"toybox dd if=/sdcard/s.b64 bs=3500 skip={off//3500} count=1 2>/dev/null") or ""
    if not b: break
    partes.append(b); off += len(b)
b64 = "".join("".join(ch for ch in p if ch.isalnum() or ch in "+/=") for p in partes)
open(sys.argv[1], "wb").write(gzip.decompress(base64.b64decode(b64)))
print("ok")
