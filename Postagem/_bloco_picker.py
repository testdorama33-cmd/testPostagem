def _nos_no_xml(xml):
    """(texto, bounds dict) de todo node com texto dentro do dump."""
    saida = []
    for m in re.finditer(r"<node[^>]*/?>", xml):
        f = m.group(0)
        mt = re.search(r'text="([^"]*)"', f)
        mb = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', f)
        if not mt or not mb or not mt.group(1).strip():
            continue
        l, t, r, b = map(int, mb.groups())
        saida.append((mt.group(1), {"left": l, "top": t, "right": r, "bottom": b}))
    return saida


def _valor_no_centro(xml, b):
    """Texto do item que esta na faixa central da roda (bounds b)."""
    meio = (b["top"] + b["bottom"]) // 2
    melhor, dist = None, 10 ** 9
    for tx, nb in _nos_no_xml(xml):
        cx = (nb["left"] + nb["right"]) // 2
        cy = (nb["top"] + nb["bottom"]) // 2
        if not (b["left"] <= cx <= b["right"]):
            continue
        dt = abs(cy - meio)
        if dt < dist:
            melhor, dist = tx, dt
    # so aceita se estiver perto do meio (item selecionado)
    if melhor is not None and dist <= max(40, (b["bottom"] - b["top"]) // 4):
        return melhor
    return None


def _rodar_roda(d, instancia, alvo, lista, lg):
    """Gira a roda (NumberPicker) ate o item central ser `alvo`."""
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
    for _ in range(8):
        xml = dump_xml(d)
        atual = _valor_no_centro(xml, b) if xml else None
        if atual == alvo:
            return True
        if atual not in lista:
            # sem leitura confiavel: 1 swipe pra baixo e tenta de novo
            d.swipe(cx, meio + passo // 2, cx, meio - passo // 2, 0.15)
            time.sleep(0.35)
            continue
        delta = lista.index(alvo) - lista.index(atual)
        if delta == 0:
            return True
        if abs(delta) > 4:
            # salto grande: fling dentro da roda
            if delta > 0:
                d.swipe(cx, b["top"] + passo, cx, b["bottom"] - passo, 0.06)
            else:
                d.swipe(cx, b["bottom"] - passo, cx, b["top"] + passo, 0.06)
            time.sleep(0.6)
            continue
        # ajuste fino: 1 linha por swipe
        for _ in range(min(abs(delta), 4)):
            if delta > 0:
                d.swipe(cx, meio + passo, cx, meio - passo, 0.12)
            else:
                d.swipe(cx, meio - passo, cx, meio + passo, 0.12)
            time.sleep(0.25)
    xml = dump_xml(d)
    ok = (_valor_no_centro(xml, b) if xml else None) == alvo
    lg.info(f"roda[{instancia}] -> {alvo}: {'ok' if ok else 'nao confirmado'}")
    return ok


def definir_data_picker(d, dd, mm, aaaa, lg):
    """Dialog nativo com 3 NumberPickers (dia/mes/ano). Gira cada roda e confirma."""
    dia_alvo = str(int(dd))
    mes_alvo = MES_ABREV[int(mm) - 1]
    ano_alvo = str(int(aaaa))

    aberto = False
    for _ in range(20):
        if d(className="android.widget.NumberPicker").count >= 2:
            aberto = True
            break
        time.sleep(0.5)
    if not aberto:
        raise RuntimeError("datepicker nao abriu (nenhum NumberPicker)")
    lg.info("datepicker aberto; ajustando dia/mes/ano")

    lista_ano = [str(a) for a in range(1900, 2031)]
    alvos = ((0, dia_alvo, [str(i) for i in range(1, 32)]),
             (1, mes_alvo, MES_ABREV),
             (2, ano_alvo, lista_ano))
    for instancia, alvo, lista in alvos:
        if not _rodar_roda(d, instancia, alvo, lista, lg):
            lg.warning(f"roda {instancia}: nao cheguei em {alvo}")

    # material datepicker: as vezes exige re-tap no titulo p/ aplicar a roda
    for texto in ("OK", "CONFIRMAR"):
        if d(text=texto).exists:
            d(text=texto).click()
            lg.info(f"picker confirmado ({texto})")
            return
        if d(description=texto).exists:
            d(description=texto).click()
            lg.info(f"picker confirmado (desc {texto})")
            return
    d.press("back")  # layouts que confirmam ao fechar
    lg.info("picker confirmado (back)")
