from datetime import date, datetime

from pydantic import Field

from app.core.catalogos import Categoria
from app.core.schemas import CamelModel


class UsuarioResumoOut(CamelModel):
    id: int
    nome_exibicao: str
    foto_perfil: str | None = None


class GrupoOut(CamelModel):
    id: int
    nome: str
    descricao: str
    codigo_convite: str | None = None  # só aparece para quem é membro
    nivel_grupo: int
    categorias: list[str]
    total_membros: int
    xp_total: float
    xp_proximo_nivel: float | None = None
    icone: str


class MembroOut(CamelModel):
    id: int
    papel: str
    data_entrada: datetime | None = None
    pontuacao_semanal: float
    usuario: UsuarioResumoOut


class PostagemOut(CamelModel):
    id: int
    conteudo_texto: str
    data_postagem: datetime
    tipo_evento: str
    autor: UsuarioResumoOut
    curtidas: int | None = None  # existe no Figma (♥/💬), mas não no DC → não implementado
    comentarios: int | None = None


class NivelGuildaOut(CamelModel):
    nivel: int
    xp_necessario: int


class ContribuicaoOut(CamelModel):
    xp: float
    meta: float


class EstatisticasGuildaOut(CamelModel):
    tarefas_concluidas_semana: int
    dias_sequencia: int
    membros_ativos_semana: int
    xp_total: float


class DetalheGuildaOut(CamelModel):
    grupo: GrupoOut
    membros: list[MembroOut]
    minha_contribuicao: ContribuicaoOut
    niveis: list[NivelGuildaOut]
    estatisticas: EstatisticasGuildaOut
    desafios_ativos: list[dict] = []  # entidade Desafio não existe no DC


class DesafioOut(CamelModel):
    id: int
    titulo: str
    descricao: str
    dias_restantes: int | None = None
    comeca_em_dias: int | None = None
    membros_participando: int
    total_membros: int
    tags: list[str]
    xp: int
    situacao: str
    icone: str
    participando: bool
    meu_progresso: int
    meta: int


class ProgressoGuildaOut(CamelModel):
    pct: int
    membros: int
    total: int
    xp: int
    dias_restantes: int


class ParticipanteOut(CamelModel):
    posicao: int
    nome: str
    foto_perfil: str | None = None


class PainelDesafiosOut(CamelModel):
    destaque: DesafioOut | None = None
    ativos: list[DesafioOut]
    proximos: list[DesafioOut]
    historico: list[DesafioOut]
    progresso_guilda: ProgressoGuildaOut | None = None
    participantes: list[ParticipanteOut]
    pode_criar: bool


class CriarDesafioIn(CamelModel):
    titulo: str = Field(min_length=1, max_length=80)
    descricao: str = Field(default="", max_length=300)
    categoria: Categoria
    meta: int = Field(ge=1, le=100, description="check-ins da categoria para concluir")
    duracao_dias: int = Field(default=7, ge=1, le=30)
    comeca_em: date | None = None
    icone: str | None = Field(default=None, max_length=40)


class CriarGrupoIn(CamelModel):
    nome: str = Field(min_length=1, max_length=60)
    descricao: str = Field(default="", max_length=300)
    categorias: list[Categoria] = []
    icone: str | None = Field(default=None, max_length=40)


class EntrarGrupoIn(CamelModel):
    codigo_convite: str = Field(min_length=1, max_length=12)


class PublicarIn(CamelModel):
    conteudo_texto: str = Field(min_length=1, max_length=500)
