"""Quando o sistema avisa o usuário (notificações). Textos baseados nos exemplos da tela "Notificações" do Figma.

Fica no gateway porque envolve vários módulos (validação, grupos, gamificação) e o módulo de notificações não
existe no diagrama de componentes: assim nenhum módulo de negócio passa a depender dele.
Nenhuma função aqui faz commit — quem chama confirma tudo junto.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import Usuario
from app.modules.gamificacao import regras
from app.modules.gamificacao.models import Conquista
from app.modules.grupos.models import Desafio, MembroGrupo
from app.modules.notificacoes.service import notificar, notificar_varios
from app.modules.validacao.service import ResultadoCheckIn


def _outros_membros(db: Session, grupo_id: int, exceto: int) -> list[int]:
    return list(db.scalars(select(MembroGrupo.usuario_id).where(MembroGrupo.grupo_id == grupo_id, MembroGrupo.usuario_id != exceto)))


def apos_checkin(db: Session, u: Usuario, nome_atividade: str, r: ResultadoCheckIn) -> None:
    notificar(db, u.id, "Tarefas", "Tarefa concluída!", f"Ótimo trabalho! Você concluiu a tarefa “{nome_atividade}”.", xp=r.xp_ganho)
    for c in r.desafios_concluidos:
        notificar(db, u.id, "Desafios", "Desafio concluído!", f"Você concluiu o desafio “{c.desafio.titulo}”.", acao=("Ver desafios", "/desafios"), xp=c.xp)
    conquistas_novas(db, u, r.conquistas_novas)
    if r.subiu_de_nivel and r.novo_nivel:
        notificar(db, u.id, "Níveis", "Você subiu de nível!", f"Você agora é Nível {r.novo_nivel} - {regras.titulo_do_nivel(r.novo_nivel)}.", acao=("Ver meu progresso", "/progresso"))


def conquistas_novas(db: Session, u: Usuario, novas: list[Conquista]) -> None:
    for c in novas:
        notificar(db, u.id, "Conquistas", "Parabéns! Você desbloqueou uma nova conquista!", f"{c.titulo} - {c.descricao}", acao=("Ver conquistas", "/conquistas"), xp=c.xp)


def novo_membro(db: Session, u: Usuario, grupo_id: int, nome_grupo: str) -> None:
    notificar_varios(db, _outros_membros(db, grupo_id, u.id), "Guilda", "Novo membro na guilda!", f"{u.nome_exibicao} entrou na guilda {nome_grupo}.", acao=("Ver guilda", "/guilda"))


def nova_mensagem(db: Session, u: Usuario, grupo_id: int, texto: str) -> None:
    resumo = texto if len(texto) <= 80 else texto[:77] + "…"
    notificar_varios(db, _outros_membros(db, grupo_id, u.id), "Guilda", "Nova mensagem da guilda", f"{u.nome_exibicao}: “{resumo}”", acao=("Ver guilda", "/guilda"))


def novo_desafio(db: Session, u: Usuario, d: Desafio) -> None:
    notificar_varios(db, _outros_membros(db, d.grupo_id, u.id), "Desafios", "Novo desafio disponível!", f"Participe do desafio “{d.titulo}” e ganhe +{d.xp_recompensa} XP.", acao=("Ver desafios", "/desafios"))
