import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import midias  # noqa: E402


@pytest.fixture(autouse=True)
def raiz_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(midias, "RAIZ", tmp_path)
    return tmp_path


def test_extensao_maiuscula_vira_minuscula():
    p = midias.salvar_midia("Sarah Medeiros", "perfil", "foto.JPG", b"\xff\xd8\xff")
    assert p.endswith("Sarah_Medeiros_perfil.jpg")


def test_extensao_invalida_falha():
    with pytest.raises(ValueError):
        midias.salvar_midia("Sarah", "perfil", "foto.gif", b"x")


def test_arquivo_maior_que_8mb_falha():
    with pytest.raises(ValueError):
        midias.salvar_midia("Sarah", "perfil", "foto.png", b"x" * (8 * 1024 * 1024 + 1))


def test_slug_com_barra_nao_quebra_path():
    assert "/" not in midias.slug_persona("Sarah Medeiros/2")


def test_tipo_invalido_falha():
    with pytest.raises(ValueError):
        midias.salvar_midia("Sarah", "banner", "a.png", b"x")


def test_regravar_substitui_e_limpa_extensao_antiga():
    midias.salvar_midia("Sarah", "perfil", "a.png", b"1")
    novo = midias.salvar_midia("Sarah", "perfil", "b.webp", b"2")
    assert novo.endswith("Sarah_perfil.webp")
    assert not (Path(novo).parent / "Sarah_perfil.png").exists()


def test_caminho_midia_devolve_none_sem_arquivo():
    assert midias.caminho_midia("Ninguem", "perfil") is None


def test_remover_midia_apaga():
    midias.salvar_midia("Sarah", "cta", "a.png", b"1")
    assert midias.remover_midia("Sarah", "cta") is True
    assert midias.caminho_midia("Sarah", "cta") is None
