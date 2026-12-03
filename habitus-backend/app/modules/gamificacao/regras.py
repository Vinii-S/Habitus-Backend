"""Regras de gamificação.

⚠️ NENHUMA destas fórmulas está definida na documentação ([REL], [UC], [DC]): o DC só dá os nomes dos métodos
(ganharXP, subirNivel, calcularPontuacaoXP). Cada valor abaixo é PROVISÓRIO, com a evidência usada.
Centralizadas aqui para que a equipe troque num único lugar quando as regras forem decididas.
"""

# Evidência: tela "Progresso e Níveis" mostra Nível 4 com 2.430 / 3.000 XP (XP acumulado, "Total acumulado").
# A fórmula 750 × nível é consistente com esse único ponto (nível 4 → 3.000) e com 2.430 estar entre 2.250 e 3.000.
XP_POR_NIVEL = 750.0


def xp_proximo_nivel(nivel: int) -> float:
    """XP ACUMULADO necessário para sair do `nivel` atual."""
    return XP_POR_NIVEL * nivel


# Evidência: tela "Loja de Prêmios" mostra "2.430 pontos disponíveis", igual ao XP total da tela de Progresso.
# [DC] Recompensa.precoMoedas e Personagem.moedasOuro indicam que a compra gasta moedas, mas não como são ganhas.
MOEDAS_POR_XP = 1.0

# Tela "Progresso e Níveis" › "Sua jornada de níveis": títulos e frases dos níveis 1–8 (texto exato do Figma).
# O DC só guarda Personagem.nivel (int). Acima do 8, o título é "Nível N".
JORNADA = [
    (1, "Iniciante", "Primeiros passos. Tudo começa aqui!"),
    (2, "Disciplinado", "Construindo consistência."),
    (3, "Dedicado", "Você já faz acontecer."),
    (4, "Explorador", "Ampliando o seu potencial."),
    (5, "Estrategista", "Você transforma hábitos em resultados."),
    (6, "Referência", "Sua disciplina inspira outros."),
    (7, "Mestre", "Hábitos são parte de quem você é."),
    (8, "Lenda", "Você vive o seu propósito."),
]
# O Figma só mostra benefícios do nível 5 e eles NÃO são implementados por nenhuma regra: texto informativo.
BENEFICIOS_POR_NIVEL = {5: ["Desbloqueia novos desafios da guilda", "Acesso a emblemas exclusivos", "Mais personalização de perfil"]}


def titulo_do_nivel(nivel: int) -> str:
    return next((t for n, t, _ in JORNADA if n == nivel), f"Nível {nivel}")


def frase_do_nivel(nivel: int) -> str:
    return next((f for n, _, f in JORNADA if n == nivel), "")


# UC001/DC: Atividade.xpRecompensa; o formulário do Figma não tem campo de XP (a prévia mostra "+ 100 XP").
XP_PADRAO_ATIVIDADE = 100.0
