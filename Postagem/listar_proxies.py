"""Lista proxies disponiveis no PhoneGrid."""
import json
from phonegrid import PhoneGrid
pg = PhoneGrid()
r = pg.proxy_listar()
print("TIPO:", type(r).__name__)
print(json.dumps(r, ensure_ascii=False, indent=2)[:3000])
