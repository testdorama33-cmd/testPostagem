"""
usernames.py — Gerador de usernames a partir do nome real da persona.

Estrategia: variacoes deterministas ordenadas por "forca" (mais naturais
primeiro). Cada chamada a gerar(nome, indice) devolve o candidato da vez;
a automacao testa ate o Instagram aceitar. Dedup interno por sessao.
"""

from __future__ import annotations

import random
import unicodedata

MAXLEN = 30  # limite duro do IG


def _norma(txt: str) -> str:
    txt = unicodedata.normalize("NFKD", txt)
    return "".join(c for c in txt if not unicodedata.combining(c)).lower()


def _partes(nome_completo: str) -> tuple[str, str]:
    p = [x for x in _norma(nome_completo).split() if x]
    if not p:
        return "", ""
    primeiro = p[0]
    ultimo = p[-1] if len(p) > 1 else ""
    return primeiro, ultimo


_VARIANTES_PRIMEIRO = {
    "sarah": ["sarah", "saraah", "sarahh", "sarra", "sarh"],
    "jacqueline": ["jaqueline", "jack", "jackie", "jacque", "jaque"],
    "yasmin": ["yasmin", "yasmim", "yas", "yasi", "yah"],
}
_VARIANTES_PADRAO = "{}"


def _varia_primeiro(primeiro: str, indice: int) -> str:
    tabela = _VARIANTES_PRIMEIRO.get(primeiro)
    if tabela and indice < len(tabela):
        return tabela[indice]
    doplado = primeiro + primeiro[-1]  # sarah -> sarahh
    if indice % 3 == 1:
        return doplado
    return primeiro


def _com_digitos(base: str, indice: int, extra: str = "") -> str:
    """Sufixos variados: 11_, 001_, 2026, _22, 5, 137 ... (sempre com digito).

    `extra` (ex.: serial do device) torna o sufixo unico por device, evitando
    colisao de username quando 2+ instancias criam a mesma persona ao mesmo tempo.
    """
    import random as _r
    r = _r.Random(f"{base}|{indice}|{extra}")
    sufixos = [f"{r.randint(11, 99)}_", f"0{r.randint(10, 99)}_",
               str(r.randint(1980, 2026)), f"_{r.randint(11, 99)}",
               f"{r.randint(1, 9)}", f"{r.randint(100, 999)}", f"{r.randint(10, 99)}"]
    return base + sufixos[indice % len(sufixos)]


def gerar(nome_completo: str, indice: int = 0, semente: str | None = None) -> str:
    """Candidato #indice: base do nome + sufixo numerico/simbolo.

    Ex. ('Sarah Medeiros'): sarah.medeiros11_ / sarahmedeiros001_ /
    saraah.medeiros2026 / sarah.medeiros_22 ...
    """
    rng = random.Random(semente or f"{nome_completo}|{indice}")
    primeiro, ultimo = _partes(nome_completo)
    if not primeiro:
        return ""

    p = _varia_primeiro(primeiro, indice)
    formas = ([f"{p}.{ultimo}", f"{p}{ultimo}", f"{p}_{ultimo}",
               f"{p[:1]}.{ultimo}", f"{p}.{ultimo[:5]}"] if ultimo else [p])
    base = formas[indice % len(formas)]

    cand = _com_digitos(base, indice, semente or "")
    cand = "".join(ch for ch in cand if ch.isalnum() or ch in "._")
    if len(cand) > MAXLEN:
        cand = cand[:MAXLEN].rstrip("._")
    return cand


class Tentativas:
    """Estado persistente: quais candidatos foram queimados por nome."""

    def __init__(self, caminho_arquivo):
        import json
        from pathlib import Path
        self.p = Path(caminho_arquivo)
        self.usados: dict[str, int] = {}
        if self.p.exists():
            try:
                self.usados = json.loads(self.p.read_text(encoding="utf-8"))
            except Exception:
                self.usados = {}

    def proximo_indice(self, nome_completo: str) -> int:
        return self.usados.get(_norma(nome_completo), 0)

    def marcar_queimado(self, nome_completo: str, indice: int):
        import json
        self.usados[_norma(nome_completo)] = indice + 1
        self.p.write_text(json.dumps(self.usados, ensure_ascii=False, indent=1),
                          encoding="utf-8")
