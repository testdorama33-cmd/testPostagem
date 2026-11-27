import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import midias  # noqa: E402
import perfil_modelo  # noqa: E402


@pytest.fixture(autouse=True)
def raiz_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(midias, "RAIZ", tmp_path)
    return tmp_path


def test_foto_manda_push(monkeypatch, tmp_path):
    foto = tmp_path / "a.png"
    foto.write_bytes(b"x")
    chamadas = []
    monkeypatch.setattr(perfil_modelo, "_push", lambda s, c: chamadas.append(c) or "/r/a.png")
    monkeypatch.setattr(perfil_modelo, "_abrir_perfil", lambda s: False)
    perfil_modelo.aplicar_foto_perfil("127.0.0.1:1", str(foto))
    assert chamadas == [str(foto)]


def test_foto_inexistente_devolve_false():
    assert perfil_modelo.aplicar_foto_perfil("127.0.0.1:1", "nao_existe.png") is False


def test_bio_vazia_nao_levanta():
    assert isinstance(perfil_modelo.aplicar_bio("127.0.0.1:1", ""), bool)


def test_story_sem_foto_devolve_false():
    assert perfil_modelo.criar_story_cta("127.0.0.1:1", "nao_existe.png", "T", "u") is False


def test_aplicar_devolve_as_quatro_chaves(monkeypatch):
    r = perfil_modelo.aplicar("127.0.0.1:1", {"nome": "Ninguem"})
    assert set(r) == {"foto", "bio", "story", "erro"}


def test_aplicar_nao_levanta_com_persona_vazia():
    r = perfil_modelo.aplicar("127.0.0.1:1", {})
    assert r["foto"] is False and r["bio"] is False


def test_aplicar_usa_foto_do_disco(monkeypatch, tmp_path):
    midias.salvar_midia("Sarah", "perfil", "a.png", b"x")
    usado = {}
    monkeypatch.setattr(perfil_modelo, "aplicar_foto_perfil",
                        lambda s, c: usado.setdefault("c", c) and True)
    perfil_modelo.aplicar("127.0.0.1:1", {"nome": "Sarah"})
    assert usado["c"].endswith("Sarah_perfil.png")
