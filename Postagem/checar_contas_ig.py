"""Checa 1 por 1 cada conta no Instagram. Usa UA de Googlebot — IG serve SSR
pros bots com <title> contendo o username se perfil existe, ou "Instagram"
puro se nao existe. Deu certo na calibracao: @sarah.medeiros63_ retornou o
nome real; @jhsdfkjshdfkjsdhf99999 retornou so 'Instagram'."""
import re, time, random, html as _html
from pathlib import Path
import urllib.request, urllib.error

PASTA = Path(__file__).resolve().parent
UA = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"

# le todas as contas
contas = []
for arq, st in [("contas/Sarah_Medeiros/contas.txt", "CONFIRMADA"),
                 ("contas/Sarah_Medeiros/contas_pendentes.txt", "PENDENTE")]:
    p = PASTA / arq
    if not p.exists(): continue
    for l in p.read_text(encoding="utf-8").splitlines():
        if "|" not in l or "Medeiros" not in l: continue
        parts = [x.strip() for x in l.split("|")]
        if len(parts) < 5: continue
        contas.append({"status_salvo": st, "data": parts[0], "username": parts[2],
                        "email": parts[3], "senha": parts[4]})

# dedup por username (mantem o mais recente)
seen = {}
for c in sorted(contas, key=lambda c: c["data"], reverse=True):
    if c["username"].lower() not in seen:
        seen[c["username"].lower()] = c
contas = list(seen.values())
print(f"total contas unicas: {len(contas)}")

def checar(username):
    url = f"https://www.instagram.com/{username}/"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return "NAO_EXISTE", 404, ""
        return "INCONCLUSIVO", e.code, ""
    except Exception as e:
        return "INCONCLUSIVO", 0, str(e)[:120]
    t = re.search(r"<title>([^<]*)</title>", body)
    title = _html.unescape(t.group(1).strip()) if t else ""
    ogt = re.search(r'property="og:title"\s+content="([^"]+)"', body)
    og = _html.unescape(ogt.group(1).strip()) if ogt else ""
    # perfil existe: title = "Nome (@user) • Instagram photos..."
    # nao existe: title = "Instagram" puro
    existe = ("@" in title and username.lower() in title.lower()) or \
             ("@" in og and username.lower() in og.lower())
    if existe:
        # extrai nome
        mn = re.match(r"^(.*?)\s*\(", title)
        nome = (mn.group(1) if mn else "").strip()
        return "EXISTE", 200, nome
    if title.strip().lower() == "instagram" and not og:
        return "NAO_EXISTE", 200, ""
    return "INCONCLUSIVO", 200, title[:80]

validas = []
invalidas = []
inconclusivas = []
for i, c in enumerate(contas, 1):
    u = c["username"]
    res, code, extra = checar(u)
    c["check"] = res; c["http"] = code; c["nome_ig"] = extra
    tag = {"EXISTE":"✓","NAO_EXISTE":"✗","INCONCLUSIVO":"?"}[res]
    print(f"[{i:2}/{len(contas)}] {tag} @{u:<25} -> {res:<12} ({code}) {extra}")
    if res == "EXISTE": validas.append(c)
    elif res == "NAO_EXISTE": invalidas.append(c)
    else: inconclusivas.append(c)
    time.sleep(1.2 + random.random())

for nome, grupo in [("validas", validas), ("invalidas", invalidas), ("inconclusivas", inconclusivas)]:
    p = PASTA / f"check_{nome}.txt"
    linhas = [f"{c['status_salvo']:10} | @{c['username']:<25} | {c.get('nome_ig','')[:25]:<25} | {c['data']} | {c['email']}"
              for c in grupo]
    p.write_text(("\n".join(linhas) + "\n") if linhas else "", encoding="utf-8")
    print(f"\n{nome}: {len(grupo)} -> {p}")

print(f"\nRESUMO: EXISTE={len(validas)} NAO_EXISTE={len(invalidas)} INCONCLUSIVO={len(inconclusivas)}")
