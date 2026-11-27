"""Tenta descobrir endpoint pra trocar proxy."""
from phonegrid import PhoneGrid
pg = PhoneGrid()

# IDs: proxy5 e Jaqueline (menor risco)
PROXY5 = "1739143996983052"
JAQUELINE = "1736643139160751"

for path in ["/api/cloudphone/bindProxy", "/api/cloudphone/setProxy",
             "/api/cloudphone/updateProxy", "/api/cloudphone/update",
             "/api/cloudphone/proxyBind", "/api/cloudphone/bind"]:
    for payload in [
        {"id": JAQUELINE, "proxyId": PROXY5},
        {"ids": [JAQUELINE], "proxyId": PROXY5},
        {"id": JAQUELINE, "proxyIds": [PROXY5]},
    ]:
        try:
            r = pg._post(path, payload, timeout=20)
            print(f"[OK] {path} payload={payload} -> {r}")
        except Exception as e:
            msg = str(e)[:200]
            print(f"[?]  {path} payload={payload} -> {msg}")
