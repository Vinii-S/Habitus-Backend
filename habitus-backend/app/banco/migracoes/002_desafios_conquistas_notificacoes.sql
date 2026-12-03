-- =====================================================================================================
-- Migração 002 — Desafios, Conquistas, histórico de XP, Notificações e Preferências        versão 1 → 2
-- =====================================================================================================
-- Estas entidades têm TELA no Figma mas NÃO existem no Diagrama de Classes nem nos casos de uso.
-- Todas as colunas abaixo são [FIG] (deduzidas das telas) ou [NOVO]. Regras marcadas PROVISÓRIO precisam
-- de decisão da equipe (ver docs/REGRAS_PENDENTES.md). Não altera nem apaga nenhuma linha existente.
-- =====================================================================================================

BEGIN;

-- -----------------------------------------------------------------------------------------------------
-- Gamificação: histórico de XP (todo ganho de XP vira uma linha; alimenta "Evolução de XP" da tela
-- Progresso e permite auditar de onde veio o XP de cada um)
-- -----------------------------------------------------------------------------------------------------
CREATE TABLE evento_xp (
    id             INTEGER NOT NULL PRIMARY KEY,
    usuario_id     INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    origem         VARCHAR(20) NOT NULL CHECK (origem IN ('checkin', 'desafio', 'conquista', 'saldo_inicial')),
    referencia_id  INTEGER,                                   -- id do check-in / desafio / conquista de origem
    xp             REAL NOT NULL CHECK (xp >= 0),
    data           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_evento_xp_usuario_data ON evento_xp (usuario_id, data);
-- Quem já tinha XP antes desta versão ganha uma linha "saldo_inicial" para o histórico fechar com o total.
INSERT INTO evento_xp (usuario_id, origem, xp, data)
    SELECT usuario_id, 'saldo_inicial', xp_atual, CURRENT_TIMESTAMP FROM personagem WHERE xp_atual > 0;

-- -----------------------------------------------------------------------------------------------------
-- Gamificação: conquistas (catálogo + desbloqueios). Tela "Conquistas" do Figma.
-- O critério é DADO (não código) para a equipe ajustar metas sem programar.
-- -----------------------------------------------------------------------------------------------------
CREATE TABLE conquista (
    id         INTEGER NOT NULL PRIMARY KEY,
    titulo     VARCHAR(80)  NOT NULL UNIQUE,
    descricao  VARCHAR(200) NOT NULL,
    categoria  VARCHAR(20)  NOT NULL CHECK (categoria IN ('Tarefa', 'Consistência', 'Guilda', 'Desafio', 'Especial')),
    criterio   VARCHAR(30)  NOT NULL CHECK (criterio IN ('checkins_total', 'sequencia', 'checkins_categoria', 'desafios_participados', 'desafios_concluidos')),
    parametro  VARCHAR(30),                                   -- categoria da atividade, só para 'checkins_categoria'
    meta       INTEGER NOT NULL CHECK (meta >= 1),
    xp         INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),
    icone      VARCHAR(40),
    CHECK ((criterio = 'checkins_categoria') = (parametro IS NOT NULL))
);

CREATE TABLE conquista_usuario (
    conquista_id     INTEGER NOT NULL REFERENCES conquista(id) ON DELETE CASCADE,
    usuario_id       INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    desbloqueada_em  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (conquista_id, usuario_id)                    -- desbloqueia (e paga XP) uma vez só
);

-- Catálogo inicial: SÓ os itens da tela do Figma que dá para medir com os dados que o sistema tem.
-- PROVISÓRIO: "treinos" foi lido como check-ins de Saúde e "livros" como check-ins de Leitura.
-- Ficaram de fora (o sistema não tem como medir): Hidratação em dia, Rotina matinal, Noites tranquilas,
-- Líder da guilda, Mestre da leitura — ver docs/REGRAS_PENDENTES.md.
INSERT INTO conquista (titulo, descricao, categoria, criterio, parametro, meta, xp, icone) VALUES
    ('Sequência imbatível', 'Mantenha 30 dias seguidos de check-in',   'Consistência', 'sequencia',             NULL,     30, 500, 'fogo'),
    ('Foco total',          'Faça 50 check-ins de atividades de Saúde', 'Tarefa',       'checkins_categoria',    'Saúde',  50, 250, 'halter'),
    ('Mente da leitura',    'Faça 10 check-ins de atividades de Leitura','Tarefa',      'checkins_categoria',    'Leitura',10, 125, 'livro'),
    ('Trabalho em equipe',  'Participe de 10 desafios da guilda',       'Guilda',       'desafios_participados', NULL,     10, 400, 'grupo'),
    ('Explorador',          'Conclua 5 desafios da guilda',             'Desafio',      'desafios_concluidos',   NULL,      5, 225, 'estrela'),
    ('Desafiador',          'Conclua 50 desafios da guilda',            'Desafio',      'desafios_concluidos',   NULL,     50, 450, 'alvo');

-- -----------------------------------------------------------------------------------------------------
-- Grupos: desafios da guilda. Tela "Desafios da guilda" do Figma.
-- PROVISÓRIO: o participante conclui ao fazer `meta_checkins` check-ins de atividades da `categoria`
-- entre entrar no desafio e `data_fim`.
-- -----------------------------------------------------------------------------------------------------
CREATE TABLE desafio (
    id             INTEGER NOT NULL PRIMARY KEY,
    grupo_id       INTEGER NOT NULL REFERENCES grupo(id) ON DELETE CASCADE,
    criado_por     INTEGER REFERENCES usuario(id) ON DELETE SET NULL,
    titulo         VARCHAR(80)  NOT NULL CHECK (length(trim(titulo)) > 0),
    descricao      VARCHAR(300) NOT NULL DEFAULT '',
    categoria      VARCHAR(30)  NOT NULL
                   CHECK (categoria IN ('Estudos', 'Saúde', 'Bem-estar', 'Produtividade', 'Leitura', 'Vida pessoal', 'Outros')),
    meta_checkins  INTEGER NOT NULL CHECK (meta_checkins BETWEEN 1 AND 100),
    xp_recompensa  INTEGER NOT NULL DEFAULT 200 CHECK (xp_recompensa >= 0),   -- 200 = valor de todos os desafios do Figma
    data_inicio    DATETIME NOT NULL,
    data_fim       DATETIME NOT NULL,
    icone          VARCHAR(40),
    CHECK (data_fim > data_inicio)
);
CREATE INDEX ix_desafio_grupo_fim ON desafio (grupo_id, data_fim);

CREATE TABLE participacao_desafio (
    desafio_id    INTEGER NOT NULL REFERENCES desafio(id) ON DELETE CASCADE,
    usuario_id    INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    progresso     INTEGER NOT NULL DEFAULT 0 CHECK (progresso >= 0),
    entrou_em     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    concluido_em  DATETIME,                                   -- preenchido uma vez: o XP do desafio é pago uma vez só
    PRIMARY KEY (desafio_id, usuario_id)
);
CREATE INDEX ix_participacao_usuario ON participacao_desafio (usuario_id);

-- -----------------------------------------------------------------------------------------------------
-- Notificações e preferências. Telas "Notificações" e "Configurações" do Figma.
-- -----------------------------------------------------------------------------------------------------
CREATE TABLE notificacao (
    id           INTEGER NOT NULL PRIMARY KEY,
    usuario_id   INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    tipo         VARCHAR(20)  NOT NULL CHECK (tipo IN ('Tarefas', 'Guilda', 'Conquistas', 'Níveis', 'Desafios', 'Sistema')),
    titulo       VARCHAR(120) NOT NULL,
    texto        VARCHAR(300) NOT NULL DEFAULT '',
    criada_em    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    lida         INTEGER NOT NULL DEFAULT 0 CHECK (lida IN (0, 1)),
    acao_rotulo  VARCHAR(40),
    acao_rota    VARCHAR(80) CHECK (acao_rota IS NULL OR acao_rota GLOB '/*'),   -- só rotas internas (sem link externo)
    xp           REAL,
    xp_guilda    INTEGER NOT NULL DEFAULT 0 CHECK (xp_guilda IN (0, 1))
);
CREATE INDEX ix_notificacao_usuario_data ON notificacao (usuario_id, criada_em DESC);

CREATE TABLE preferencias_notificacao (
    usuario_id  INTEGER NOT NULL PRIMARY KEY REFERENCES usuario(id) ON DELETE CASCADE,
    tarefas     INTEGER NOT NULL DEFAULT 1 CHECK (tarefas IN (0, 1)),
    progresso   INTEGER NOT NULL DEFAULT 1 CHECK (progresso IN (0, 1)),       -- tipo 'Níveis'
    conquistas  INTEGER NOT NULL DEFAULT 1 CHECK (conquistas IN (0, 1)),
    desafios    INTEGER NOT NULL DEFAULT 1 CHECK (desafios IN (0, 1)),
    guilda      INTEGER NOT NULL DEFAULT 1 CHECK (guilda IN (0, 1)),
    sistema     INTEGER NOT NULL DEFAULT 1 CHECK (sistema IN (0, 1))
);

PRAGMA user_version = 2;

COMMIT;
