"""Validação de imagens enviadas — usada pela prova de conclusão (UC003) e pelas fotos de perfil/capa.

Fica no núcleo porque dois componentes precisam dela; módulos não podem importar uns aos outros fora das
setas do diagrama de componentes.
"""
from app.core.config import settings
from app.core.erros import RegraDeNegocio

EXTENSOES = {"image/jpeg": "jpg", "image/png": "png"}
ASSINATURAS = {"jpg": b"\xff\xd8\xff", "png": b"\x89PNG\r\n\x1a\n"}


def validar_imagem(conteudo: bytes, content_type: str | None, limite_bytes: int | None = None) -> str:
    """RNF06 (≤ 10 MB, só .jpg/.png). Confere o Content-Type informado pelo cliente E os primeiros bytes do
    arquivo, porque o Content-Type é falsificável. Devolve a extensão ("jpg" | "png")."""
    limite = limite_bytes or settings.prova_tamanho_max_bytes
    if not conteudo:
        raise RegraDeNegocio("Arquivo vazio.")
    if len(conteudo) > limite:
        raise RegraDeNegocio(f"O arquivo ultrapassa o limite de {limite // (1024 * 1024)} MB.")
    ext = EXTENSOES.get((content_type or "").lower())
    if ext is None or not conteudo.startswith(ASSINATURAS[ext]):
        raise RegraDeNegocio("Arquivo não suportado. Envie uma imagem JPG ou PNG.")
    return ext
