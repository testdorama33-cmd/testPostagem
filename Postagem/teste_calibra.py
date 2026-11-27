"""Testa detectores de EXISTE vs NAO_EXISTE em IG, pra calibrar."""
import urllib.request, urllib.error

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}

for u in ["instagram", "sarah.medeiros63_", "sarahhmedeiros1",
          "jhsdfkjshdfkjsdhf99999987665544321", "aaaaaaaa_naoexisto_bgl_zzz"]:
    url = f"https://www.instagram.com/{u}/"
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            code = r.status
            body = r.read().decode("utf-8", "replace")
            print(f"\n=== @{u} -> HTTP {code} / {len(body)} bytes ===")
            bl = body.lower()
            marcadores = {
                "page isnt available": "page isn't available" in bl or "esta página não está disponível" in bl or "sorry, this page" in bl,
                "@username explicit": f'"username":"{u}"' in body,
                "biography": "biography" in bl,
                "followers_count": "followers_count" in bl,
                "profilePage": '"ProfilePage"' in body,
                "notFound in title": "página não encontrada" in bl or "not found" in bl,
                "og:title com @": f'property="og:title"' in body,
                "login/signup": "accounts/login" in bl,
                "require_login": "Please wait a few minutes before you try again" in body,
            }
            for k, v in marcadores.items():
                print(f"  {k:30} = {v}")
            # extrai og:title se tiver
            import re
            mt = re.search(r'<title>([^<]+)</title>', body)
            if mt: print(f"  <title>: {mt.group(1)[:120]}")
            og = re.search(r'property="og:title"\s+content="([^"]+)"', body)
            if og: print(f"  og:title: {og.group(1)[:120]}")
            og2 = re.search(r'property="og:description"\s+content="([^"]+)"', body)
            if og2: print(f"  og:desc:  {og2.group(1)[:200]}")
    except urllib.error.HTTPError as e:
        print(f"\n=== @{u} -> HTTP ERR {e.code} ===")
    except Exception as e:
        print(f"\n=== @{u} -> ERR {e} ===")
