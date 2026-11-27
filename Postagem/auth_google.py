"""
auth_google.py — Autenticação OAuth 2.0 (Google Cloud) para leitura do Gmail.

Uso:
    python auth_google.py                    -> token.json (conta principal)
    python auth_google.py token_cidade.json  -> token para a 2a conta

Escopo: gmail.readonly. Se o arquivo de token indicado já existir, apenas
valida (com refresh silencioso se preciso) e sai. Nunca imprime o token.
"""

from __future__ import annotations

import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

PASTA = Path(__file__).resolve().parent
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
SECRETS = PASTA / "credentials.json"


def main() -> int:
    token_path = PASTA / (sys.argv[1] if len(sys.argv) > 1 else "token.json")
    conta = token_path.stem
    creds = None

    if token_path.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
        except Exception:
            print(f"[{conta}] token invalido — refazendo autorizacao")
            creds = None

    if creds and creds.valid:
        print(f"[{conta}] token valido — nada a fazer")
        print("ok")
        return 0

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception:
            print(f"[{conta}] refresh falhou — refazendo autorizacao")
            creds = None
        else:
            token_path.write_text(creds.to_json(), encoding="utf-8")
            print(f"[{conta}] token renovado")
            print("ok")
            return 0

    if not SECRETS.exists():
        print("credentials.json nao encontrado na pasta do projeto.")
        return 1

    print(f"[{conta}] abrindo navegador para autorizacao... "
          f"USE A CONTA CERTA nessa janela do Google!")
    flow = InstalledAppFlow.from_client_secrets_file(str(SECRETS), SCOPES)
    creds = flow.run_local_server(port=0)

    # guarda a identidade p/ conferencia posterior (sem expor token)
    try:
        from googleapiclient.discovery import build
        svc = build("gmail", "v1", credentials=creds)
        email = svc.users().getProfile(userId="me").execute().get("emailAddress")
        print(f"[{conta}] autorizada a caixa: {email}")
    except Exception as exc:
        print(f"[{conta}] (nao consegui conferir o email agora: {type(exc).__name__})")

    token_path.write_text(creds.to_json(), encoding="utf-8")
    print(f"[{conta}] token salvo em {token_path.name}")
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
