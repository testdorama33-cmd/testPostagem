    # [0] retomada inteligente: se a tela ja esta alem do email, nao refaz
    # login/email/codigo (evita queimar codigo e cair no "tentando entrar?")
    idx = None
    xml0 = dump_xml(d)
    if xml0:
        for i, alvo in enumerate(POS_EMAIL):
            if _tem_ancora(xml0, alvo):
                idx = i
                break

    if idx is not None and idx >= 1:
        rotulo = {1: "senha", 2: "data de nascimento", 3: "nome completo",
                  4: "nome de usuario", 5: "termos"}.get(idx, str(idx))
        lg.info(f"retomada direta: tela ja em '{rotulo}' (pula login/email/codigo)")
        etapa(f"retomada: tela ja em '{rotulo}' — seguindo daqui")
    else:
        idx = None
        # [1] login — tolerante a ja estar adiante (retomada pos-falha)
        try:
            esperar(ANC_LOGIN, 14)
        except RuntimeError:
            etapa("login ausente — retomando do estado atual")
        try:
            clicar_desc(d, "Criar nova conta")
            lg.info("login -> Cadastro")
        except Exception:
            pass
        etapa("tela: Criar nova conta ok")

        # [2] escolha metodo: se cair na tela telefone, manda pra email
        try:
            esperar(ANC_ESCOLHA_EMAIL + ANC_EMAIL, 25)
        except RuntimeError:
            pass
        xml = dump_xml(d)
        if _tem_ancora(xml, ANC_ESCOLHA_EMAIL):
            clicar_desc(d, "Cadastrar-se com o email")
            lg.info("metodo: email")
        esperar(ANC_EMAIL, 30)

        # [3] email — saneia alias (IG rejeita '.'/'_' dentro do +tag)
        m_alias = re.match(r"^([^+@]+)\+([^@]+)@(.+)$", email)
        if m_alias:
            tag_limpo = re.sub(r"[^a-z0-9]", "", m_alias.group(2).lower())
            email_sanitizado = f"{m_alias.group(1)}+{tag_limpo}@{m_alias.group(3)}"
            if email_sanitizado != email:
                lg.info(f"alias saneado: {email} -> {email_sanitizado}")
                etapa(f"alias ajustado: +{tag_limpo}")
                email = email_sanitizado
        for tent_email in range(3):
            preencher_campo(d, "email", email, lg)
            clicar_desc(d, "Avançar")
            time.sleep(1.2)
            xml_v = dump_xml(d)
            if xml_v and "inválida" in xml_v.lower():
                lg.warning("IG disse email invalido; reaguardando campo p/ redigitar")
                time.sleep(2)
                continue
            break
        lg.info(f"email enviado: {email}")
        etapa(f"email enviado: {email}")

        # [3.5] dialogo 'Voce esta tentando entrar?' — sempre seguir criando
        xml_dlg = dump_xml(d)
        if xml_dlg and ("continuar a criar conta" in xml_dlg.lower()
                        or "ajude-me a entrar" in xml_dlg.lower()):
            clicar_desc(d, "Continuar a criar conta")
            lg.info("dialogo 'tentando entrar' -> Continuar a criar conta")
            etapa("dialogo email existente -> continuar criando")

        # [3.6] rate-limit do IG ('Aguarde alguns minutos antes de tentar novamente')
        xml_rl = dump_xml(d)
        if xml_rl and ("aguarde alguns minutos" in xml_rl.lower()
                       or "tente novamente" in xml_rl.lower()):
            etapa("rate-limit do IG atingido neste email/device — aguarde uns minutos", "erro")
            lg.warning("rate-limit IG detectado na tela de email")
            raise RuntimeError("rate_limit_ig: aguarde alguns minutos")

        # [4] codigo — tolerante: pode ja ter passado (retomada)
        idx, _ = esperar_varias(POS_EMAIL, 60)
        if idx > 0:
            lg.info(f"retomada: estagio pos-email #{idx}")
            etapa(f"retomada em estagio {idx}")
        else:
            import mailbox
            tag = ""
            m = re.match(r"^[^+]+\+([^@]+)@", email)
            if m:
                tag = m.group(1)
            codigo = mailbox.esperar_codigo(email, timeout=180, intervalo=5)
            lg.info(f"codigo recebido: {codigo} (tag={tag})")
            etapa(f"codigo recebido do Gmail: {codigo}")
            preencher_campo(d, "", codigo, lg)   # unico EditText da tela
            clicar_desc(d, "Avançar")
            lg.info("codigo submetido")
            idx, _ = esperar_varias(POS_EMAIL[1:], 90)  # proxima tela pos-codigo
            idx += 1  # reindexa contra POS_EMAIL
