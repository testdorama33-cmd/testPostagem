"""
uidump.py — Parser da hierarquia de UI (XML do uiautomator) e utilidades de clique.

Funções:
- carregar(xml_path)                 -> árvore lxml (tolerante a XML malformado, recover=True)
- carregar_conteudo(xml_str)         -> idem, a partir de string (saída de dump_hierarchy())
- achar(arvore, resource_id=None, texto=None, contains=False) -> nó ou None
- bounds(no)                         -> (x, y) centro do nó
- clicar(d, no)                      -> d.click no centro
- todos(arvore, resource_id=None)    -> lista de nós visíveis (útil p/ listas)

Nenhuma coordenada fixa neste módulo: tudo deriva do atributo bounds do nó.
Prioriza resource-id; se não achar e texto tiver sido dado, cai para
text/content-desc.
"""

from __future__ import annotations

import re

from lxml import etree

_RE_BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")


def _parser() -> etree.XMLParser:
    return etree.XMLParser(recover=True, huge_tree=True)


def carregar(xml_path):
    """Abre o XML do dump tolerando malformação."""
    return etree.parse(str(xml_path), _parser())


def carregar_conteudo(xml_str: str):
    """Parse de hierarquia recebida como string (retorna Element raiz)."""
    return etree.fromstring(xml_str.encode("utf-8"), _parser())


def _raiz(arvore):
    """Aceita ElementTree OU Element."""
    return arvore.getroot() if hasattr(arvore, "getroot") else arvore


def _bbox(no):
    m = _RE_BOUNDS.match(no.attrib.get("bounds", "") or "")
    if not m:
        return None
    x1, y1, x2, y2 = (int(g) for g in m.groups())
    return x1, y1, x2, y2


def _visivel(no) -> bool:
    caixa = _bbox(no)
    if caixa is None:
        return False
    x1, y1, x2, y2 = caixa
    return x2 > x1 and y2 > y1


def bounds(no):
    """Centro (x, y) do nó — ÚNICO lugar do projeto com aritmética de coordenada."""
    caixa = _bbox(no)
    if caixa is None:
        raise ValueError(f"nó sem bounds válido: {dict(no.attrib)}")
    x1, y1, x2, y2 = caixa
    return (x1 + x2) // 2, (y1 + y2) // 2


def clicar(d, no):
    """Clica no centro do nó via uiautomator2."""
    x, y = bounds(no)
    d.click(x, y)


def achar(arvore, resource_id=None, texto=None, contains=False):
    """
    Prioriza resource-id; se não achar (e texto dado), procura por
    text e depois content-desc. contains=True usa substring, e a
    comparação é sempre case-insensitive. Só retorna nós visíveis.
    """
    raiz = _raiz(arvore)
    if raiz is None:
        return None
    nos = list(raiz.iter())

    if resource_id:
        for no in nos:
            if (no.attrib.get("resource-id") or "") == resource_id and _visivel(no):
                return no
        if contains:
            alvo = resource_id.lower()
            for no in nos:
                rid = (no.attrib.get("resource-id") or "").lower()
                if alvo in rid and _visivel(no):
                    return no

    if texto:
        alvo = texto.lower()
        for attr in ("text", "content-desc"):
            for no in nos:
                val = (no.attrib.get(attr) or "").strip()
                if not val:
                    continue
                casa = (alvo in val.lower()) if contains else (val.lower() == alvo)
                if casa and _visivel(no):
                    return no
    return None


def todos(arvore, resource_id=None):
    """Todos os nós visíveis com esse resource-id (ou todos os visíveis se None)."""
    raiz = _raiz(arvore)
    if raiz is None:
        return []
    saida = []
    for no in raiz.iter():
        rid = no.attrib.get("resource-id") or ""
        casa = (rid == resource_id) if resource_id else True
        if casa and _visivel(no):
            saida.append(no)
    return saida
