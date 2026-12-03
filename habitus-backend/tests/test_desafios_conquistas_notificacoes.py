"""Desafios, Conquistas, Progresso, Notificações e Preferências (migração 002)."""
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.banco import SCHEMA_SQL, VERSAO_SCHEMA, _executar, aplicar_schema, versao
from app.core.database import make_engine
from app.core.tempo import agora
from app.modules.auth.models import Personagem
from app.modules.gamificacao.models import EventoXp
from app.modules.grupos.models import Desafio
from tests.conftest import cadastrar, criar_atividade


def _guilda(client, h):
    r = client.post("/grupos", json={"nome": "Invictus", "categorias": ["Saúde"]}, headers=h)
    assert r.status_code == 201
    return r.json()


def _desafio(client, h, **kw):
    corpo = {"titulo": "7 dias de exercícios", "descricao": "Treinar", "categoria": "Saúde", "meta": 2, "duracaoDias": 7, **kw}
    return client.post("/desafios", json=corpo, headers=h)


def _checkin(client, h, nome, categoria="Saúde"):
    aid = criar_atividade(client, h, nome, categoria=categoria)
    r = client.post(f"/atividades/{aid}/checkins", headers=h)
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------------ migração 1 → 2
def test_migracao_de_banco_existente_preserva_dados_e_faz_backup(tmp_path):
    e = make_engine(f"sqlite:///{tmp_path / 'v1.db'}")
    _executar(e, SCHEMA_SQL, 1)  # banco "antigo", só com a versão 1
    with e.begin() as c:
        c.execute(text("INSERT INTO usuario (id, nome_completo, nome_exibicao, email, senha_hash) VALUES (1, 'A', 'ana', 'a@a.dev', 'h')"))
        c.execute(text("INSERT INTO personagem (usuario_id, xp_atual) VALUES (1, 430)"))
    assert aplicar_schema(e, pasta_backup=tmp_path / "bk") == f"migrado da versão 1 para {VERSAO_SCHEMA}"
    assert versao(e) == VERSAO_SCHEMA
    with e.connect() as c:
        assert c.execute(text("SELECT xp_atual FROM personagem")).scalar() == 430  # nada perdido
        assert c.execute(text("SELECT origem, xp FROM evento_xp")).one() == ("saldo_inicial", 430)  # histórico fecha com o total
        assert c.execute(text("SELECT count(*) FROM conquista")).scalar() == 6
    assert len(list((tmp_path / "bk").glob("pre-migracao-v1-*.db"))) == 1
    assert aplicar_schema(e) == "atual"


def test_notificacao_so_aceita_rota_interna(db):
    db.execute(text("INSERT INTO usuario (id, nome_completo, nome_exibicao, email, senha_hash) VALUES (1, 'A', 'ana', 'a@a.dev', 'h')"))
    with pytest.raises(IntegrityError):
        db.execute(text("INSERT INTO notificacao (usuario_id, tipo, titulo, acao_rota) VALUES (1, 'Sistema', 'x', 'https://golpe.example')"))


# ------------------------------------------------------------------ desafios
def test_so_lider_cria_desafio_e_xp_e_fixo(client):
    h1, _ = cadastrar(client, "ana")
    h2, _ = cadastrar(client, "beto")
    g = _guilda(client, h1)
    client.post("/grupos/entrar", json={"codigoConvite": g["codigoConvite"]}, headers=h2)
    assert _desafio(client, h2).status_code == 403  # membro comum
    r = _desafio(client, h1, xp=1_000_000)  # campo extra ignorado: XP não é escolhido pelo líder
    assert r.status_code == 201
    painel = r.json()
    assert painel["podeCriar"] is True and painel["destaque"]["xp"] == 200 and painel["destaque"]["situacao"] == "ativo"
    assert painel["destaque"]["tags"] == ["Saúde", "Semanal"] and painel["destaque"]["totalMembros"] == 2
    assert client.get("/desafios", headers=h2).json()["podeCriar"] is False


def test_validacoes_ao_criar(client):
    h, _ = cadastrar(client)
    assert _desafio(client, h).status_code == 404  # sem guilda
    _guilda(client, h)
    assert _desafio(client, h, comecaEm=str(date.today() - timedelta(days=2))).status_code == 422
    assert _desafio(client, h, duracaoDias=31).status_code == 422
    assert _desafio(client, h, meta=0).status_code == 422
    assert _desafio(client, h, categoria="Inventada").status_code == 422


def test_desafio_futuro_aparece_em_proximos(client):
    h, _ = cadastrar(client)
    _guilda(client, h)
    p = _desafio(client, h, comecaEm=str(agora().date() + timedelta(days=3))).json()
    assert p["destaque"] is None and p["ativos"] == [] and p["proximos"][0]["comecaEmDias"] in (2, 3)


def test_participar_e_concluir_paga_xp_uma_vez(client, db):
    h, _ = cadastrar(client)
    _guilda(client, h)
    did = _desafio(client, h, meta=2).json()["destaque"]["id"]
    _checkin(client, h, "antes de entrar")  # não conta: ainda não participava
    p = client.post(f"/desafios/{did}/participar", headers=h)
    assert p.status_code == 200 and p.json()["destaque"]["participando"] is True and p.json()["progressoGuilda"]["pct"] == 100
    assert client.post(f"/desafios/{did}/participar", headers=h).status_code == 409
    assert _checkin(client, h, "outra categoria", "Leitura")["desafiosConcluidos"] == []  # categoria diferente não conta
    assert _checkin(client, h, "treino 1")["desafiosConcluidos"] == []
    r = _checkin(client, h, "treino 2")
    assert r["desafiosConcluidos"] == [{"titulo": "7 dias de exercícios", "xp": 200}]
    assert _checkin(client, h, "treino 3")["desafiosConcluidos"] == []  # não paga de novo
    # 5 check-ins de 100 + 200 do desafio
    assert client.get("/perfil/resumo", headers=h).json()["personagem"]["xpAtual"] == 700
    assert db.scalar(select(func.count()).select_from(EventoXp).where(EventoXp.origem == "desafio")) == 1


def test_participar_exige_ser_da_guilda_e_desafio_aberto(client, db):
    h1, _ = cadastrar(client, "ana")
    h2, _ = cadastrar(client, "beto")
    _guilda(client, h1)
    did = _desafio(client, h1).json()["destaque"]["id"]
    assert client.post(f"/desafios/{did}/participar", headers=h2).status_code == 403
    assert client.post("/desafios/9999/participar", headers=h1).status_code == 404
    d = db.get(Desafio, did)
    d.data_inicio, d.data_fim = agora() - timedelta(days=10), agora() - timedelta(days=1)
    db.commit()
    assert client.post(f"/desafios/{did}/participar", headers=h1).status_code == 422
    hist = client.get("/desafios", headers=h1).json()["historico"]
    assert hist[0]["id"] == did and hist[0]["situacao"] == "nao-concluido"


# ------------------------------------------------------------------ conquistas
def test_conquista_desbloqueia_uma_vez_e_paga_xp(client):
    h, _ = cadastrar(client)
    painel = client.get("/conquistas", headers=h).json()
    assert painel["total"] == 6 and painel["desbloqueadas"] == 0 and painel["recente"] is None
    assert painel["porCategoria"] == {"Tarefa": 2, "Consistência": 1, "Guilda": 1, "Desafio": 2, "Especial": 0}
    resultados = [_checkin(client, h, f"livro {i}", "Leitura") for i in range(10)]  # meta de "Mente da leitura" = 10
    assert [r["conquistasNovas"] for r in resultados[:9]] == [[]] * 9
    assert resultados[9]["conquistasNovas"] == [{"titulo": "Mente da leitura", "xp": 125}]
    painel = client.get("/conquistas", headers=h).json()
    leitura = next(i for i in painel["itens"] if i["titulo"] == "Mente da leitura")
    assert leitura["estado"] == "desbloqueada" and leitura["desbloqueadaEm"] and painel["recente"]["titulo"] == "Mente da leitura"
    foco = next(i for i in painel["itens"] if i["titulo"] == "Foco total")
    assert foco["estado"] == "bloqueada" and foco["progresso"] == {"atual": 0, "total": 50}
    assert client.get("/perfil/resumo", headers=h).json()["personagem"]["xpAtual"] == 10 * 100 + 125


def test_participar_de_desafio_conta_para_conquista(client):
    h, _ = cadastrar(client)
    _guilda(client, h)
    did = _desafio(client, h).json()["destaque"]["id"]
    client.post(f"/desafios/{did}/participar", headers=h)
    equipe = next(i for i in client.get("/conquistas", headers=h).json()["itens"] if i["titulo"] == "Trabalho em equipe")
    assert equipe["estado"] == "em-progresso" and equipe["progresso"] == {"atual": 1, "total": 10}


# ------------------------------------------------------------------ progresso
def test_painel_de_progresso(client, db):
    h, u = cadastrar(client)
    for i in range(3):
        _checkin(client, h, f"a{i}", "Saúde")
    _checkin(client, h, "b", "Leitura")
    p = client.get("/progresso", headers=h).json()
    assert p["nivel"] == 1 and p["tituloNivel"] == "Iniciante" and p["xpAtual"] == 400
    assert p["proximoNivel"]["titulo"] == "Disciplinado" and len(p["jornada"]) == 8 and p["jornada"][0]["alcancado"] is True
    assert p["totais"]["tarefasConcluidas"] == 4 and p["totais"]["diasSequencia"] == 1
    assert p["distribuicao"] == [{"rotulo": "Saúde", "pct": 75}, {"rotulo": "Leitura", "pct": 25}]
    assert len(p["evolucaoXp"]) == 7 and p["evolucaoXp"][-1]["xp"] == 400  # último ponto = XP atual
    # o histórico de XP fecha com o total do personagem
    total = db.scalar(select(func.sum(EventoXp.xp)).where(EventoXp.usuario_id == u["id"]))
    assert total == db.scalar(select(Personagem.xp_atual).where(Personagem.usuario_id == u["id"]))


def test_nivel_acima_de_8_nao_quebra(client, db):
    h, u = cadastrar(client)
    db.query(Personagem).filter_by(usuario_id=u["id"]).update({"nivel": 9, "xp_atual": 7000, "xp_proximo_nivel": 7500})
    db.commit()
    p = client.get("/progresso", headers=h).json()
    assert p["tituloNivel"] == "Nível 9" and p["proximoNivel"]["titulo"] == "Nível 10"


# ------------------------------------------------------------------ notificações e preferências
def test_checkin_gera_notificacoes_e_ler_todas(client):
    h, _ = cadastrar(client)
    for i in range(8):  # 8 × 100 XP passa de 750 → sobe para o nível 2
        _checkin(client, h, f"t{i}")
    lista = client.get("/notificacoes", headers=h).json()
    titulos = [n["titulo"] for n in lista]
    assert titulos.count("Tarefa concluída!") == 8 and "Você subiu de nível!" in titulos
    nivel = next(n for n in lista if n["titulo"] == "Você subiu de nível!")
    assert nivel["tipo"] == "Níveis" and nivel["acao"] == {"rotulo": "Ver meu progresso", "to": "/progresso"} and nivel["quando"] == "agora"
    assert lista[-1]["xp"] == {"valor": 100, "guilda": False} and all(not n["lida"] for n in lista)
    assert client.post("/notificacoes/ler-todas", headers=h).status_code == 204
    assert all(n["lida"] for n in client.get("/notificacoes", headers=h).json())


def test_preferencias_desligam_tipos(client):
    h, _ = cadastrar(client)
    prefs = client.get("/configuracoes/notificacoes", headers=h).json()
    assert prefs == {"tarefas": True, "progresso": True, "conquistas": True, "desafios": True, "guilda": True, "sistema": True}
    r = client.put("/configuracoes/notificacoes", json={**prefs, "tarefas": False}, headers=h)
    assert r.status_code == 200 and r.json()["tarefas"] is False
    _checkin(client, h, "x")
    assert client.get("/notificacoes", headers=h).json() == []
    assert client.put("/configuracoes/notificacoes", json={"tarefas": False}, headers=h).status_code == 422  # precisa de todas


def test_eventos_da_guilda_notificam_os_outros_membros(client):
    h1, _ = cadastrar(client, "ana")
    h2, _ = cadastrar(client, "beto")
    g = _guilda(client, h1)
    client.post("/grupos/entrar", json={"codigoConvite": g["codigoConvite"]}, headers=h2)
    client.post(f"/grupos/{g['id']}/mural", json={"conteudoTexto": "Bora manter o ritmo!"}, headers=h2)
    _desafio(client, h1)
    ana = [n["titulo"] for n in client.get("/notificacoes", headers=h1).json()]
    beto = [n["titulo"] for n in client.get("/notificacoes", headers=h2).json()]
    assert "Novo membro na guilda!" in ana and "Nova mensagem da guilda" in ana
    assert "Novo desafio disponível!" in beto
    assert "Novo membro na guilda!" not in beto and "Nova mensagem da guilda" not in beto  # quem fez não é avisado
    assert "Novo desafio disponível!" not in ana


def test_notificacoes_sao_por_usuario(client):
    h1, _ = cadastrar(client, "ana")
    h2, _ = cadastrar(client, "beto")
    _checkin(client, h1, "x")
    assert client.get("/notificacoes", headers=h2).json() == []
    client.post("/notificacoes/ler-todas", headers=h2)
    assert not client.get("/notificacoes", headers=h1).json()[0]["lida"]  # "ler todas" do beto não mexe nas da ana
