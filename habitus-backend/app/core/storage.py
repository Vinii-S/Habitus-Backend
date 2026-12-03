"""Componente "Armazenamento de Mídia / Fotos" (diagrama de componentes).

Hoje: pasta local `dados/midia/<categoria>/<uuid>.<ext>`, servida pela API em `/midia/...`.
O banco guarda só a URL relativa (prova_conclusao.url_imagem); o arquivo fica aqui. Por isso banco e pasta
precisam de backup JUNTOS (`python -m app.banco backup`).

Segurança:
  * o nome do arquivo é gerado aqui (uuid4, 122 bits aleatórios) — nunca vem do cliente (sem path traversal);
  * só são gravados bytes já validados como JPG/PNG (validacao.service.validar_arquivo);
  * `remover` recusa caminhos fora da pasta de mídia.
Está atrás de uma interface para trocar por outro armazenamento (ex.: S3) sem mexer nos módulos.
"""
import uuid
from pathlib import Path
from typing import Protocol

from app.core.config import settings

PREFIXO_URL = "/midia"
# provas: UC003. perfil/capa: DC Usuario.fotoPerfil/fotoCapa + telas do Figma (decisão da equipe, ver docs/BANCO_DE_DADOS.md §5)
CATEGORIAS = {"provas", "perfil", "capa"}


class ArmazenamentoMidia(Protocol):
    def salvar(self, conteudo: bytes, extensao: str, categoria: str = "provas") -> str: ...
    def remover(self, url: str) -> None: ...


class ArmazenamentoLocal:
    def __init__(self, pasta: Path):
        self.pasta = pasta.resolve()
        self.pasta.mkdir(parents=True, exist_ok=True)

    def salvar(self, conteudo: bytes, extensao: str, categoria: str = "provas") -> str:
        if categoria not in CATEGORIAS or extensao not in {"jpg", "png"}:
            raise ValueError("categoria ou extensão de mídia inválida")
        destino = self.pasta / categoria
        destino.mkdir(exist_ok=True)
        nome = f"{uuid.uuid4().hex}.{extensao}"
        (destino / nome).write_bytes(conteudo)
        return f"{PREFIXO_URL}/{categoria}/{nome}"

    def caminho(self, url: str) -> Path:
        relativo = url.removeprefix(PREFIXO_URL).lstrip("/")
        alvo = (self.pasta / relativo).resolve()
        if not alvo.is_relative_to(self.pasta):
            raise ValueError("caminho fora da pasta de mídia")
        return alvo

    def remover(self, url: str) -> None:
        self.caminho(url).unlink(missing_ok=True)


_padrao: ArmazenamentoLocal | None = None


def get_storage() -> ArmazenamentoMidia:
    global _padrao
    if _padrao is None:
        _padrao = ArmazenamentoLocal(settings.uploads_dir)
    return _padrao
