"""Criação, migração, diagnóstico e backup do banco SQLite.

Esquema = app/banco/schema.sql (versão 1, base)  +  app/banco/migracoes/NNN_*.sql (versões 2, 3, …).
Cada migração termina com `PRAGMA user_version = NNN` dentro da própria transação: ou aplica inteira, ou nada.

Regras de inicialização (aplicar_schema):
  * banco vazio                         → schema.sql e depois todas as migrações
  * banco numa versão anterior          → backup automático do arquivo e depois as migrações que faltam
  * banco na versão esperada            → não faz nada
  * banco sem versão com tabelas / versão mais nova que o código → ERRO (nunca altera dados por conta própria)
"""
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import Engine

SCHEMA_SQL = Path(__file__).with_name("schema.sql")
MIGRACOES = sorted(Path(__file__).with_name("migracoes").glob("[0-9][0-9][0-9]_*.sql"))
VERSAO_SCHEMA = max([1] + [int(m.name[:3]) for m in MIGRACOES])


class EsquemaIncompativel(RuntimeError):
    pass


def caminho_arquivo(engine: Engine) -> Path | None:
    db = engine.url.database
    return Path(db) if db and db != ":memory:" else None


def versao(engine: Engine) -> int:
    with engine.connect() as c:
        return int(c.exec_driver_sql("PRAGMA user_version").scalar() or 0)


def tabelas(engine: Engine) -> list[str]:
    with engine.connect() as c:
        return [r[0] for r in c.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def _executar(engine: Engine, arquivo: Path, versao_esperada: int) -> None:
    raw = engine.raw_connection()
    try:
        raw.driver_connection.executescript(arquivo.read_text(encoding="utf-8"))
    finally:
        raw.close()
    if versao(engine) != versao_esperada:
        raise EsquemaIncompativel(f"{arquivo.name} não registrou a versão {versao_esperada} (PRAGMA user_version).")


def _copia_seguranca(engine: Engine, pasta: Path, v: int) -> Path | None:
    origem = caminho_arquivo(engine)
    if origem is None or not origem.exists():
        return None
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"pre-migracao-v{v}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.db"
    with sqlite3.connect(origem) as src, sqlite3.connect(destino) as dst:
        src.backup(dst)
    return destino


def aplicar_schema(engine: Engine, pasta_backup: Path | None = None) -> str:
    v = versao(engine)
    if v == 0:
        if tabelas(engine):
            raise EsquemaIncompativel(
                "O banco tem tabelas mas não tem versão de esquema (provavelmente foi criado por uma versão antiga do esqueleto). "
                "Rode `python -m app.banco recriar --sim` (o arquivo atual é MOVIDO para backups/, não apagado)."
            )
        _executar(engine, SCHEMA_SQL, 1)
        for m in MIGRACOES:
            _executar(engine, m, int(m.name[:3]))
        return "criado"
    if v > VERSAO_SCHEMA:
        raise EsquemaIncompativel(f"Banco na versão {v}, mais nova que a do código ({VERSAO_SCHEMA}). Atualize o código.")
    pendentes = [m for m in MIGRACOES if int(m.name[:3]) > v]
    if not pendentes:
        return "atual"
    if pasta_backup is not None:
        _copia_seguranca(engine, pasta_backup, v)  # antes de mexer em banco com dados, guarda uma cópia
    for m in pendentes:
        _executar(engine, m, int(m.name[:3]))
    return f"migrado da versão {v} para {VERSAO_SCHEMA}"


def diagnostico(engine: Engine, pasta_midia: Path) -> dict:
    info: dict = {"arquivo": str(caminho_arquivo(engine) or ":memory:"), "versao_esquema": versao(engine), "versao_esperada": VERSAO_SCHEMA}
    with engine.connect() as c:
        info["journal_mode"] = c.exec_driver_sql("PRAGMA journal_mode").scalar()
        info["foreign_keys"] = bool(c.exec_driver_sql("PRAGMA foreign_keys").scalar())
        info["integridade"] = c.exec_driver_sql("PRAGMA integrity_check").scalar()
        info["linhas"] = {t: c.exec_driver_sql(f'SELECT count(*) FROM "{t}"').scalar() for t in tabelas(engine)}
    arq = caminho_arquivo(engine)
    info["tamanho_banco_bytes"] = arq.stat().st_size if arq and arq.exists() else 0
    imagens = [p for p in pasta_midia.rglob("*") if p.is_file()] if pasta_midia.exists() else []
    info["midia"] = {"pasta": str(pasta_midia), "arquivos": len(imagens), "bytes": sum(p.stat().st_size for p in imagens)}
    return info


def backup(engine: Engine, pasta_midia: Path, destino: Path) -> Path:
    """Cópia consistente mesmo com a API rodando (API de backup do SQLite) + cópia da pasta de imagens.
    Banco e imagens precisam ser copiados JUNTOS: o banco guarda só o caminho das fotos."""
    origem = caminho_arquivo(engine)
    if origem is None or not origem.exists():
        raise FileNotFoundError("Banco não encontrado. Rode `python -m app.banco criar` primeiro.")
    carimbo = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    pasta = destino / f"habitus-{carimbo}"
    pasta.mkdir(parents=True, exist_ok=False)
    with sqlite3.connect(origem) as src, sqlite3.connect(pasta / "habitus.db") as dst:
        src.backup(dst)
    if pasta_midia.exists():
        shutil.copytree(pasta_midia, pasta / "midia")
    return pasta


def mover_para_backup(engine: Engine, destino: Path) -> Path | None:
    """Usado por `recriar`: tira o banco atual do lugar SEM apagar (inclui os arquivos -wal e -shm)."""
    origem = caminho_arquivo(engine)
    if origem is None or not origem.exists():
        return None
    engine.dispose()
    carimbo = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    destino.mkdir(parents=True, exist_ok=True)
    alvo = destino / f"habitus-substituido-{carimbo}.db"
    shutil.move(str(origem), alvo)
    for sufixo in ("-wal", "-shm"):
        extra = origem.with_name(origem.name + sufixo)
        if extra.exists():
            shutil.move(str(extra), alvo.with_name(alvo.name + sufixo))
    return alvo
