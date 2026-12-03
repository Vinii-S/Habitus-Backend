from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.tempo import agora


class Notificacao(Base):
    __tablename__ = "notificacao"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"))
    tipo: Mapped[str] = mapped_column(String(20))  # Tarefas | Guilda | Conquistas | Níveis | Desafios | Sistema
    titulo: Mapped[str] = mapped_column(String(120))
    texto: Mapped[str] = mapped_column(String(300), default="")
    criada_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    lida: Mapped[bool] = mapped_column(Boolean, default=False)
    acao_rotulo: Mapped[str | None] = mapped_column(String(40))
    acao_rota: Mapped[str | None] = mapped_column(String(80))  # só rota interna ("/progresso")
    xp: Mapped[float | None] = mapped_column(Float)
    xp_guilda: Mapped[bool] = mapped_column(Boolean, default=False)


class PreferenciasNotificacao(Base):
    __tablename__ = "preferencias_notificacao"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True)
    tarefas: Mapped[bool] = mapped_column(Boolean, default=True)
    progresso: Mapped[bool] = mapped_column(Boolean, default=True)
    conquistas: Mapped[bool] = mapped_column(Boolean, default=True)
    desafios: Mapped[bool] = mapped_column(Boolean, default=True)
    guilda: Mapped[bool] = mapped_column(Boolean, default=True)
    sistema: Mapped[bool] = mapped_column(Boolean, default=True)
