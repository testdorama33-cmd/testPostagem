"""midias.py — Guarda foto de perfil e foto de CTA de cada modelo.

Um diretório por persona em `midias/<slug>/`, arquivo fixo por tipo
(`<slug>_perfil.<ext>` / `<slug>_cta.<ext>`). Gravar de novo substitui.

Tipos aceitos: jpg, jpeg, png, webp. Limite: 8 MB.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent / "midias"
EXT_OK = {"jpg", "jpeg", "png", "webp"}
LIMITE = 8 * 1024 * 1024
TIPOS = {"perfil", "cta"}


def slug_persona(nome: str) -> str:
    return re.sub(r"[^\w\-]+", "_", (nome or "").strip()).strip("_")


def _pastas(nome: str, tipo: str) -> tuple[Path, str]:
    if tipo not in TIPOS:
        raise ValueError(f"tipo invalido: {tipo!r} (use 'perfil' ou 'cta')")
    slug = slug_persona(nome)
    if not slug:
        raise ValueError("nome da persona vazio")
    return RAIZ / slug, slug


def salvar_midia(nome: str, tipo: str, nome_arquivo: str, dados: bytes) -> str:
    """Grava o arquivo e devolve o caminho absoluto. Levanta ValueError se invalido."""
    pasta, slug = _pastas(nome, tipo)
    ext = (Path(nome_arquivo or "").suffix or "").lstrip(".").lower()
    if ext not in EXT_OK:
        raise ValueError(f"extensao invalida: .{ext} (use jpg, jpeg, png ou webp)")
    if not dados:
        raise ValueError("arquivo vazio")
    if len(dados) > LIMITE:
        raise ValueError(f"arquivo maior que 8 MB ({len(dados)} bytes)")

    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{slug}_{tipo}.{ext}"
    # remove versoes anteriores com outra extensao
    for antigo in pasta.glob(f"{slug}_{tipo}.*"):
        if antigo != destino:
            try:
                antigo.unlink()
            except OSError:
                pass
    destino.write_bytes(dados)
    return str(destino.resolve())


def caminho_midia(nome: str, tipo: str) -> str | None:
    """Caminho do arquivo existente para (persona, tipo), ou None."""
    pasta, slug = _pastas(nome, tipo)
    for arquivo in sorted(pasta.glob(f"{slug}_{tipo}.*")):
        if arquivo.suffix.lstrip(".").lower() in EXT_OK:
            return str(arquivo.resolve())
    return None


def remover_midia(nome: str, tipo: str) -> bool:
    caminho = caminho_midia(nome, tipo)
    if not caminho:
        return False
    Path(caminho).unlink(missing_ok=True)
    return True
