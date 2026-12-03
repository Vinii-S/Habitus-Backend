"""Conquistas (tela "Conquistas" do Figma) e painel de Progresso (tela "Progresso e Níveis").

Os números do usuário (check-ins, sequência, desafios) NÃO são calculados aqui: vêm prontos em `Estatisticas`,
montadas pela Validação (que lê check-ins e desafios). Assim este módulo não depende de VALID — o diagrama
de componentes só tem a seta VALID → GAME.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.tempo import agora, data_extenso_curto
from app.modules.auth.models import Usuario
from app.modules.gamificacao import regras
from app.modules.gamificacao.models import Conquista, ConquistaUsuario, EventoXp
from app.modules.gamificacao.service import conceder_xp

CATEGORIAS_CONQUISTA = ["Tarefa", "Consistência", "Guilda", "Desafio", "Especial"]


@dataclass
class Estatisticas:
    checkins_total: int = 0
    melhor_sequencia: int = 0
    sequencia_atual: int = 0
    por_categoria: dict[str, int] = field(default_factory=dict)
    desafios_participados: int = 0
    desafios_concluidos: int = 0


def progresso_de(c: Conquista, e: Estatisticas) -> int:
    valor = {
        "checkins_total": e.checkins_total,
        "sequencia": e.melhor_sequencia,
        "checkins_categoria": e.por_categoria.get(c.parametro or "", 0),
        "desafios_participados": e.desafios_participados,
        "desafios_concluidos": e.desafios_concluidos,
    }[c.criterio]
    return min(valor, c.meta)


def avaliar(db: Session, usuario: Usuario, e: Estatisticas) -> list[Conquista]:
    """Desbloqueia o que o usuário alcançou e paga o XP de cada conquista uma vez. NÃO faz commit."""
    ja = set(db.scalars(select(ConquistaUsuario.conquista_id).where(ConquistaUsuario.usuario_id == usuario.id)))
    novas = [c for c in db.scalars(select(Conquista).order_by(Conquista.id)) if c.id not in ja and progresso_de(c, e) >= c.meta]
    for c in novas:
        db.add(ConquistaUsuario(conquista_id=c.id, usuario_id=usuario.id))
        conceder_xp(db, usuario, float(c.xp), "conquista", c.id)
    if novas:
        db.flush()
    return novas


def _item(c: Conquista, e: Estatisticas, desbloqueio: datetime | None) -> dict:
    atual = progresso_de(c, e)
    estado = "desbloqueada" if desbloqueio else ("em-progresso" if atual > 0 else "bloqueada")
    return {
        "id": c.id, "titulo": c.titulo, "descricao": c.descricao, "categoria": c.categoria, "estado": estado,
        "progresso": {"atual": c.meta if desbloqueio else atual, "total": c.meta}, "xp": c.xp,
        "desbloqueada_em": data_extenso_curto(desbloqueio) if desbloqueio else None, "icone": c.icone or "estrela",
    }


def painel_conquistas(db: Session, usuario: Usuario, e: Estatisticas) -> dict:
    catalogo = list(db.scalars(select(Conquista).order_by(Conquista.id)))
    feitas = dict(db.execute(select(ConquistaUsuario.conquista_id, ConquistaUsuario.desbloqueada_em).where(ConquistaUsuario.usuario_id == usuario.id)).all())
    itens = [_item(c, e, feitas.get(c.id)) for c in catalogo]
    recente_id = max(feitas, key=lambda k: feitas[k]) if feitas else None
    return {
        "desbloqueadas": len(feitas),
        "total": len(catalogo),
        "por_categoria": {cat: sum(1 for c in catalogo if c.categoria == cat) for cat in CATEGORIAS_CONQUISTA},
        "recente": next((i for i in itens if i["id"] == recente_id), None),
        "itens": itens,
    }


def painel_progresso(db: Session, usuario: Usuario, e: Estatisticas, ref: datetime | None = None) -> dict:
    """Tela "Progresso e Níveis" (funcionalidade 10: Dashboard de Estatísticas)."""
    ref = ref or agora()
    p = usuario.personagem
    conquistas_feitas = db.scalar(select(func.count()).select_from(ConquistaUsuario).where(ConquistaUsuario.usuario_id == usuario.id)) or 0
    total_conquistas = db.scalar(select(func.count()).select_from(Conquista)) or 0

    # Evolução de XP: XP ACUMULADO ao fim de cada ponto, nos últimos 30 dias (7 pontos, como no Figma).
    inicio = ref - timedelta(days=30)
    antes = db.scalar(select(func.coalesce(func.sum(EventoXp.xp), 0.0)).where(EventoXp.usuario_id == usuario.id, EventoXp.data < inicio)) or 0.0
    eventos = db.execute(select(EventoXp.data, EventoXp.xp).where(EventoXp.usuario_id == usuario.id, EventoXp.data >= inicio).order_by(EventoXp.data)).all()
    pontos = []
    for i in range(7):
        corte = inicio + timedelta(days=5 * i) if i < 6 else ref
        pontos.append({"data": f"{corte.day:02d}/{corte.month:02d}", "xp": round(antes + sum(x for d, x in eventos if d <= corte), 1)})

    total_ck = sum(e.por_categoria.values()) or 0
    distribuicao = sorted(
        ({"rotulo": cat, "pct": round(n / total_ck * 100)} for cat, n in e.por_categoria.items() if n),
        key=lambda d: -d["pct"],
    ) if total_ck else []

    proximo = p.nivel + 1
    return {
        "nivel": p.nivel,
        "titulo_nivel": regras.titulo_do_nivel(p.nivel),
        "xp_atual": p.xp_atual,
        "xp_proximo_nivel": p.xp_proximo_nivel,
        "proximo_nivel": {"nivel": proximo, "titulo": regras.titulo_do_nivel(proximo), "frase": regras.frase_do_nivel(proximo), "beneficios": regras.BENEFICIOS_POR_NIVEL.get(proximo, [])},
        "totais": {"xp_total": p.xp_atual, "tarefas_concluidas": e.checkins_total, "dias_sequencia": e.sequencia_atual, "conquistas": conquistas_feitas},
        "jornada": [{"nivel": n, "titulo": t, "descricao": f, "alcancado": p.nivel >= n} for n, t, f in regras.JORNADA],
        "evolucao_xp": pontos,
        "distribuicao": distribuicao,
        # PROVISÓRIO: o Figma mostra 4 "Metas do nível" sem regra; aqui só as duas que o sistema mede.
        "metas_do_nivel": [
            {"texto": f"Alcançar {int(p.xp_proximo_nivel):,} XP".replace(",", "."), "atual": int(p.xp_atual), "total": int(p.xp_proximo_nivel)},
            {"texto": "Desbloquear conquistas", "atual": conquistas_feitas, "total": total_conquistas},
        ],
    }
