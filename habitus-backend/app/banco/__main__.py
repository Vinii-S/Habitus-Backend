"""Linha de comando do banco.

  python -m app.banco criar [--seed]   cria o banco a partir de schema.sql (não mexe em banco já criado)
  python -m app.banco status           versão, integridade, linhas por tabela, imagens
  python -m app.banco seed             carrega o catálogo da Loja (8 itens da tela do Figma)
  python -m app.banco backup [--destino PASTA]   cópia consistente do banco + imagens
  python -m app.banco recriar --sim    MOVE o banco atual para backups/ e cria um novo vazio
  python -m app.banco gerar-chave      gera um valor para HABITUS_SECRET_KEY
"""
import argparse
import json
import secrets
import sys

from app.banco import EsquemaIncompativel, aplicar_schema, backup, diagnostico, mover_para_backup
from app.core.config import RAIZ, settings
from app.core.database import engine


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.banco", description="Administração do banco do Habitus")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("criar")
    c.add_argument("--seed", action="store_true", help="também carrega o catálogo da Loja")
    sub.add_parser("status")
    sub.add_parser("seed")
    b = sub.add_parser("backup")
    b.add_argument("--destino", default=str(RAIZ / "backups"))
    r = sub.add_parser("recriar")
    r.add_argument("--sim", action="store_true", help="confirma que o banco atual deve ser substituído")
    sub.add_parser("gerar-chave")
    a = p.parse_args(argv)

    try:
        if a.cmd == "gerar-chave":
            print(secrets.token_urlsafe(48))
        elif a.cmd == "criar":
            print(f"Banco: {settings.database_url}")
            print("Esquema:", aplicar_schema(engine, pasta_backup=RAIZ / "backups"))
            if a.seed:
                _seed()
        elif a.cmd == "status":
            print(json.dumps(diagnostico(engine, settings.uploads_dir), indent=2, ensure_ascii=False))
        elif a.cmd == "seed":
            aplicar_schema(engine)
            _seed()
        elif a.cmd == "backup":
            from pathlib import Path

            print("Backup criado em:", backup(engine, settings.uploads_dir, Path(a.destino)))
        elif a.cmd == "recriar":
            if not a.sim:
                print("Isto substitui o banco atual. O arquivo é MOVIDO para backups/ (não apagado). Repita com --sim para confirmar.")
                return 1
            movido = mover_para_backup(engine, RAIZ / "backups")
            print("Banco anterior movido para:", movido or "(não havia banco)")
            print("Esquema:", aplicar_schema(engine))
    except EsquemaIncompativel as e:
        print("ERRO:", e, file=sys.stderr)
        return 2
    return 0


def _seed() -> None:
    from app.seed import semear

    print(f"Loja: {semear()} recompensa(s) criada(s).")


if __name__ == "__main__":
    raise SystemExit(main())
