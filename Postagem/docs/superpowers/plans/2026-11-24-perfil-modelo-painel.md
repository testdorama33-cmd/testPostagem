# Perfil de Modelo (foto, bio, CTA) — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cada persona do painel passa a ter foto de perfil, bio, foto de CTA e link de CTA individuais, e um passo por linha de comando aplica isso numa conta do Instagram já criada.

**Architecture:** O painel local ganha os campos por persona e upload de arquivos para `midias/<persona>/`; um novo módulo `perfil_modelo.py` aplica foto/bio pelo fluxo nativo do IG e monta o story de CTA com o link. O mesmo módulo roda pelo `create_account.py` (ao final) e pode ser chamado isolado para uma conta existente.

**Tech Stack:** Python 3.14, `http.server` (já usado), `uiautomator2` só como fallback, controle por `phonegrid.shell` + dump via `exeCommand`, HTML/CSS/JS puro no painel.

**Spec:** este documento (o pedido do usuário está resumido na seção Objetivo e nos critérios de cada tarefa).

## Global Constraints

- Não subir nada pra internet: upload vai para `midias/` local.
- Nomes de arquivo sempre `<persona_slug>_<tipo>.<ext>`, `persona_slug` = `re.sub(r"[^\w\-]+", "_", nome)`.
- Aceitar só `jpg`, `jpeg`, `png`, `webp`; limite de 8 MB por arquivo.
- O `campanha.json` é a fonte única: chaves novas ficam dentro de cada objeto de `personas[]`.
- Todo passo do IG precisa de confirmação por leitura de tela; nunca assumir sucesso por clique dado.
- Datas e senhas continuam variando por conta (ver memória do projeto); o perfil não altera isso.

## Review Focus

1. Upload de extensão maiúscula (`.JPG`) — deve ser aceito e gravado em minúsculo.
2. Payload acima de 8 MB — deve responder 400 e não gravar arquivo parcial.
3. Persona sem foto (só bio) — aplicar bio e não falhar por falta de imagem.
4. CTA sem link preenchido — criar o story sem sticker de link, e não travar.
5. Nome de persona com acento/barra (`Sarah Medeiros/2`) — pasta `midias/` e `contas/` coerentes e sem path quebrado.

---

## Estrutura de arquivos

- Criar: `midias.py` — normaliza o slug da persona, valida e grava uploads em `midias/<slug>/`.
- Modificar: `painel.py` — rota `POST /api/upload` (headers `X-Persona`/`X-Tipo`/`X-Arquivo`, corpo binario).
- Modificar: `painel.html` — secao "Perfis das modelos": bio, titulo e link de CTA, foto de perfil e foto de CTA.
- Criar: `perfil_modelo.py` — aplica foto, bio e story de CTA numa conta.
- Modificar: `create_account.py` — no fim do fluxo, aplica o perfil se ele existir.
- Criar: `tests/test_midias.py`, `tests/test_perfil_modelo.py`, `tests/test_painel_upload.py`.

`perfil_modelo` roda **depois** da conta criada; `create_account` recebe `persona_slug` no JSON para achar os arquivos.

---

### Task 1: Gravar uploads de midia por persona

**Files:**
- Create: `midias.py`
- Test: `tests/test_midias.py`

**Interfaces:**
- Consumes: nada.
- Produces: `slug_persona(nome: str) -> str`; `salvar_midia(nome: str, tipo: str, nome_arquivo: str, dados: bytes) -> str`; `caminho_midia(nome: str, tipo: str) -> str | None`.

- [ ] **Step 1: Write the failing test**

```python
import pytest
import midias

def test_extensao_maiuscula_vira_minuscula(tmp_path, monkeypatch):
    monkeypatch.setattr(midias, "RAIZ", tmp_path)
    p = midias.salvar_midia("Sarah Medeiros", "perfil", "foto.JPG", b"\xff\xd8\xff")
    assert p.endswith("Sarah_Medeiros_perfil.jpg")

def test_extensao_invalida_falha(tmp_path, monkeypatch):
    monkeypatch.setattr(midias, "RAIZ", tmp_path)
    with pytest.raises(ValueError):
        midias.salvar_midia("Sarah", "perfil", "foto.gif", b"x")

def test_arquivo_maior_que_8mb_falha(tmp_path, monkeypatch):
    monkeypatch.setattr(midias, "RAIZ", tmp_path)
    with pytest.raises(ValueError):
        midias.salvar_midia("Sarah", "perfil", "foto.png", b"x" * (8 * 1024 * 1024 + 1))

def test_slug_com_barra_nao_quebra_path():
    assert "/" not in midias.slug_persona("Sarah Medeiros/2")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_midias.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'midias'`

- [ ] **Step 3: Implementar `midias.py`**

`slug_persona` = `re.sub(r"[^\w\-]+", "_", nome).strip("_")`. `salvar_midia` cria `RAIZ/slug/`, valida extensao contra `{"jpg","jpeg","png","webp"}` e tamanho `<= 8 * 1024 * 1024`, e grava `<slug>_<tipo>.<ext>` substituindo o anterior. `caminho_midia` devolve o arquivo `<slug>_<tipo>.*` existente ou `None`.

```python
RAIZ = Path(__file__).resolve().parent / "midias"
EXT_OK = {"jpg", "jpeg", "png", "webp"}
LIMITE = 8 * 1024 * 1024
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_midias.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add midias.py tests/test_midias.py
git commit -m "feat: armazenamento de midia por persona"
```

---

### Task 2: Rotas de upload no painel

**Files:**
- Modify: `painel.py` (dentro de `do_POST`, antes do `else` de rota desconhecida)
- Test: `tests/test_painel_upload.py`

**Interfaces:**
- Consumes: `midias.salvar_midia`, `midias.caminho_midia`.
- Produces: `POST /api/upload` -> `{"ok": true, "arquivo": "<nome>"}`; erro de validacao -> HTTP 400 `{"ok": false, "msg": "..."}`.

- [ ] **Step 1: Write the failing test**

```python
import json, urllib.request, urllib.error
import pytest
import midias, painel

def _subir(base, persona, tipo, arquivo, dados):
    req = urllib.request.Request(base + "/api/upload", data=dados, method="POST",
                                 headers={"X-Persona": persona, "X-Tipo": tipo, "X-Arquivo": arquivo})
    return json.loads(urllib.request.urlopen(req).read())

def test_upload_grava_e_responde(tmp_path, monkeypatch):
    monkeypatch.setattr(midias, "RAIZ", tmp_path)
    base = painel._servidor_de_teste()
    r = _subir(base, "Sarah", "perfil", "a.png", b"\x89PNG")
    assert r["ok"] and r["arquivo"] == "Sarah_perfil.png"

def test_upload_sem_persona_responde_400(tmp_path, monkeypatch):
    monkeypatch.setattr(midias, "RAIZ", tmp_path)
    base = painel._servidor_de_teste()
    with pytest.raises(urllib.error.HTTPError) as e:
        _subir(base, "", "perfil", "a.png", b"\x89PNG")
    assert e.value.code == 400
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_painel_upload.py -v`
Expected: FAIL com `AttributeError: module 'painel' has no attribute '_servidor_de_teste'`

- [ ] **Step 3: Implementar**

`_servidor_de_teste()` sobe `ThreadingHTTPServer(("127.0.0.1", 0), Handler)` em thread daemon e devolve `http://127.0.0.1:<porta>`. Em `do_POST`, ler o corpo por `Content-Length` e chamar `midias.salvar_midia` com os headers; `ValueError` responde 400.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_painel_upload.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add painel.py tests/test_painel_upload.py
git commit -m "feat: rotas de upload de midia no painel"
```

---

### Task 3: Campos de perfil na interface

**Files:**
- Modify: `painel.html:133-140` (secao Personas) e `painel.html:181-193` (render/add/upd)

**Interfaces:**
- Consumes: `/api/upload` (Task 2).
- Produces: `personas[]` aceita `bio`, `cta_titulo`, `cta_link`, `foto_perfil`, `foto_cta`.

- [ ] **Step 1: Trocar a tabela por cartoes**

Cada card: nome, nascimento, dica de senha, bio (`textarea`), CTA titulo (placeholder `MEUS SEGREDINHOS`), CTA link (`input type=url`), uploads "Foto de perfil" e "Foto do CTA" com preview `<img>` quando ja existir arquivo.

- [ ] **Step 2: Ligar o upload no JS**

`uploadFoto(i, tipo, inputEl)` envia o arquivo para `/api/upload` com os headers e, em ok, grava `cfg.personas[i][tipo==='perfil'?'foto_perfil':'foto_cta']=r.arquivo` e chama `render(cfg)`.

- [ ] **Step 3: Verificar no navegador**

Abrir `http://127.0.0.1:8530`, adicionar persona, subir um PNG nos dois campos.
Expected: previews aparecem e os arquivos ficam em `midias/<slug>/`.

- [ ] **Step 4: Commit**

```bash
git add painel.html
git commit -m "feat: campos de perfil por modelo no painel"
```

---

### Task 4: Aplicar foto de perfil e bio

**Files:**
- Create: `perfil_modelo.py`
- Test: `tests/test_perfil_modelo.py`

**Interfaces:**
- Consumes: `midias.caminho_midia`.
- Produces: `aplicar_foto_perfil(serial, caminho) -> bool`; `aplicar_bio(serial, bio) -> bool`; `aplicar(serial, persona) -> dict` com chaves `foto`, `bio`, `story`, `erro`.

- [ ] **Step 1: Write the failing test**

```python
import perfil_modelo

def test_foto_manda_push(monkeypatch):
    chamadas = []
    monkeypatch.setattr(perfil_modelo, "sh", lambda s, c, timeout=40: chamadas.append(c) or "")
    perfil_modelo.aplicar_foto_perfil("127.0.0.1:1", r"C:\m\a.png")
    assert any("push" in c for c in chamadas)

def test_bio_vazia_nao_levanta(monkeypatch):
    monkeypatch.setattr(perfil_modelo, "sh", lambda *a, **k: "")
    assert isinstance(perfil_modelo.aplicar_bio("127.0.0.1:1", ""), bool)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_perfil_modelo.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'perfil_modelo'`

- [ ] **Step 3: Implementar**

`sh(serial, cmd)` executa pelo `phonegrid` (reusar `_cid_do_serial`). Foto: `adb push` para `/sdcard/DCIM/`, abrir perfil -> "Editar perfil" -> avatar -> "Nova foto" -> galeria -> primeira imagem -> "Avançar" -> "Concluir", confirmando por dump em cada passo. Bio: "Editar perfil" -> campo bio -> `input text` -> "Concluir". Reusar `dump_xml`, `bounds_de`, `tap`, `digitar`, `avancar` de `create_account`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_perfil_modelo.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add perfil_modelo.py tests/test_perfil_modelo.py
git commit -m "feat: aplicar foto de perfil e bio"
```

---

### Task 5: Story de CTA com link

**Files:**
- Modify: `perfil_modelo.py`
- Test: `tests/test_perfil_modelo.py`

**Interfaces:**
- Consumes: mesmo `sh`.
- Produces: `criar_story_cta(serial, caminho_foto, titulo, link) -> bool`.

- [ ] **Step 1: Write the failing test**

```python
def test_story_sem_link_nao_quebra(monkeypatch):
    monkeypatch.setattr(perfil_modelo, "sh", lambda *a, **k: "")
    assert isinstance(perfil_modelo.criar_story_cta("127.0.0.1:1", r"C:\m\a.png", "MEUS SEGREDINHOS", ""), bool)

def test_story_com_link_usa_link(monkeypatch):
    chamadas = []
    monkeypatch.setattr(perfil_modelo, "sh", lambda s, c, timeout=40: chamadas.append(c) or "")
    perfil_modelo.criar_story_cta("127.0.0.1:1", r"C:\m\a.png", "MEUS SEGREDINHOS", "https://x.com")
    assert any("https://x.com" in c for c in chamadas)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_perfil_modelo.py::test_story_com_link_usa_link -v`
Expected: FAIL com `AttributeError`

- [ ] **Step 3: Implementar `criar_story_cta`**

Push da foto, abrir o story pela camera, escolher da galeria, inserir sticker de link com `titulo` e `link` e publicar. Sem link: publica a foto com o titulo, sem sticker.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_perfil_modelo.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add perfil_modelo.py tests/test_perfil_modelo.py
git commit -m "feat: story de CTA com link"
```

---

### Task 6: Ligar ao fluxo e criar o modo isolado

**Files:**
- Modify: `create_account.py` (fim de `rodar_fluxo`, antes do `return True`)
- Modify: `perfil_modelo.py` (bloco `main`)

**Interfaces:**
- Consumes: `perfil_modelo.aplicar`.
- Produces: `create_account` aplica perfil quando `dados["persona_slug"]` existe; `python perfil_modelo.py <serial> --json '{...}'` aplica numa conta existente.

- [ ] **Step 1: Chamar no fim do fluxo**

```python
    try:
        import perfil_modelo
        if dados.get("persona_slug"):
            r = perfil_modelo.aplicar(dados["serial"], dados)
            lg.info(f"perfil aplicado: {r}")
            etapa(f"perfil: foto={r['foto']} bio={r['bio']} story={r['story']}", "ok")
    except Exception as exc:
        lg.warning(f"perfil falhou (conta ja criada): {exc}")
```

- [ ] **Step 2: Verificar que falha de perfil nao derruba a conta**

Simular excecao em `aplicar` e conferir que `rodar_fluxo` ainda devolve `True` e salva credenciais.

- [ ] **Step 3: Implementar o `main` isolado**

Ler serial e JSON; se so vier `nome`, completar a persona pelo `contas/<slug>/*.json`; chamar `aplicar`.

- [ ] **Step 4: Rodar numa conta existente**

Run: `python perfil_modelo.py 127.0.0.1:50662 --json '{"nome":"Sarah Medeiros","bio":"teste","cta_titulo":"MEUS SEGREDINHOS","cta_link":"https://exemplo.com"}'
Expected: foto e bio aplicadas, story publicado

- [ ] **Step 5: Commit**

```bash
git add create_account.py perfil_modelo.py
git commit -m "feat: aplica perfil ao criar conta e modo isolado"
```

## Self-Review

- Cobertura: foto de perfil (T4), bio (T4), foto do CTA e link (T5), individual por modelo (T3), aplicacao na conta recem-criada (T6). Nada do pedido ficou sem tarefa.
- Tipos: `persona` sempre dict com `nome`/`bio`/`cta_titulo`/`cta_link`/`persona_slug`; `aplicar` devolve sempre as 4 chaves.
- Review Focus coberto: extensao maiuscula e 8 MB (T1), persona sem foto e CTA sem link (T4/T5), nome com barra (T1).
