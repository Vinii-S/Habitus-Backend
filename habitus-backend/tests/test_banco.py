"""Testes do banco: schema.sql × modelos, versão, restrições, cascatas, concorrência, mídia, backup e configuração."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.banco import VERSAO_SCHEMA, EsquemaIncompativel, aplicar_schema, backup, diagnostico, versao
from app.core.database import Base, make_engine
from app.core.storage import ArmazenamentoLocal
from tests.conftest import PNG, cadastrar, criar_atividade

# importa todos os modelos para preencher Base.metadata
from app.modules.atividades import models as _a  # noqa: F401
from app.modules.auth import models as _b  # noqa: F401
from app.modules.gamificacao import models as _c  # noqa: F401
from app.modules.grupos import models as _d  # noqa: F401
from app.modules.notificacoes import models as _f  # noqa: F401
from app.modules.validacao import models as _e  # noqa: F401


@pytest.fixture()
def eng(tmp_path):
    e = make_engine(f"sqlite:///{tmp_path / 'b.db'}")
    aplicar_schema(e)
    return e


# ------------------------------------------------------------------ schema.sql × modelos SQLAlchemy
def test_schema_sql_e_modelos_tem_as_mesmas_tabelas_colunas_e_fks(eng):
    insp = inspect(eng)
    assert set(insp.get_table_names()) == set(Base.metadata.tables), "tabelas divergentes entre schema.sql e models.py"
    for nome, tabela in Base.metadata.tables.items():
        no_banco = {c["name"]: c for c in insp.get_columns(nome)}
        assert set(no_banco) == set(tabela.c.keys()), f"colunas divergentes em {nome}"
        for col in tabela.c:
            if not col.primary_key:
                assert no_banco[col.name]["nullable"] == col.nullable, f"{nome}.{col.name}: NULL divergente"
        fks_banco = {(tuple(f["constrained_columns"]), f["referred_table"]) for f in insp.get_foreign_keys(nome)}
        fks_orm = {((f.parent.name,), f.column.table.name) for f in tabela.foreign_keys}
        assert fks_banco == fks_orm, f"chaves estrangeiras divergentes em {nome}"


def test_versao_e_idempotencia(eng):
    assert versao(eng) == VERSAO_SCHEMA
    assert aplicar_schema(eng) == "atual"  # rodar de novo não faz nada


def test_banco_antigo_sem_versao_e_recusado(tmp_path):
    e = make_engine(f"sqlite:///{tmp_path / 'antigo.db'}")
    with e.begin() as c:
        c.exec_driver_sql("CREATE TABLE usuario (id INTEGER PRIMARY KEY)")
    with pytest.raises(EsquemaIncompativel, match="recriar"):
        aplicar_schema(e)


def test_banco_de_versao_futura_e_recusado(tmp_path):
    e = make_engine(f"sqlite:///{tmp_path / 'futuro.db'}")
    with e.begin() as c:
        c.exec_driver_sql("CREATE TABLE x (id INTEGER)")
        c.exec_driver_sql(f"PRAGMA user_version = {VERSAO_SCHEMA + 1}")
    with pytest.raises(EsquemaIncompativel, match="mais nova"):
        aplicar_schema(e)


# ------------------------------------------------------------------ restrições do schema.sql
def _sql(eng, *comandos):
    with eng.begin() as c:
        for cmd in comandos:
            c.execute(text(cmd))


def _usuario(eng, uid=1, email="a@a.dev", nome="ana"):
    _sql(
        eng,
        f"INSERT INTO usuario (id, nome_completo, nome_exibicao, email, senha_hash) VALUES ({uid}, 'A', '{nome}', '{email}', 'h')",
        f"INSERT INTO personagem (usuario_id) VALUES ({uid})",
    )


@pytest.mark.parametrize(
    "comando",
    [
        "UPDATE personagem SET moedas_ouro = -1",  # saldo negativo
        "UPDATE personagem SET nivel = 0",
        "INSERT INTO usuario (nome_completo, nome_exibicao, email, senha_hash) VALUES ('B', 'ANA', 'b@b.dev', 'h')",  # nome sem diferenciar maiúsculas
        "INSERT INTO usuario (nome_completo, nome_exibicao, email, senha_hash) VALUES ('B', 'bia', 'A@A.DEV', 'h')",  # e-mail idem
        "INSERT INTO atividade (usuario_id, nome, frequencia) VALUES (1, 'x', 'Anual')",
        "INSERT INTO atividade (usuario_id, nome, categoria) VALUES (1, 'x', 'Inventada')",
        "INSERT INTO atividade (usuario_id, nome) VALUES (1, '   ')",
        "INSERT INTO atividade (usuario_id, nome) VALUES (999, 'x')",  # chave estrangeira
        "INSERT INTO amizade (usuario_id, amigo_id) VALUES (1, 1)",
        "UPDATE usuario SET bio = printf('%.201c', 'x')",
    ],
)
def test_restricoes_barram_dados_invalidos(eng, comando):
    _usuario(eng)
    with pytest.raises(IntegrityError):
        _sql(eng, comando)


def test_restricoes_da_prova_rnf06(eng):
    _usuario(eng)
    _sql(eng, "INSERT INTO atividade (id, usuario_id, nome) VALUES (1, 1, 'x')", "INSERT INTO checkin (id, atividade_id) VALUES (1, 1)")
    for tipo, tamanho in (("application/pdf", 10), ("image/png", 10 * 1024 * 1024 + 1), ("image/png", 0)):
        with pytest.raises(IntegrityError):
            _sql(eng, f"INSERT INTO prova_conclusao (checkin_id, url_imagem, tamanho_arquivo, tipo_arquivo) VALUES (1, '/midia/x', {tamanho}, '{tipo}')")
    _sql(eng, "INSERT INTO prova_conclusao (checkin_id, url_imagem, tamanho_arquivo, tipo_arquivo) VALUES (1, '/midia/x', 10485760, 'image/jpeg')")


def test_um_checkin_por_atividade_por_dia(eng):
    _usuario(eng)
    _sql(eng, "INSERT INTO atividade (id, usuario_id, nome) VALUES (1, 1, 'x')")
    _sql(eng, "INSERT INTO checkin (atividade_id, data_hora) VALUES (1, '2026-11-26 08:00:00.000000')")
    with pytest.raises(IntegrityError, match="ux_checkin_um_por_dia"):
        _sql(eng, "INSERT INTO checkin (atividade_id, data_hora) VALUES (1, '2026-11-26 21:30:00.123456')")
    _sql(eng, "INSERT INTO checkin (atividade_id, data_hora) VALUES (1, '2026-11-27 00:00:01.000000')")  # outro dia: ok


def test_um_lider_por_guilda(eng):
    _usuario(eng, 1, "a@a.dev", "ana")
    _usuario(eng, 2, "b@b.dev", "bia")
    _sql(eng, "INSERT INTO grupo (id, nome, codigo_convite) VALUES (1, 'G', 'ABC')", "INSERT INTO membro_grupo (grupo_id, usuario_id, papel) VALUES (1, 1, 'Líder')")
    with pytest.raises(IntegrityError):
        _sql(eng, "INSERT INTO membro_grupo (grupo_id, usuario_id, papel) VALUES (1, 2, 'Líder')")
    _sql(eng, "INSERT INTO membro_grupo (grupo_id, usuario_id, papel) VALUES (1, 2, 'Admin')")


def test_composicoes_apagam_em_cascata(eng):
    """[DC]: Usuario◆Personagem, Atividade◆CheckIn◆ProvaDeConclusao, Grupo◆MembroGrupo/PostagemMural/RankingGrupo."""
    _usuario(eng)
    _sql(
        eng,
        "INSERT INTO atividade (id, usuario_id, nome) VALUES (1, 1, 'x')",
        "INSERT INTO checkin (id, atividade_id) VALUES (1, 1)",
        "INSERT INTO prova_conclusao (checkin_id, url_imagem, tamanho_arquivo, tipo_arquivo) VALUES (1, '/midia/a', 5, 'image/png')",
        "INSERT INTO grupo (id, nome, codigo_convite) VALUES (1, 'G', 'ABC')",
        "INSERT INTO membro_grupo (grupo_id, usuario_id, papel) VALUES (1, 1, 'Líder')",
        "INSERT INTO postagem_mural (grupo_id, autor_id, conteudo_texto) VALUES (1, 1, 'oi')",
        "INSERT INTO ranking_grupo (grupo_id) VALUES (1)",
        "DELETE FROM usuario WHERE id = 1",
    )
    with eng.connect() as c:
        for t in ("personagem", "atividade", "checkin", "prova_conclusao", "membro_grupo", "postagem_mural"):
            assert c.exec_driver_sql(f"SELECT count(*) FROM {t}").scalar() == 0, t
        assert c.exec_driver_sql("SELECT count(*) FROM ranking_grupo").scalar() == 1  # o grupo continua existindo


# ------------------------------------------------------------------ concorrência (RNF05)
def test_checkins_simultaneos_pagam_xp_uma_vez(client):
    h, _ = cadastrar(client)
    aid = criar_atividade(client, h)
    with ThreadPoolExecutor(max_workers=6) as ex:
        status = list(ex.map(lambda _: client.post(f"/atividades/{aid}/checkins", headers=h).status_code, range(6)))
    assert status.count(201) == 1 and status.count(409) == 5, status
    assert client.get("/perfil/resumo", headers=h).json()["personagem"]["xpAtual"] == 100


def test_cadastros_simultaneos_mesmo_email(client):
    corpo = {"nomeCompleto": "X", "email": "mesmo@teste.dev", "dataNascimento": "2000-01-01", "senha": "Segura#123"}
    with ThreadPoolExecutor(max_workers=4) as ex:
        status = list(ex.map(lambda i: client.post("/auth/cadastro", json={**corpo, "nomeExibicao": f"u{i}"}).status_code, range(4)))
    assert status.count(201) == 1 and status.count(409) == 3, status


# ------------------------------------------------------------------ armazenamento de mídia
def test_midia_organizada_por_categoria_e_protegida(tmp_path):
    s = ArmazenamentoLocal(tmp_path / "midia")
    url = s.salvar(PNG, "png", "provas")
    assert url.startswith("/midia/provas/") and url.endswith(".png")
    assert s.caminho(url).read_bytes() == PNG
    for invalido in ("/midia/../../segredo.txt", "/midia/provas/../../../x"):
        with pytest.raises(ValueError):
            s.remover(invalido)
    with pytest.raises(ValueError):
        s.salvar(b"x", "exe", "provas")
    with pytest.raises(ValueError):
        s.salvar(PNG, "png", "../fora")
    s.remover(url)
    assert not s.caminho(url).exists()


def test_checkin_grava_prova_na_subpasta(client):
    h, _ = cadastrar(client)
    aid = criar_atividade(client, h)
    url = client.post(f"/atividades/{aid}/checkins", headers=h, files={"prova": ("a.png", PNG, "image/png")}).json()["checkIn"]["prova"]["urlImagem"]
    assert url.startswith("/midia/provas/")
    assert (client.storage_dir / "provas" / url.rsplit("/", 1)[1]).exists()  # type: ignore[attr-defined]


# ------------------------------------------------------------------ backup e diagnóstico
def test_backup_copia_banco_e_imagens(eng, tmp_path):
    midia = tmp_path / "midia"
    ArmazenamentoLocal(midia).salvar(PNG, "png", "provas")
    _usuario(eng)
    pasta = backup(eng, midia, tmp_path / "backups")
    with sqlite3.connect(pasta / "habitus.db") as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == VERSAO_SCHEMA
        assert c.execute("SELECT nome_exibicao FROM usuario").fetchone()[0] == "ana"
    assert len(list((pasta / "midia" / "provas").iterdir())) == 1
    d = diagnostico(eng, midia)
    assert d["integridade"] == "ok" and d["foreign_keys"] is True and d["journal_mode"] == "wal" and d["midia"]["arquivos"] == 1


# ------------------------------------------------------------------ configuração
def test_dotenv_nao_sobrescreve_variavel_do_sistema(tmp_path, monkeypatch):
    from app.core.config import _carregar_dotenv

    (tmp_path / ".env").write_text("# comentário\nHABITUS_TESTE_A=do_arquivo\nHABITUS_TESTE_B='aspas'\n", encoding="utf-8")
    monkeypatch.setenv("HABITUS_TESTE_A", "do_sistema")
    monkeypatch.delenv("HABITUS_TESTE_B", raising=False)
    _carregar_dotenv(tmp_path / ".env")
    import os

    assert os.environ["HABITUS_TESTE_A"] == "do_sistema" and os.environ["HABITUS_TESTE_B"] == "aspas"
    monkeypatch.delenv("HABITUS_TESTE_B")


def test_producao_recusa_chave_padrao(monkeypatch):
    from app.core.config import CHAVE_DEV, Settings

    monkeypatch.setenv("HABITUS_AMBIENTE", "producao")
    monkeypatch.setenv("HABITUS_SECRET_KEY", CHAVE_DEV)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        Settings().validar()
    monkeypatch.setenv("HABITUS_SECRET_KEY", "x" * 48)
    Settings().validar()  # chave forte: sobe


def test_caminhos_relativos_resolvidos_pela_raiz(monkeypatch):
    from app.core.config import RAIZ, Settings

    monkeypatch.setenv("HABITUS_DADOS_DIR", "dados_teste")
    monkeypatch.delenv("HABITUS_DATABASE_URL", raising=False)
    s = Settings()
    assert s.dados_dir == (RAIZ / "dados_teste").resolve()
    assert s.database_url.endswith("dados_teste/habitus.db") and s.uploads_dir == s.dados_dir / "midia"


def test_datas_do_banco_sao_lidas_pelo_orm(eng):
    """Linhas inseridas por SQL puro (DEFAULT CURRENT_TIMESTAMP) precisam ser lidas pelo SQLAlchemy."""
    from sqlalchemy.orm import Session

    from app.modules.grupos.models import RankingGrupo

    _sql(eng, "INSERT INTO grupo (id, nome, codigo_convite) VALUES (1, 'G', 'ABC')", "INSERT INTO ranking_grupo (grupo_id) VALUES (1)")
    with Session(eng) as s:
        assert isinstance(s.get(RankingGrupo, 1).data_ultimo_reset, datetime)
