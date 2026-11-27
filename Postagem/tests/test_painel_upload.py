import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import midias  # noqa: E402
import painel  # noqa: E402


@pytest.fixture(autouse=True)
def raiz_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(midias, "RAIZ", tmp_path)
    cfg = tmp_path / "campanha.json"
    cfg.write_text(json.dumps({"personas": [{"nome": "Sarah"}]}), encoding="utf-8")
    monkeypatch.setattr(painel, "CFG", cfg)
    return tmp_path


def _subir(base, persona, tipo, arquivo, dados):
    req = urllib.request.Request(
        base + "/api/upload", data=dados, method="POST",
        headers={"X-Persona": persona, "X-Tipo": tipo, "X-Arquivo": arquivo})
    return json.loads(urllib.request.urlopen(req).read())


def test_upload_grava_e_responde():
    base = painel._servidor_de_teste()
    r = _subir(base, "Sarah", "perfil", "a.png", b"\x89PNG")
    assert r["ok"] and r["arquivo"] == "Sarah_perfil.png"


def test_upload_guarda_nome_no_perfil_da_persona():
    base = painel._servidor_de_teste()
    _subir(base, "Sarah", "cta", "b.jpg", b"\xff\xd8")
    cfg = json.loads(Path(painel.CFG).read_text(encoding="utf-8"))
    assert cfg["personas"][0]["foto_cta"] == "Sarah_cta.jpg"


def test_upload_sem_persona_responde_400():
    base = painel._servidor_de_teste()
    with pytest.raises(urllib.error.HTTPError) as e:
        _subir(base, "", "perfil", "a.png", b"\x89PNG")
    assert e.value.code == 400


def test_upload_extensao_invalida_responde_400():
    base = painel._servidor_de_teste()
    with pytest.raises(urllib.error.HTTPError) as e:
        _subir(base, "Sarah", "perfil", "a.gif", b"GIF8")
    assert e.value.code == 400


def test_remover_arquivo_apaga():
    base = painel._servidor_de_teste()
    _subir(base, "Sarah", "perfil", "a.png", b"\x89PNG")
    req = urllib.request.Request(
        base + "/api/perfil/arquivo", method="POST",
        data=json.dumps({"nome": "Sarah", "tipo": "perfil"}).encode(),
        headers={"Content-Type": "application/json"})
    assert json.loads(urllib.request.urlopen(req).read())["ok"] is True
    assert midias.caminho_midia("Sarah", "perfil") is None
