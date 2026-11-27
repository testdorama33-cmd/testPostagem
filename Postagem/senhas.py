"""
senhas.py — Gerador de senhas aleatórias ancoradas no nome da persona.

Formato: memorável p/ humano, forte p/ Instagram:
  <Fragmento-do-nome><.Cap>-<Numero><.Simbolo>  ex.: "Sarh.Medei-731#zx"
Nunca repete a mesma (nome, senha) par: leva contador em senhas_usadas.json.
"""

from __future__ import annotations

import json
import random
import unicodedata
from pathlib import Path

CAMINHO_USADAS = Path(__file__).resolve().parent / "senhas_usadas.json"
SIMBOLOS = "!#$%&*@"


def _norma(txt: str) -> str:
    txt = unicodedata.normalize("NFKD", txt)
    return "".join(c for c in txt if not unicodedata.combining(c))


def gerar(nome_completo: str, tamanho_fragmento: int = 4) -> str:
    p = [_norma(x) for x in nome_completo.split() if x]
    if not p:
        base = "User"
    else:
        primeiro = p[0][:tamanho_fragmento].capitalize()
        ultimo = (p[-1][:5].capitalize() if len(p) > 1 else "")
        base = f"{primeiro}.{ultimo}" if ultimo else primeiro
        base = base.rstrip(".")
    rng = random.SystemRandom()
    usadas = _carregar()
    for _ in range(30):
        senha = (
            f"{base}{rng.choice('-_')}"
            f"{rng.randint(100, 999)}"
            f"{rng.choice(SIMBOLOS)}"
            f"{''.join(rng.choice('abcdefghijkmnopqrstuvwxyz') for _ in range(2))}"
        )
        if senha not in usadas:
            _salvar(usadas | {senha})
            return senha
    return f"{base}{rng.randint(10000, 99999)}{rng.choice(SIMBOLOS)}"


def _carregar() -> set:
    if CAMINHO_USADAS.exists():
        try:
            return set(json.loads(CAMINHO_USADAS.read_text(encoding="utf-8")))
        except Exception:
            pass
    return set()


def _salvar(d: set):
    CAMINHO_USADAS.write_text(json.dumps(sorted(d), ensure_ascii=False), encoding="utf-8")
