"""add_email.py — conecta uma conta Gmail NOVA ao projeto num comando so.

Uso:
    python add_email.py novaconta123@gmail.com
    python add_email.py novaconta123@gmail.com --limite 5

O que faz:
  1) abre o navegador p/ VOCE logar NA CONTA NOVA e autorizar (gmail.readonly);
  2) confere que a caixa autorizada e a mesma do argumento (aborta se divergir);
  3) salva token_<prefixo>.json;
  4) registra no config.json (mapa "tokens") e no campanha.json (lista "emails").

Pre-requisito: o email precisa estar como "Usuario de teste" na Tela de
consentimento OAuth (Google Cloud Console) do MESMO projeto do credentials.json,
senao o Google recusa a autorizacao.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

PASTA = Path(__file__).resolve().parent
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
SECRETS = PASTA / "credentials.json"
CONFIG = PASTA / "config.json"
CAMPANHA = PASTA / "campanha.json"


def _carregar(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _salvar(p: Path, d: dict) -> None:
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print("uso: python add_email.py conta@gmail.com [--limite N]")
        return 1
    email = args[0].strip().lower()
    if "@" not in email:
        print("email invalido")
        return 1
    limite = 5
    if "--limite" in sys.argv:
        try:
            limite = int(sys.argv[sys.argv.index("--limite") + 1])
        except (ValueError, IndexError):
            pass

    prefixo = email.split("@")[0]
    token_file = f"token_{prefixo}.json"
    token_path = PASTA / token_file

    if not SECRETS.exists():
        print("credentials.json nao encontrado — nao da pra autorizar.")
        return 1

    print(f"autorizando {email} ... LOGUE COM ESSA CONTA na janela do Google.")
    flow = InstalledAppFlow.from_client_secrets_file(str(SECRETS), SCOPES)
    creds = flow.run_local_server(port=0)

    # confere identidade: aborta se logou na conta errada
    try:
        svc = build("gmail", "v1", credentials=creds)
        autorizada = (svc.users().getProfile(userId="me").execute()
                      .get("emailAddress", "")).lower()
    except Exception as exc:
        print(f"nao consegui conferir a caixa ({type(exc).__name__}) — abortando.")
        return 1
    if autorizada != email:
        print(f"ERRO: voce logou em '{autorizada}', nao em '{email}'. Nada foi salvo.")
        return 1

    token_path.write_text(creds.to_json(), encoding="utf-8")
    print(f"token salvo: {token_file}")

    # config.json -> tokens[prefixo] = token_file
    cfg = _carregar(CONFIG)
    cfg.setdefault("tokens", {})[prefixo] = token_file
    _salvar(CONFIG, cfg)
    print(f"config.json: tokens['{prefixo}'] = {token_file}")

    # campanha.json -> emails[] (sem duplicar)
    camp = _carregar(CAMPANHA)
    emails = camp.setdefault("emails", [])
    if any(e.get("endereco", "").lower() == email for e in emails):
        print("ja existia em campanha.json — atualizei o token.")
        for e in emails:
            if e.get("endereco", "").lower() == email:
                e["token"] = token_file
    else:
        emails.append({
            "endereco": email,
            "token": token_file,
            "limite_diario": limite,
            "usado_hoje": 0,
            "tentativas_hoje": 0,
        })
        print(f"campanha.json: + {email} (limite {limite}/dia)")
    _salvar(CAMPANHA, camp)

    print("\nPRONTO. Ja entra no rodizio de emails na proxima campanha.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
