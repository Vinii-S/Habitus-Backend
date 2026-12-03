"""Foto de perfil e capa: [DC] Usuario.fotoPerfil/fotoCapa; telas do Figma ("+" no avatar, "Alterar capa")."""
import pytest

from tests.conftest import JPG, PNG, cadastrar


def _arquivo(client, url):
    return client.storage_dir / url.removeprefix("/midia/")  # type: ignore[attr-defined]


@pytest.mark.parametrize("tipo,campo", [("perfil", "fotoPerfil"), ("capa", "fotoCapa")])
def test_enviar_imagem(client, tipo, campo):
    h, u = cadastrar(client)
    r = client.put(f"/perfil/imagens/{tipo}", headers=h, files={"imagem": ("eu.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    url = r.json()[campo]
    assert url.startswith(f"/midia/{tipo}/") and url.endswith(".png")
    assert _arquivo(client, url).read_bytes() == PNG
    # aparece no perfil e no resumo da Sidebar; outros dados intactos
    assert client.get("/perfil", headers=h).json()[campo] == url
    assert client.get("/perfil/resumo", headers=h).json()["usuario"][campo] == url
    assert client.get("/perfil", headers=h).json()["nomeCompleto"] == u["nomeCompleto"]


def test_trocar_apaga_a_antiga_e_remover_volta_ao_padrao(client):
    h, _ = cadastrar(client)
    antiga = client.put("/perfil/imagens/perfil", headers=h, files={"imagem": ("a.png", PNG, "image/png")}).json()["fotoPerfil"]
    nova = client.put("/perfil/imagens/perfil", headers=h, files={"imagem": ("b.jpg", JPG, "image/jpeg")}).json()["fotoPerfil"]
    assert nova != antiga and nova.endswith(".jpg")
    assert not _arquivo(client, antiga).exists() and _arquivo(client, nova).exists()
    r = client.delete("/perfil/imagens/perfil", headers=h)
    assert r.status_code == 200 and r.json()["fotoPerfil"] is None
    assert not _arquivo(client, nova).exists()
    assert client.delete("/perfil/imagens/perfil", headers=h).status_code == 200  # remover de novo: sem erro


def test_imagem_invalida_nao_altera_nada(client):
    h, _ = cadastrar(client)
    atual = client.put("/perfil/imagens/capa", headers=h, files={"imagem": ("a.png", PNG, "image/png")}).json()["fotoCapa"]
    casos = [
        ("x.pdf", b"%PDF-1.4", "application/pdf"),
        ("falso.png", b"<script>alert(1)</script>", "image/png"),
        ("vazio.png", b"", "image/png"),
        ("grande.png", PNG + b"0" * (10 * 1024 * 1024), "image/png"),
    ]
    for nome, conteudo, tipo in casos:
        assert client.put("/perfil/imagens/capa", headers=h, files={"imagem": (nome, conteudo, tipo)}).status_code == 422, nome
    assert client.get("/perfil", headers=h).json()["fotoCapa"] == atual
    assert len(list((client.storage_dir / "capa").iterdir())) == 1  # type: ignore[attr-defined]


def test_tipo_desconhecido_sem_arquivo_e_sem_login(client):
    h, _ = cadastrar(client)
    assert client.put("/perfil/imagens/fundo", headers=h, files={"imagem": ("a.png", PNG, "image/png")}).status_code == 422
    assert client.put("/perfil/imagens/perfil", headers=h).status_code == 422
    assert client.put("/perfil/imagens/perfil", files={"imagem": ("a.png", PNG, "image/png")}).status_code == 401


def test_cada_usuario_so_altera_a_propria_foto(client):
    h1, _ = cadastrar(client, "ana")
    h2, _ = cadastrar(client, "beto")
    url = client.put("/perfil/imagens/perfil", headers=h1, files={"imagem": ("a.png", PNG, "image/png")}).json()["fotoPerfil"]
    client.delete("/perfil/imagens/perfil", headers=h2)  # beto remove a DELE (não tem): a de ana continua
    assert client.get("/perfil", headers=h1).json()["fotoPerfil"] == url and _arquivo(client, url).exists()


def test_patch_de_perfil_nao_permite_apontar_foto_para_qualquer_url(client):
    h, _ = cadastrar(client)
    r = client.patch("/perfil", headers=h, json={"fotoPerfil": "https://site-malicioso.example/x.png", "bio": "oi"})
    assert r.status_code == 200 and r.json()["fotoPerfil"] is None and r.json()["bio"] == "oi"
