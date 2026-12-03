"""Respostas de Conquistas e Progresso — mesmo formato dos tipos do frontend (src/types/domain.ts)."""
from app.core.schemas import CamelModel


class ProgressoOut(CamelModel):
    atual: int
    total: int


class ConquistaOut(CamelModel):
    id: int
    titulo: str
    descricao: str
    categoria: str
    estado: str
    progresso: ProgressoOut
    xp: int
    desbloqueada_em: str | None = None
    icone: str


class PainelConquistasOut(CamelModel):
    desbloqueadas: int
    total: int
    por_categoria: dict[str, int]
    recente: ConquistaOut | None = None
    itens: list[ConquistaOut]


class ProximoNivelOut(CamelModel):
    nivel: int
    titulo: str
    frase: str
    beneficios: list[str]


class TotaisOut(CamelModel):
    xp_total: float
    tarefas_concluidas: int
    dias_sequencia: int
    conquistas: int


class JornadaOut(CamelModel):
    nivel: int
    titulo: str
    descricao: str
    alcancado: bool


class PontoXpOut(CamelModel):
    data: str
    xp: float


class FatiaOut(CamelModel):
    rotulo: str
    pct: int


class MetaOut(CamelModel):
    texto: str
    atual: int
    total: int


class PainelProgressoOut(CamelModel):
    nivel: int
    titulo_nivel: str
    xp_atual: float
    xp_proximo_nivel: float
    proximo_nivel: ProximoNivelOut
    totais: TotaisOut
    jornada: list[JornadaOut]
    evolucao_xp: list[PontoXpOut]
    distribuicao: list[FatiaOut]
    metas_do_nivel: list[MetaOut]
