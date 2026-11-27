def _rodar_roda(d, instancia, alvo, lista, lg):
    """Gira a roda (NumberPicker) ate o item central ser `alvo`.

    Direcao comprovada no aparelho: arrastar de baixo para cima AUMENTA o valor
    (tipo rolar uma lista), arrastar de cima para baixo DIMINUI.
    """
    pick = d(className="android.widget.NumberPicker", instance=instancia)
    if not pick.exists:
        return False
    b = pick.info.get("bounds") or {}
    if not b:
        return False
    altura = b["bottom"] - b["top"]
    passo = max(30, int(altura * 0.16))
    cx = (b["left"] + b["right"]) // 2
    meio = (b["top"] + b["bottom"]) // 2

    def sobe(inicio, fim, dur):
        d.swipe(cx, inicio, cx, fim, dur)      # aumenta

    def desce(inicio, fim, dur):
        d.swipe(cx, fim, cx, inicio, dur)      # diminui

    for volta in range(10):
        xml = dump_xml(d)
        atual = _valor_no_centro(xml, b) if xml else None
        if atual == alvo:
            return True
        if atual not in lista:
            sobe(meio + passo // 2, meio - passo // 2, 0.2)
            time.sleep(0.4)
            continue
        delta = lista.index(alvo) - lista.index(atual)
        if delta == 0:
            return True
        if abs(delta) > 4:
            if delta > 0:
                sobe(b["bottom"] - passo, b["top"] + passo, 0.07)
            else:
                desce(b["top"] + passo, b["bottom"] - passo, 0.07)
            time.sleep(0.7)
            continue
        for _ in range(min(abs(delta), 4)):
            if delta > 0:
                sobe(meio + passo, meio - passo, 0.15)
            else:
                desce(meio - passo, meio + passo, 0.15)
            time.sleep(0.3)
        lg.info(f"roda[{instancia}]: ajuste fino {atual} -> {alvo}")
    xml = dump_xml(d)
    ok = (_valor_no_centro(xml, b) if xml else None) == alvo
    lg.info(f"roda[{instancia}] -> {alvo}: {'ok' if ok else 'nao confirmado'}")
    return ok
