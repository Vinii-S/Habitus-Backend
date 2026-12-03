"""Rotas de Desafios da guilda (tela "Desafios da guilda" do Figma)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import eventos
from app.core.database import get_db
from app.modules.auth.deps import usuario_atual
from app.modules.auth.models import Usuario
from app.modules.gamificacao import conquistas
from app.modules.grupos import desafios
from app.modules.grupos.schemas import CriarDesafioIn, PainelDesafiosOut
from app.modules.validacao import service as validacao

router = APIRouter(tags=["desafios"])


@router.get("/desafios", response_model=PainelDesafiosOut)
def painel(u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    return desafios.painel(db, u)


@router.post("/desafios", response_model=PainelDesafiosOut, status_code=201)  # botão "+ Criar desafio" (Líder/Admin)
def criar(dados: CriarDesafioIn, u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    d = desafios.criar(db, u, dados.titulo, dados.descricao, dados.categoria, dados.meta, dados.duracao_dias, dados.comeca_em, dados.icone)
    eventos.novo_desafio(db, u, d)
    db.commit()
    return desafios.painel(db, u)


@router.post("/desafios/{desafio_id}/participar", response_model=PainelDesafiosOut)  # botão "Participar do desafio"
def participar(desafio_id: int, u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    desafios.participar(db, u, desafio_id)
    # Participar pode desbloquear "Trabalho em equipe" (participe de N desafios).
    novas = conquistas.avaliar(db, u, validacao.estatisticas_usuario(db, u))
    eventos.conquistas_novas(db, u, novas)
    db.commit()
    return desafios.painel(db, u)
