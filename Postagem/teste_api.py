"""Testa a web_profile_info API do IG (precisa header X-IG-App-ID)."""
import urllib.request, urllib.error

HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
    "X-IG-App-ID": "936619743392459",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.instagram.com/",
}

for u in ["instagram", "sarah.medeiros63_", "sarahhmedeiros1",
          "jhsdfkjshdfkjsdhf99999987665544321", "aaaaaaaa_naoexisto_bgl_zzz",
          "sarah.medeiros_84", "s.medeiros_29"]:
    url = f"https://www.instagram.com/api/v1/users/web_profile_info/?username={u}"
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            code = r.status
            body = r.read().decode("utf-8", "replace")
            # procura username, follower_count, etc
            import json as _j
            try:
                j = _j.loads(body)
                user = j.get("data", {}).get("user", {})
                if user:
                    print(f"@{u:30} -> EXISTE ({code}) fullname='{user.get('full_name','')[:30]}' pk={user.get('id','')[:15]} followers={user.get('edge_followed_by',{}).get('count','?')} is_private={user.get('is_private')}")
                else:
                    print(f"@{u:30} -> SEM USER ({code}) body={body[:200]}")
            except Exception as e:
                print(f"@{u:30} -> PARSE ERR {e} body={body[:200]}")
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        print(f"@{u:30} -> HTTP {e.code} body={body[:200]}")
    except Exception as e:
        print(f"@{u:30} -> ERR {e}")
