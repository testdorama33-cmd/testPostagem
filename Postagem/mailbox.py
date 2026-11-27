"""
mailbox.py — Email com alias (+tag) e extração do código de 6 dígitos do Instagram.

Config: config.json na mesma pasta, com {"gmail_user": "seu.user@gmail.com"}.
Auth:   token.json gerado por auth_google.py (escopo gmail.readonly).

Funções:
- ler_config()               -> dict do config.json
- gerar_email(tag)           -> "{prefixo}+{tag}@gmail.com"
- credenciais()              -> Credentials; renova via refresh token se expirado e regrava token.json
- esperar_codigo(dest, timeout, intervalo) -> código de 6 dígitos (primeiro \\b\\d{6}\\b no corpo)

Erros de API são tratados com try/except e 1 retry. O conteúdo do token nunca
é impresso (nem logs, nem exceções propagam o payload do token).

Dependência: pip install google-api-python-client google-auth-oauthlib
"""

from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

PASTA = Path(__file__).resolve().parent
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
CONFIG_PATH = PASTA / "config.json"
TOKEN_PATH = PASTA / "token.json"


def _token_path_para_destino(dest: str) -> Path:
    """Mapeia o destinatario (alias +tag) para o token da caixa certa.

    config.json opcional:
      "tokens": {"carretafuracao994": "token.json",
                 "cidadeevoluidarp2020": "token_cidade.json"}
    Sem mapa (ou sem match), usa token.json padrao.
    """
    try:
        cfg = ler_config()
    except MailboxError:
        return TOKEN_PATH
    for prefixo, arquivo in (cfg.get("tokens") or {}).items():
        if str(prefixo).lower() in str(dest).lower():
            p = PASTA / str(arquivo)
            if p.exists():
                return p
    return TOKEN_PATH


class MailboxError(RuntimeError):
    pass


SERVICO_LOCAL = None  # serviço Gmail ativo (setado em esperar_codigo; p/ attachments)


# --------------------------------------------------------------------------- #
# Config                                                                      #
# --------------------------------------------------------------------------- #

def ler_config() -> dict:
    if not CONFIG_PATH.exists():
        raise MailboxError(
            f"config.json nao encontrado em {PASTA}. "
            'Crie com conteudo: {"gmail_user": "seu.user@gmail.com"}'
        )
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise MailboxError(f"config.json ilegivel: {type(exc).__name__}") from exc
    if not isinstance(cfg, dict) or not cfg.get("gmail_user"):
        raise MailboxError('config.json sem "gmail_user"')
    return cfg


def _prefixo(cfg: Optional[dict] = None) -> str:
    cfg = cfg or ler_config()
    override = cfg.get("prefixo")  # opcional: prefixo explicito no config
    if override:
        return str(override).strip()
    usuario = str(cfg["gmail_user"])
    return usuario.split("@")[0]


def gerar_email(tag) -> str:
    """'{prefixo}+{tag}@gmail.com' — alias infinito na mesma caixa."""
    return f"{_prefixo()}+{tag}@gmail.com"


# --------------------------------------------------------------------------- #
# Credenciais                                                                 #
# --------------------------------------------------------------------------- #

def credenciais(token_path=None) -> Credentials:
    """Carrega o token; renova via refresh_token se expirado e regrava o arquivo."""
    token_path = token_path or TOKEN_PATH
    if not token_path.exists():
        raise MailboxError(
            "token.json nao encontrado — rode python auth_google.py uma vez."
        )
    try:
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    except Exception as exc:
        # mensagem curta de propósito: não vazar conteúdo do token
        raise MailboxError(f"token.json invalido ({type(exc).__name__}) — refaça auth_google.py") from exc

    if creds.valid:
        return creds

    if not creds.refresh_token:
        raise MailboxError("token sem refresh_token — rode python auth_google.py de novo.")

    try:
        creds.refresh(Request())
    except Exception as exc:
        raise MailboxError(f"refresh falhou ({type(exc).__name__}) — refaça auth_google.py") from exc

    try:
        token_path.write_text(creds.to_json(), encoding="utf-8")
    except OSError as exc:
        raise MailboxError(f"nao consegui regravar o token: {type(exc).__name__}") from exc
    return creds


# --------------------------------------------------------------------------- #
# Gmail                                                                       #
# --------------------------------------------------------------------------- #

def _servico(token_path=None):
    return build("gmail", "v1", credentials=credenciais(token_path))


def _chamada_com_retry(fn, *args, **kwargs):
    """Executa chamada de API; em erro, espera 2s e tenta UMA vez mais."""
    try:
        return fn(*args, **kwargs).execute()
    except Exception:
        time.sleep(2)
        try:
            return fn(*args, **kwargs).execute()
        except Exception as exc:
            raise MailboxError(f"API falhou apos retry: {type(exc).__name__}") from exc


def _decodificar_base64url(dados: str) -> str:
    try:
        pad = "=" * (-len(dados) % 4)
        return base64.urlsafe_b64decode(dados + pad).decode("utf-8", errors="replace")
    except Exception:
        return ""


def _extrair_corpo(payload: dict) -> str:
    """Coleta text/plain e text/html (a plain vem primeiro) de forma recursiva."""
    pedacos: list[str] = []

    def varre(parte: dict):
        mime = parte.get("mimeType", "")
        corpo = parte.get("body") or {}
        aid = corpo.get("attachmentId")
        if "data" in corpo and corpo["data"]:
            if mime.startswith("text/plain"):
                pedacos.insert(0, _decodificar_base64url(corpo["data"]))
            elif mime.startswith("text/html"):
                pedacos.append(_decodificar_base64url(corpo["data"]))
        elif aid:
            # Corpos grandes vêm como anexo: baixar à parte
            try:
                att = _chamada_com_retry(
                    SERVICO_LOCAL.users().messages().attachments().get,
                    userId="me", id=aid,
                )
                dados = (att.get("data") or "")
                if mime.startswith("text/plain"):
                    pedacos.insert(0, _decodificar_base64url(dados))
                elif mime.startswith("text/html"):
                    pedacos.append(_decodificar_base64url(dados))
            except MailboxError:
                pass
        for filho in parte.get("parts") or []:
            varre(filho)

    varre(payload)
    # fallback: corpo simples no próprio payload
    if not pedacos and payload.get("body", {}).get("data"):
        pedacos.append(_decodificar_base64url(payload["body"]["data"]))
    return "\n".join(pedacos)


def _procurar_codigo(msg: dict) -> Optional[str]:
    corpo = _extrair_corpo(msg.get("payload") or {})
    assunto = ""
    for hdr in msg.get("payload", {}).get("headers") or []:
        if str(hdr.get("name", "")).lower() == "subject":
            assunto = hdr.get("value", "")
            break
    snippet = msg.get("snippet") or ""
    for fonte in (assunto, snippet, corpo):
        m = re.search(r"\b(\d{6})\b", fonte)
        if m:
            return m.group(1)
    return None


def esperar_codigo(destinatario: str, timeout: float = 180, intervalo: float = 5) -> str:
    """
    Espera o email do Instagram chegar em '{prefixo}+{tag}@...' e devolve o código.
    Levanta TimeoutError se estourar.
    """
    global SERVICO_LOCAL
    token_path = _token_path_para_destino(destinatario)
    servico = _servico(token_path)
    SERVICO_LOCAL = servico

    query = f"from:instagram is:unread to:{destinatario}"
    limite = time.time() + timeout

    while time.time() < limite:
        try:
            resposta = _chamada_com_retry(
                servico.users().messages().list, userId="me", q=query
            )
        except MailboxError:
            resposta = {}

        mensagens = resposta.get("messages") or []
        for item in mensagens:
            msg_id = item.get("id")
            if not msg_id:
                continue
            try:
                msg = _chamada_com_retry(
                    servico.users().messages().get, userId="me", id=msg_id, format="full"
                )
            except MailboxError:
                continue
            codigo = _procurar_codigo(msg)
            if codigo:
                try:
                    _chamada_com_retry(
                        servico.users().messages().modify,
                        userId="me", id=msg_id,
                        body={"removeLabelIds": ["UNREAD"]},
                    )
                except MailboxError:
                    pass  # código já temos; marcar como lido é best-effort
                return codigo
        time.sleep(intervalo)

    raise TimeoutError(
        f"código de 6 dígitos não chegou para {destinatario} em {timeout:.0f}s"
    )
