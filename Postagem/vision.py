"""
vision.py — Olhos de IA para o bot: screenshot da instância -> Venice API (vision)
-> coordenada (x,y) do elemento descrito -> clique.

Fluxo:
  1. adb -s <serial> exec-out screencap -p  (PNG em memória)
  2. pergunta ao modelo de visão: 'onde está X? responda JSON {x, y, confidence}'
  3. parse tolerante -> d.click(x, y)

Fallbacks embutidos: se a IA falhar/timeout, quem chama usa o método estrutural.
Chave/config em venice_key.json (nunca impressa). Modelo de visão auto-escolhido
na 1a chamada consultando GET /models (procura suporte a imagens).
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import time
from pathlib import Path

import requests

PASTA = Path(__file__).resolve().parent
CFG_PATH = PASTA / "venice_key.json"
ADB_EXE = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"

_sessao = requests.Session()
_cfg_cache: dict | None = None
_modelo_visao_cache: str | None = None


def _cfg(recarregar: bool = False) -> dict:
    global _cfg_cache
    if _cfg_cache is None or recarregar:
        _cfg_cache = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    return _cfg_cache


def _api_key() -> str:
    k = _cfg().get("api_key") or ""
    if not k:
        raise RuntimeError("venice_key.json sem api_key")
    return k


PROMPT_CLIQUE = (
    "Voce ve um PRINT DE CELULAR ANDROID. Tarefa: informe o ponto central em PIXELS "
    "do elemento descrito, para um robo clicar nele.\n"
    "Elemento procurado: \"{alvo}\"\n"
    "Responda SOMENTE um JSON valido, sem texto fora dele:\n"
    '{{"x": <int central>, "y": <int central>, "confidence": <0..1>, "visto": true/false}}\n'
    "Se o elemento NAO estiver visivel, responda {{\"visto\": false, \"confidence\": 0}} "
    "e x/y iguais a 0. Nao invente coordenadas fora da resolucao da imagem "
    "({largura}x{altura})."
)


def screencap_png(serial: str) -> bytes:
    """Captura a tela da instancia via adb (binario PNG)."""
    r = subprocess.run(
        [ADB_EXE, "-s", serial, "exec-out", "screencap", "-p"],
        capture_output=True, timeout=45)
    if r.returncode != 0 or not r.stdout.startswith(b"\x89PNG"):
        raise RuntimeError(f"screencap falhou: {(r.stderr or b'')!r:.120}")
    return r.stdout


def _png_dimensoes(png: bytes) -> tuple[int, int]:
    # IHDR: bytes 16..24 = largura, altura (big endian)
    import struct
    w, h = struct.unpack(">II", png[16:24])
    return w, h


def _modelo_visao() -> str:
    """Define o modelo de visao 1x: consulta /models e procura 'vision'/multimodal."""
    global _modelo_visao_cache
    if _modelo_visao_cache:
        return _modelo_visao_cache
    cfg = _cfg()
    if cfg.get("modelo_visao"):
        _modelo_visao_cache = cfg["modelo_visao"]
        return _modelo_visao_cache
    try:
        r = _sessao.get(
            f"{_cfg()['base_url']}/models",
            headers={"Authorization": f"Bearer {_api_key()}"}, timeout=30)
        modelos = r.json().get("data", [])
    except Exception:
        modelos = []
    escolha = None
    for m in modelos:
        mid = (m.get("id") or "").lower()
        caps = json.dumps(m.get("capability", {}) or {}, silent_error := None) if False else json.dumps(m.get("capability", {}))
        if "vl" in mid or "vision" in mid or '"vision": true' in caps:
            escolha = m.get("id")
            break
    if not escolha and modelos:
        # procure qualquer multimodal conhecido; senao primeiro disponivel
        preferidos = ("qwen", "pixtral", "llama-3.2-90b-vision", "molmo")
        for pref in preferidos:
            for m in modelos:
                if pref in (m.get("id") or "").lower():
                    escolha = m.get("id")
                    break
            if escolha:
                break
    if not escolha:
        raise RuntimeError("nenhum modelo de visao na Venice API")
    _modelo_visao_cache = escolha
    return escolha


def perguntar_visao(png_bytes: bytes, pergunta: str, max_tokens: int = 200) -> str:
    """Envia imagem (base64 data-url) + pergunta ao endpoint chat/completions."""
    cfg = _cfg()
    b64 = base64.b64encode(png_bytes).decode("ascii")
    payload = {
        "model": _modelo_visao(),
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": pergunta},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }],
        "max_tokens": max_tokens,
        "temperature": 0.0,
    }
    r = _sessao.post(
        f"{cfg['base_url']}/chat/completions",
        headers={"Authorization": f"Bearer {_api_key()}",
                 "Content-Type": "application/json"},
        json=payload, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"Venice {r.status_code}: {r.text[:200]}")
    return r.json()["choices"][0]["message"]["content"]


def achar_por_ia(serial: str, descricao: str) -> tuple[int, int] | None:
    """Devolve (x, y) do elemento via IA da tela, ou None se nao visto/erro."""
    try:
        png = screencap_png(serial)
        w, h = _png_dimensoes(png)
        pergunta = PROMPT_CLIQUE.format(alvo=descricao, largura=w, altura=h)
        texto = perguntar_visao(png, pergunta)
        m = re.search(r"\{[^{}]*\}", texto, re.S)
        if not m:
            return None
        dados = json.loads(m.group(0))
        if not dados.get("visto"):
            return None
        x, y = int(dados.get("x", 0)), int(dados.get("y", 0))
        conf = float(dados.get("confidence", 0))
        if 0 <= x <= w and 0 <= y <= h and conf >= 0.35:
            return (x, y)
    except Exception:
        return None
    return None


def clicar_por_ia(d, serial: str, descricao: str) -> bool:
    """Clica no elemento descrito usando visao IA. True se clicou."""
    xy = achar_por_ia(serial, descricao)
    if xy is None:
        return False
    d.click(*xy)
    return True
