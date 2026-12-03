"""Criar, listar e marcar notificações; preferências por tipo (tela Configurações › Notificações)."""
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.auth.models import Usuario
from app.modules.notificacoes.models import Notificacao, PreferenciasNotificacao
from app.modules.notificacoes.schemas import PreferenciasIO

# tipo da notificação (tela Notificações) → chave da preferência (tela Configurações).
# "Níveis" é controlado pelo interruptor "Progresso e níveis".
PREFERENCIA_DO_TIPO = {"Tarefas": "tarefas", "Níveis": "progresso", "Conquistas": "conquistas", "Desafios": "desafios", "Guilda": "guilda", "Sistema": "sistema"}
LIMITE_LISTA = 50


def preferencias(db: Session, usuario_id: int) -> PreferenciasNotificacao:
    """Sem linha gravada = tudo ligado (padrão da tela)."""
    return db.get(PreferenciasNotificacao, usuario_id) or PreferenciasNotificacao(usuario_id=usuario_id, tarefas=True, progresso=True, conquistas=True, desafios=True, guilda=True, sistema=True)


def salvar_preferencias(db: Session, usuario: Usuario, dados: PreferenciasIO) -> PreferenciasNotificacao:
    p = db.get(PreferenciasNotificacao, usuario.id)
    if p is None:
        p = PreferenciasNotificacao(usuario_id=usuario.id)
        db.add(p)
    for campo, valor in dados.model_dump().items():
        setattr(p, campo, valor)
    db.commit()
    return p


def notificar(
    db: Session,
    usuario_id: int,
    tipo: str,
    titulo: str,
    texto: str = "",
    acao: tuple[str, str] | None = None,
    xp: float | None = None,
    xp_guilda: bool = False,
) -> Notificacao | None:
    """Cria a notificação se o usuário não desligou esse tipo. NÃO faz commit (quem chama controla a transação)."""
    if not getattr(preferencias(db, usuario_id), PREFERENCIA_DO_TIPO[tipo]):
        return None
    n = Notificacao(
        usuario_id=usuario_id, tipo=tipo, titulo=titulo[:120], texto=texto[:300],
        acao_rotulo=acao[0] if acao else None, acao_rota=acao[1] if acao else None, xp=xp, xp_guilda=xp_guilda,
    )
    db.add(n)
    return n


def notificar_varios(db: Session, usuario_ids: list[int], tipo: str, titulo: str, texto: str = "", **kw) -> int:
    return sum(1 for uid in usuario_ids if notificar(db, uid, tipo, titulo, texto, **kw))


def listar(db: Session, usuario: Usuario) -> list[Notificacao]:
    return list(db.scalars(select(Notificacao).where(Notificacao.usuario_id == usuario.id).order_by(Notificacao.criada_em.desc(), Notificacao.id.desc()).limit(LIMITE_LISTA)))


def marcar_todas_lidas(db: Session, usuario: Usuario) -> int:
    r = db.execute(update(Notificacao).where(Notificacao.usuario_id == usuario.id, Notificacao.lida.is_(False)).values(lida=True))
    db.commit()
    return r.rowcount or 0
