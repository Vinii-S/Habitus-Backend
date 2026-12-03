"""Desafios da guilda (tela "Desafios da guilda" do Figma). Não existem no DC nem nos casos de uso.

REGRAS PROVISÓRIAS (ver docs/REGRAS_PENDENTES.md):
  * só Líder/Admin cria desafio (mesmo poder de "Gerenciar grupo" no [DCU]);
  * XP do desafio é fixo (XP_DESAFIO = 200, valor de todos os desafios do Figma) — o líder NÃO escolhe, para
    ninguém criar um desafio de 1 milhão de XP;
  * o participante conclui ao fazer `meta_checkins` check-ins de atividades da categoria do desafio,
    contados a partir de quando entrou e até o fim do desafio;
  * desafio encerrado aparece no histórico como "concluído" para quem concluiu e "não concluído" para os demais.
"""
import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.erros import Conflito, NaoEncontrado, Proibido, RegraDeNegocio
from app.core.tempo import agora
from app.modules.auth.models import Usuario
from app.modules.grupos.models import Desafio, MembroGrupo, ParticipacaoDesafio
from app.modules.grupos.service import PAPEIS_GESTORES, exigir_membro, vinculo_principal

XP_DESAFIO = 200
DURACAO_MAX_DIAS = 30
HISTORICO_LIMITE = 10


@dataclass
class Concluido:
    desafio: Desafio
    xp: int


def criar(db: Session, usuario: Usuario, titulo: str, descricao: str, categoria: str, meta: int, duracao_dias: int, comeca_em: date | None, icone: str | None) -> Desafio:
    vinculo = vinculo_principal(db, usuario)
    if vinculo is None:
        raise NaoEncontrado("Você ainda não participa de uma guilda.")
    if vinculo.papel not in PAPEIS_GESTORES:
        raise Proibido("Apenas o líder ou administradores da guilda podem criar desafios.")
    hoje = agora().date()
    inicio = comeca_em or hoje
    if inicio < hoje:
        raise RegraDeNegocio("O desafio não pode começar no passado.")
    if not 1 <= duracao_dias <= DURACAO_MAX_DIAS:
        raise RegraDeNegocio(f"A duração deve ser de 1 a {DURACAO_MAX_DIAS} dias.")
    d = Desafio(
        grupo_id=vinculo.grupo_id, criado_por=usuario.id, titulo=titulo.strip(), descricao=descricao.strip(), categoria=categoria,
        meta_checkins=meta, xp_recompensa=XP_DESAFIO, icone=icone,
        data_inicio=datetime.combine(inicio, time.min), data_fim=datetime.combine(inicio + timedelta(days=duracao_dias), time.min),
    )
    db.add(d)
    db.commit()
    return d


def participar(db: Session, usuario: Usuario, desafio_id: int) -> ParticipacaoDesafio:
    d = db.get(Desafio, desafio_id)
    if d is None:
        raise NaoEncontrado("Desafio não encontrado.")
    exigir_membro(db, usuario, d.grupo_id)  # só membros da guilda do desafio
    if d.data_fim <= agora():
        raise RegraDeNegocio("Este desafio já terminou.")
    p = ParticipacaoDesafio(desafio_id=d.id, usuario_id=usuario.id)
    db.add(p)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflito("Você já participa deste desafio.") from exc
    return p


def registrar_checkin(db: Session, usuario: Usuario, categoria: str, quando: datetime) -> list[Concluido]:
    """Chamado pela Validação a cada check-in (seta VALID → GRUPOS). Avança os desafios em andamento da mesma
    categoria e devolve os que o usuário acabou de concluir (para a Validação pagar o XP). NÃO faz commit."""
    abertas = db.scalars(
        select(ParticipacaoDesafio)
        .join(Desafio, Desafio.id == ParticipacaoDesafio.desafio_id)
        .where(
            ParticipacaoDesafio.usuario_id == usuario.id, ParticipacaoDesafio.concluido_em.is_(None),
            Desafio.categoria == categoria, Desafio.data_inicio <= quando, Desafio.data_fim > quando,
        )
        .options(joinedload(ParticipacaoDesafio.desafio))
    ).all()
    concluidos = []
    for p in abertas:
        p.progresso += 1
        if p.progresso >= p.desafio.meta_checkins:
            p.concluido_em = quando
            concluidos.append(Concluido(p.desafio, p.desafio.xp_recompensa))
    return concluidos


def contagens(db: Session, usuario: Usuario) -> tuple[int, int]:
    """(desafios de que participou, desafios que concluiu) — usado pelas conquistas."""
    part = db.scalar(select(func.count()).select_from(ParticipacaoDesafio).where(ParticipacaoDesafio.usuario_id == usuario.id)) or 0
    conc = db.scalar(select(func.count()).select_from(ParticipacaoDesafio).where(ParticipacaoDesafio.usuario_id == usuario.id, ParticipacaoDesafio.concluido_em.is_not(None))) or 0
    return part, conc


def _dias(delta: timedelta) -> int:
    return max(0, math.ceil(delta.total_seconds() / 86400))


def _rotulo_duracao(d: Desafio) -> str:
    dias = round((d.data_fim - d.data_inicio).total_seconds() / 86400)
    return {1: "Diário", 7: "Semanal"}.get(dias, f"{dias} dias")


def painel(db: Session, usuario: Usuario) -> dict:
    vinculo = vinculo_principal(db, usuario)
    if vinculo is None:
        raise NaoEncontrado("Você ainda não participa de uma guilda.")
    ref = agora()
    total = db.scalar(select(func.count()).select_from(MembroGrupo).where(MembroGrupo.grupo_id == vinculo.grupo_id)) or 0
    desafios = db.scalars(select(Desafio).where(Desafio.grupo_id == vinculo.grupo_id).order_by(Desafio.data_inicio.desc()).options(joinedload(Desafio.participacoes))).unique().all()

    def item(d: Desafio) -> dict:
        minha = next((p for p in d.participacoes if p.usuario_id == usuario.id), None)
        if d.data_inicio > ref:
            situacao = "proximo"
        elif d.data_fim > ref:
            situacao = "ativo"
        else:
            situacao = "concluido" if minha and minha.concluido_em else "nao-concluido"
        return {
            "id": d.id, "titulo": d.titulo, "descricao": d.descricao,
            "dias_restantes": _dias(d.data_fim - ref) if situacao == "ativo" else None,
            "comeca_em_dias": _dias(d.data_inicio - ref) if situacao == "proximo" else None,
            "membros_participando": len(d.participacoes), "total_membros": total,
            "tags": [d.categoria, _rotulo_duracao(d)], "xp": d.xp_recompensa, "situacao": situacao, "icone": d.icone or "trofeu",
            "participando": minha is not None, "meu_progresso": minha.progresso if minha else 0, "meta": d.meta_checkins,
        }

    itens = [(d, item(d)) for d in desafios]
    ativos = [(d, i) for d, i in itens if i["situacao"] == "ativo"]
    # Destaque ("Desafio da semana" no Figma): o ativo com mais participantes; empate → o que termina antes.
    destaque = min(ativos, key=lambda x: (-len(x[0].participacoes), x[0].data_fim), default=None)
    progresso = participantes = None
    if destaque:
        d, i = destaque
        progresso = {"pct": round(len(d.participacoes) / total * 100) if total else 0, "membros": len(d.participacoes), "total": total, "xp": d.xp_recompensa, "dias_restantes": i["dias_restantes"] or 0}
        ordem = sorted(d.participacoes, key=lambda p: (-p.progresso, p.entrou_em))
        participantes = [{"posicao": n + 1, "nome": p.usuario.nome_exibicao, "foto_perfil": p.usuario.foto_perfil} for n, p in enumerate(ordem)]
    return {
        "destaque": destaque[1] if destaque else None,
        "ativos": [i for _, i in ativos],
        "proximos": sorted((i for _, i in itens if i["situacao"] == "proximo"), key=lambda i: i["comeca_em_dias"]),
        "historico": [i for _, i in itens if i["situacao"] in ("concluido", "nao-concluido")][:HISTORICO_LIMITE],
        "progresso_guilda": progresso,
        "participantes": participantes or [],
        "pode_criar": vinculo.papel in PAPEIS_GESTORES,
    }
