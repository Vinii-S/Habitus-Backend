"""Rotas do componente [Autenticacao e Gestao de Usuarios]. Caminhos = src/api/endpoints.ts do frontend."""
from typing import Literal

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.imagens import validar_imagem
from app.core.security import criar_token
from app.core.storage import ArmazenamentoMidia, get_storage
from app.modules.auth import service
from app.modules.auth.deps import usuario_atual
from app.modules.auth.models import Usuario
from app.modules.auth.schemas import (
    AmigoIn,
    CadastroIn,
    LoginIn,
    PerfilResumoOut,
    PerfilUpdateIn,
    SessaoOut,
    UsuarioOut,
)

router = APIRouter(tags=["auth e usuários"])


@router.post("/auth/cadastro", response_model=SessaoOut, status_code=201)  # RF01 / "Criar Conta"
def cadastro(dados: CadastroIn, db: Session = Depends(get_db)):
    u = service.criar_conta(db, dados)
    return SessaoOut(token=criar_token(u.id), usuario=UsuarioOut.model_validate(u))


@router.post("/auth/login", response_model=SessaoOut)  # RF01 / "Fazer Login"
def login(dados: LoginIn, db: Session = Depends(get_db)):
    u = service.autenticar(db, dados.email, dados.senha)
    return SessaoOut(token=criar_token(u.id), usuario=UsuarioOut.model_validate(u))


@router.get("/perfil/resumo", response_model=PerfilResumoOut)  # Sidebar do Figma
def perfil_resumo(u: Usuario = Depends(usuario_atual)):
    return PerfilResumoOut(usuario=UsuarioOut.model_validate(u), personagem=u.personagem)


@router.get("/perfil", response_model=UsuarioOut)  # RF04
def obter_perfil(u: Usuario = Depends(usuario_atual)):
    return u


@router.patch("/perfil", response_model=UsuarioOut)  # RF04
def atualizar_perfil(dados: PerfilUpdateIn, u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    return service.atualizar_perfil(db, u, dados)


TipoImagem = Literal["perfil", "capa"]


@router.put("/perfil/imagens/{tipo}", response_model=UsuarioOut)  # [DC] fotoPerfil/fotoCapa · Figma: "+" no avatar e "Alterar capa"
def enviar_imagem(
    tipo: TipoImagem,
    imagem: UploadFile = File(...),
    u: Usuario = Depends(usuario_atual),
    db: Session = Depends(get_db),
    storage: ArmazenamentoMidia = Depends(get_storage),
):
    """multipart/form-data, campo `imagem`. Mesmas regras da prova de conclusão (JPG/PNG, até 10 MB — RNF06
    aplicado por analogia; a documentação não define limite para fotos de perfil)."""
    conteudo = imagem.file.read(settings.prova_tamanho_max_bytes + 1)
    ext = validar_imagem(conteudo, imagem.content_type)
    nova = storage.salvar(conteudo, ext, tipo)
    try:
        anterior = service.definir_imagem(db, u, tipo, nova)
    except Exception:
        db.rollback()
        storage.remover(nova)  # banco falhou: não deixa a foto nova órfã
        raise
    if anterior:
        _remover_seguro(storage, anterior)  # só depois do commit: a foto antiga nunca some antes da nova valer
    return u


@router.delete("/perfil/imagens/{tipo}", response_model=UsuarioOut)  # volta ao avatar/capa padrão ([REL §10])
def remover_imagem(tipo: TipoImagem, u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db), storage: ArmazenamentoMidia = Depends(get_storage)):
    anterior = service.definir_imagem(db, u, tipo, None)
    if anterior:
        _remover_seguro(storage, anterior)
    return u


def _remover_seguro(storage: ArmazenamentoMidia, url: str) -> None:
    try:
        storage.remover(url)
    except (ValueError, OSError):
        pass  # URL antiga fora da pasta de mídia ou arquivo travado: não impede a troca


@router.post("/amigos", response_model=UsuarioOut, status_code=201)  # [DCU] "Adicionar Amigos" (sem tela no Figma)
def adicionar_amigo(dados: AmigoIn, u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    return service.adicionar_amigo(db, u, dados.nome_exibicao)


@router.get("/amigos", response_model=list[UsuarioOut])
def listar_amigos(u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    return service.listar_amigos(db, u)
