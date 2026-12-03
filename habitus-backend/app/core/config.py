"""Configuração lida de variáveis de ambiente e do arquivo `.env` na raiz do backend (ver .env.example).

Prioridade: variável já definida no sistema  >  .env  >  padrão de desenvolvimento.
Tudo que precisa de backup (banco + imagens) fica em uma única pasta: `dados/`.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path  # pathlib: RNF10 (rodar igual em Windows/Mac/Linux)

RAIZ = Path(__file__).resolve().parents[2]  # .../habitus-backend
CHAVE_DEV = "dev-only-trocar-em-producao-0123456789"


def _carregar_dotenv(arquivo: Path) -> None:
    """Leitor mínimo de .env (CHAVE=valor, # comentários). Não sobrescreve variáveis já definidas."""
    if not arquivo.is_file():
        return
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


_carregar_dotenv(RAIZ / ".env")


def _lista(valor: str) -> list[str]:
    return [v.strip() for v in valor.split(",") if v.strip()]


def _caminho(var: str, padrao: Path) -> Path:
    """Caminho relativo no .env é resolvido a partir da raiz do backend, não da pasta de onde se roda."""
    p = Path(os.getenv(var, str(padrao)))
    return p if p.is_absolute() else (RAIZ / p).resolve()


@dataclass(frozen=True)
class Settings:
    ambiente: str = field(default_factory=lambda: os.getenv("HABITUS_AMBIENTE", "desenvolvimento"))
    dados_dir: Path = field(default_factory=lambda: _caminho("HABITUS_DADOS_DIR", RAIZ / "dados"))
    secret_key: str = field(default_factory=lambda: os.getenv("HABITUS_SECRET_KEY", CHAVE_DEV))  # ≥ 32 bytes (HS256)
    token_minutos: int = field(default_factory=lambda: int(os.getenv("HABITUS_TOKEN_MINUTOS", "480")))  # duração: NÃO documentada
    cors_origins: list[str] = field(default_factory=lambda: _lista(os.getenv("HABITUS_CORS_ORIGINS", "http://localhost:5173")))
    scheduler_ativo: bool = field(default_factory=lambda: os.getenv("HABITUS_SCHEDULER", "0") == "1")

    # RNF06: tamanho máximo 10 MB e tipos .jpg/.png nas Provas de Conclusão (também garantido no schema.sql).
    prova_tamanho_max_bytes: int = 10 * 1024 * 1024
    # UC001 fluxo 6a: "limite máximo (ex: 10 tarefas)" — o valor real NÃO está definido na documentação.
    limite_atividades_ativas: int = 10

    @property
    def database_url(self) -> str:
        return os.getenv("HABITUS_DATABASE_URL") or f"sqlite:///{(self.dados_dir / 'habitus.db').as_posix()}"

    @property
    def uploads_dir(self) -> Path:
        return _caminho("HABITUS_UPLOADS_DIR", self.dados_dir / "midia")

    def validar(self) -> None:
        """Chamado na inicialização da API. Em produção, recusa configurações inseguras em vez de subir."""
        if self.ambiente == "producao":
            if self.secret_key == CHAVE_DEV or len(self.secret_key.encode()) < 32:
                raise RuntimeError("HABITUS_SECRET_KEY ausente ou fraca em produção. Gere uma com: python -m app.banco gerar-chave")
            if any(o == "*" for o in self.cors_origins):
                raise RuntimeError("HABITUS_CORS_ORIGINS não pode ser '*' em produção.")


def get_settings() -> Settings:
    return Settings()


settings = get_settings()
