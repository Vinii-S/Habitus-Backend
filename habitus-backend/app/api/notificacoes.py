"""Rotas de Notificações e Preferências (telas "Notificações" e "Configurações" do Figma)."""
from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.tempo import agora
from app.modules.auth.deps import usuario_atual
from app.modules.auth.models import Usuario
from app.modules.notificacoes import service
from app.modules.notificacoes.models import Notificacao
from app.modules.notificacoes.schemas import AcaoOut, NotificacaoOut, PreferenciasIO, XpOut

router = APIRouter(tags=["notificações"])


def quando(n: Notificacao) -> str:
    """"há 5 minutos", "há 2 horas", "há 1 dia" — formato da tela."""
    s = max(0, int((agora() - n.criada_em).total_seconds()))
    if s < 60:
        return "agora"
    for limite, divisor, sing, plur in ((3600, 60, "minuto", "minutos"), (86400, 3600, "hora", "horas"), (10**12, 86400, "dia", "dias")):
        if s < limite:
            v = s // divisor
            return f"há {v} {sing if v == 1 else plur}"
    return ""


def _out(n: Notificacao) -> NotificacaoOut:
    return NotificacaoOut(
        id=n.id, tipo=n.tipo, titulo=n.titulo, texto=n.texto, quando=quando(n), lida=n.lida,
        acao=AcaoOut(rotulo=n.acao_rotulo, to=n.acao_rota) if n.acao_rotulo and n.acao_rota else None,
        xp=XpOut(valor=n.xp, guilda=n.xp_guilda) if n.xp else None,
    )


@router.get("/notificacoes", response_model=list[NotificacaoOut])
def listar(u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    return [_out(n) for n in service.listar(db, u)]


@router.post("/notificacoes/ler-todas", status_code=204)
def ler_todas(u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    service.marcar_todas_lidas(db, u)
    return Response(status_code=204)


@router.get("/configuracoes/notificacoes", response_model=PreferenciasIO)
def obter_preferencias(u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    return service.preferencias(db, u.id)


@router.put("/configuracoes/notificacoes", response_model=PreferenciasIO)
def salvar_preferencias(dados: PreferenciasIO, u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    return service.salvar_preferencias(db, u, dados)
