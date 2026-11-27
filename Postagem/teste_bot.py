"""Testa com user-agent de bot/crawler (IG as vezes serve SSR)."""
import urllib.request, urllib.error, re

UAS = [
    ("googlebot",  "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"),
    ("facebookextern", "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)"),
    ("whatsapp",   "WhatsApp/2.19.81 A"),
    ("twitterbot", "Twitterbot/1.0"),
    ("bingbot",    "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)"),
]

for nome, ua in UAS:
    print(f"\n### UA: {nome} ###")
    for u in ["instagram", "sarah.medeiros63_", "jhsdfkjshdfkjsdhf99999987665544321"]:
        url = f"https://www.instagram.com/{u}/"
        req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "text/html,*/*"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                body = r.read().decode("utf-8", "replace")
                t = re.search(r"<title>([^<]*)</title>", body)
                ogt = re.search(r'property="og:title"\s+content="([^"]+)"', body)
                print(f"  @{u:40} HTTP {r.status} size={len(body)} title='{(t.group(1) if t else '').strip()[:60]}' og='{(ogt.group(1) if ogt else '')[:80]}'")
        except urllib.error.HTTPError as e:
            print(f"  @{u:40} HTTP {e.code}")
        except Exception as e:
            print(f"  @{u:40} ERR {e}")
