"""Entrada da API. Rodar:  uvicorn app.main:app --reload   (documentação interativa em /docs)

Na inicialização: valida a configuração, cria/confere o banco (app/banco/schema.sql) e monta a pasta de mídia.
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from app.api import atividades, auth, desafios, gamificacao, grupos, notificacoes
from app.core.config import settings
from app.core.database import init_db
from app.core.erros import ErroDominio
from app.core.storage import PREFIXO_URL

log = logging.getLogger("habitus")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validar()
    log.info("banco %s: %s", settings.database_url, init_db())
    tarefa = None
    if settings.scheduler_ativo:
        from app.modules.automacoes.scheduler import loop

        tarefa = asyncio.create_task(loop())
    yield
    if tarefa:
        tarefa.cancel()


def create_app() -> FastAPI:
    app = FastAPI(title="Habitus API", version="0.2.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,  # o frontend Vite (http://localhost:5173)
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ErroDominio)
    async def _erro_dominio(_: Request, exc: ErroDominio):
        return JSONResponse({"detail": exc.mensagem}, status_code=exc.status)

    @app.exception_handler(IntegrityError)
    async def _integridade(_: Request, exc: IntegrityError):
        """Rede de segurança: uma restrição do schema.sql barrou a escrita (ex.: duas requisições simultâneas).
        Responde 409/422 em vez de 500. Os serviços tratam os casos conhecidos com mensagens específicas."""
        violou_check = "CHECK constraint" in str(exc.orig)
        return JSONResponse(
            {"detail": "Dados inválidos." if violou_check else "Conflito com dados já existentes."},
            status_code=422 if violou_check else 409,
        )

    @app.middleware("http")
    async def _cabecalhos_midia(request: Request, call_next):
        resposta = await call_next(request)
        if request.url.path.startswith(PREFIXO_URL + "/"):
            resposta.headers["X-Content-Type-Options"] = "nosniff"  # navegador não "adivinha" outro tipo
            resposta.headers["Cache-Control"] = "private, max-age=86400"  # nome é único: o conteúdo nunca muda
        return resposta

    for r in (auth.router, atividades.router, grupos.router, desafios.router, gamificacao.router, notificacoes.router):
        app.include_router(r)

    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    app.mount(PREFIXO_URL, StaticFiles(directory=settings.uploads_dir), name="midia")

    @app.get("/saude", tags=["infra"])
    def saude():
        return {"status": "ok"}

    return app


app = create_app()
