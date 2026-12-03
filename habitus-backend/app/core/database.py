"""Conexão com o SQLite (RNF04) — componente "SQLite Banco de Dados" do diagrama de componentes.

O esquema NÃO é criado pelo SQLAlchemy: vem de app/banco/schema.sql (ver init_db).
"""
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    kwargs = {}
    if url.startswith("sqlite"):
        # A API atende requisições simultâneas (RNF05): cada requisição roda em uma thread.
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 15}  # espera até 15 s por um lock de escrita
        arquivo = make_url(url).database
        if arquivo and arquivo != ":memory:":
            Path(arquivo).parent.mkdir(parents=True, exist_ok=True)  # cria dados/ na primeira execução
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _pragmas(conn, _):  # noqa: ANN001
            cur = conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")  # SQLite não aplica FKs (nem CASCADE) por padrão
            cur.execute("PRAGMA journal_mode=WAL")  # leituras não bloqueiam a escrita
            cur.execute("PRAGMA synchronous=NORMAL")  # seguro com WAL e bem mais rápido
            cur.close()

    return engine


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(eng=None) -> str:
    """Cria o banco (schema.sql + migrações) ou aplica as migrações que faltam, com backup automático antes."""
    from app.banco import aplicar_schema
    from app.core.config import RAIZ

    if eng is not None:
        return aplicar_schema(eng)
    return aplicar_schema(engine, pasta_backup=RAIZ / "backups")
