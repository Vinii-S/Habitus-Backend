from typing import Literal

from app.core.schemas import CamelModel

TipoNotificacao = Literal["Tarefas", "Guilda", "Conquistas", "Níveis", "Desafios", "Sistema"]


class AcaoOut(CamelModel):
    rotulo: str
    to: str


class XpOut(CamelModel):
    valor: float
    guilda: bool = False


class NotificacaoOut(CamelModel):
    id: int
    tipo: TipoNotificacao
    titulo: str
    texto: str
    quando: str
    lida: bool
    acao: AcaoOut | None = None
    xp: XpOut | None = None


class PreferenciasIO(CamelModel):
    tarefas: bool
    progresso: bool
    conquistas: bool
    desafios: bool
    guilda: bool
    sistema: bool
