def _rodar_roda(d, instancia, alvo, lista, lg):
    """Gira a roda (NumberPicker) de 1 linha por vez ate o item central ser `alvo`.

    Direcao comprovada no aparelho: arrastar de baixo para cima AUMENTA o valor,
    arrastar de cima para baixo DIMINUI. Passo curto = 1 item (sem inercia).
    """
    pick = d(className="android.widget.NumberPicker", instance=instancia)
    try:
        if not pick.exists:
            return False
        b = pick.info.get("bounds") or {}
    except Exception:
        return False
    if not b:
        return False
    altura = b["bottom"] - b["top"]
    passo = max(50, int(altura * 0.18))
    cx = (b["left"] + b["right"]) // 2
    meio = (b["top"] + b["bottom"]) // 2

    def arrasta(inicio, fim):
        for _ in range(3):
            try:
                d.swipe(cx, inicio, cx, fim, 0.16)
                return True
            except Exception:
                time.sleep(0.4)
        return False

    for _ in range(60):
        xml = dump_xml(d)
        atual = _valor_no_centro(xml, b) if xml else None
        if atual == alvo:
            return True
        if atual not in lista:
            arrasta(meio + passo, meio - passo)     # aumenta (fallback)
            time.sleep(0.3)
            continue
        delta = lista.index(alvo) - lista.index(atual)
        if delta == 0:
            return True
        if delta > 0:
            arrasta(meio + passo, meio - passo)     # aumenta
        else:
            arrasta(meio - passo, meio + passo)     # diminui
        time.sleep(0.3)
    xml = dump_xml(d)
    ok = (_valor_no_centro(xml, b) if xml else None) == alvo
    lg.info(f"roda[{instancia}] -> {alvo}: {'ok' if ok else 'nao confirmado'}")
    return ok
