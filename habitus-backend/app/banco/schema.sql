-- =====================================================================================================
-- HABITUS — Script de criação do banco de dados (SQLite)                         versão do esquema: 1
-- =====================================================================================================
-- Fonte: Diagrama de Classes HABITUS.png [DC]. Colunas fora do DC estão marcadas [FIG] (vêm das telas)
-- ou [NOVO] (necessárias e ausentes da documentação — precisam de aprovação da equipe).
--
-- Como aplicar:   python -m app.banco criar          (recomendado: também confere a versão)
--      ou:        sqlite3 dados/habitus.db < app/banco/schema.sql
--
-- Este arquivo é a BASE do esquema (versão 1). As mudanças seguintes ficam em app/banco/migracoes/
-- (002_…, 003_…) e NÃO editam este arquivo: banco novo = schema.sql + todas as migrações, em ordem.
-- Os modelos SQLAlchemy (app/modules/*/models.py) apenas espelham o resultado; tests/test_banco.py
-- falha se os dois divergirem.
--
-- Convenções:
--   * Datas/horas em UTC, texto ISO-8601 ("2026-11-26 14:03:00.000000").
--   * Booleanos como INTEGER 0/1 (SQLite não tem tipo booleano).
--   * Composições do DC (losango preenchido) = ON DELETE CASCADE: a parte some junto com o todo.
--   * Regras que, se violadas, corrompem dados (saldo negativo, XP pago duas vezes) também ficam aqui,
--     não só no Python, porque o banco é o único ponto que vê requisições simultâneas (RNF05).
-- =====================================================================================================

PRAGMA foreign_keys = ON;   -- precisa valer por conexão; app/core/database.py também liga em toda conexão

BEGIN;

-- -----------------------------------------------------------------------------------------------------
-- Componente: Autenticação e Gestão de Usuários
-- -----------------------------------------------------------------------------------------------------

-- [DC] Usuario
CREATE TABLE usuario (
    id               INTEGER NOT NULL PRIMARY KEY,
    nome_completo    VARCHAR(120) NOT NULL CHECK (length(trim(nome_completo)) > 0),
    nome_exibicao    VARCHAR(40)  NOT NULL COLLATE NOCASE UNIQUE           -- "codinome" no UC002; único sem diferenciar maiúsculas
                     CHECK (length(trim(nome_exibicao)) > 0),
    email            VARCHAR(254) NOT NULL COLLATE NOCASE UNIQUE,          -- login (RF01)
    senha_hash       VARCHAR(255) NOT NULL,                                -- [DC] senhaHash: nunca a senha em texto
    data_nascimento  DATE,
    genero           VARCHAR(40),
    bio              VARCHAR(200) CHECK (bio IS NULL OR length(bio) <= 200),  -- limite "68/200" da tela Perfil
    foto_perfil      VARCHAR(255),                                         -- URL relativa (ver docs/BANCO_DE_DADOS.md)
    foto_capa        VARCHAR(255)
);

-- [DC] Personagem — Usuario 1 ◆—"possui"— 1 Personagem (composição)
CREATE TABLE personagem (
    id                INTEGER NOT NULL PRIMARY KEY,
    usuario_id        INTEGER NOT NULL UNIQUE REFERENCES usuario(id) ON DELETE CASCADE,
    nivel             INTEGER NOT NULL DEFAULT 1   CHECK (nivel >= 1),
    xp_atual          REAL    NOT NULL DEFAULT 0   CHECK (xp_atual >= 0),
    xp_proximo_nivel  REAL    NOT NULL DEFAULT 750 CHECK (xp_proximo_nivel > 0),  -- 750 = regra PROVISÓRIA (gamificacao/regras.py)
    moedas_ouro       INTEGER NOT NULL DEFAULT 0   CHECK (moedas_ouro >= 0),      -- impede saldo negativo mesmo com compras simultâneas
    forca             INTEGER NOT NULL DEFAULT 0,
    intelecto         INTEGER NOT NULL DEFAULT 0,
    constituicao      INTEGER NOT NULL DEFAULT 0
);

-- [DC] associação reflexiva Usuario 0..* —"amigoDe"— 0..*  (guardada nos dois sentidos)
CREATE TABLE amizade (
    usuario_id  INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    amigo_id    INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    PRIMARY KEY (usuario_id, amigo_id),
    CHECK (usuario_id <> amigo_id)
);

-- -----------------------------------------------------------------------------------------------------
-- Componente: Gestão de Atividades
-- -----------------------------------------------------------------------------------------------------

-- [DC] Atividade — Usuario 1 —"cadastra"— 0..* Atividade  (UC001)
CREATE TABLE atividade (
    id                    INTEGER NOT NULL PRIMARY KEY,
    usuario_id            INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    nome                  VARCHAR(120) NOT NULL CHECK (length(trim(nome)) > 0),
    descricao             VARCHAR(500) NOT NULL DEFAULT '',
    frequencia            VARCHAR(20)  NOT NULL DEFAULT 'Diária'
                          CHECK (frequencia IN ('Diária', 'Semanal', 'Mensal', 'Personalizada')),   -- valores das telas
    atributo_rpg          VARCHAR(40),
    dificuldade           VARCHAR(40),
    xp_recompensa         REAL    NOT NULL DEFAULT 100 CHECK (xp_recompensa >= 0),
    status_ativa          INTEGER NOT NULL DEFAULT 1   CHECK (status_ativa IN (0, 1)),            -- [DC] inativarAtividade()
    data_fim              DATE,
    categoria             VARCHAR(30) NOT NULL DEFAULT 'Outros'                                    -- [FIG] Criar tarefa, passo 2
                          CHECK (categoria IN ('Estudos', 'Saúde', 'Bem-estar', 'Produtividade', 'Leitura', 'Vida pessoal', 'Outros')),
    meta                  VARCHAR(200),                                                            -- [FIG]
    duracao_estimada_min  INTEGER CHECK (duracao_estimada_min IS NULL OR duracao_estimada_min BETWEEN 1 AND 1440),  -- [FIG]
    lembrete_ativo        INTEGER NOT NULL DEFAULT 0 CHECK (lembrete_ativo IN (0, 1)),             -- [FIG]
    lembrete_horario      VARCHAR(5) CHECK (lembrete_horario IS NULL OR lembrete_horario GLOB '[0-2][0-9]:[0-5][0-9]'),  -- [FIG]
    criada_em             DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP                              -- [NOVO] auditoria
);
-- "Minhas tarefas" lista as atividades ativas de um usuário; UC001 6a conta as ativas.
CREATE INDEX ix_atividade_usuario_ativa ON atividade (usuario_id, status_ativa);

-- -----------------------------------------------------------------------------------------------------
-- Componente: Validação e Prova de Conclusão
-- -----------------------------------------------------------------------------------------------------

-- [DC] CheckIn — Atividade 1 ◆—"registra"— 0..* CheckIn (composição)
CREATE TABLE checkin (
    id                INTEGER NOT NULL PRIMARY KEY,
    atividade_id      INTEGER NOT NULL REFERENCES atividade(id) ON DELETE CASCADE,
    data_hora         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status_validacao  VARCHAR(30) NOT NULL DEFAULT 'registrado',     -- valores não documentados ([REL §10]: sem auditoria de imagem)
    xp_ganho          REAL    NOT NULL DEFAULT 0 CHECK (xp_ganho >= 0),
    sequencia_streak  INTEGER NOT NULL DEFAULT 1 CHECK (sequencia_streak >= 1),
    minutos           INTEGER CHECK (minutos IS NULL OR minutos >= 0)   -- [FIG] histórico "30 minutos"
);
CREATE INDEX ix_checkin_atividade_data ON checkin (atividade_id, data_hora);
-- Regra PROVISÓRIA "1 check-in por atividade por dia (UTC)" garantida pelo banco: dois cliques simultâneos
-- não pagam XP duas vezes. Se a equipe mudar a regra, esta linha muda junto (nova versão do esquema).
CREATE UNIQUE INDEX ux_checkin_um_por_dia ON checkin (atividade_id, date(data_hora));

-- [DC] ProvaDeConclusao — CheckIn 1 ◆—"anexa"— 0..1 ProvaDeConclusao (composição)  (UC003, RF06)
-- O arquivo em si fica no Armazenamento de Mídia (pasta dados/midia); aqui só os metadados.
CREATE TABLE prova_conclusao (
    id               INTEGER NOT NULL PRIMARY KEY,
    checkin_id       INTEGER NOT NULL UNIQUE REFERENCES checkin(id) ON DELETE CASCADE,
    url_imagem       VARCHAR(255) NOT NULL UNIQUE,
    tamanho_arquivo  REAL NOT NULL CHECK (tamanho_arquivo > 0 AND tamanho_arquivo <= 10485760),   -- RNF06: até 10 MB
    tipo_arquivo     VARCHAR(30) NOT NULL CHECK (tipo_arquivo IN ('image/jpeg', 'image/png'))     -- RNF06: .jpg/.png
);

-- -----------------------------------------------------------------------------------------------------
-- Componente: Grupos / Guildas
-- -----------------------------------------------------------------------------------------------------

-- [DC] Grupo
CREATE TABLE grupo (
    id              INTEGER NOT NULL PRIMARY KEY,
    nome            VARCHAR(60)  NOT NULL CHECK (length(trim(nome)) > 0),
    descricao       VARCHAR(300) NOT NULL DEFAULT '',
    codigo_convite  VARCHAR(12)  NOT NULL UNIQUE,                 -- [DC] gerarCodigoConvite(); [REL §10] entrar por código
    nivel_grupo     INTEGER NOT NULL DEFAULT 1 CHECK (nivel_grupo >= 1),
    categorias      VARCHAR(200) NOT NULL DEFAULT '',             -- [FIG] lista separada por vírgula
    icone           VARCHAR(40)                                   -- [FIG]
);
CREATE INDEX ix_grupo_nome ON grupo (nome);

-- [DC] MembroGrupo — Grupo 1 ◆—"contem"— 1..* MembroGrupo; Usuario 1 —"participa"— 0..* MembroGrupo
CREATE TABLE membro_grupo (
    id                 INTEGER NOT NULL PRIMARY KEY,
    grupo_id           INTEGER NOT NULL REFERENCES grupo(id) ON DELETE CASCADE,
    usuario_id         INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    papel              VARCHAR(20) NOT NULL DEFAULT 'Membro' CHECK (papel IN ('Líder', 'Admin', 'Membro')),  -- [DCU] "Líder/Admin do grupo"
    data_entrada       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    pontuacao_semanal  REAL NOT NULL DEFAULT 0 CHECK (pontuacao_semanal >= 0),
    UNIQUE (grupo_id, usuario_id)
);
CREATE INDEX ix_membro_usuario ON membro_grupo (usuario_id);
-- No máximo um Líder por guilda (índice parcial).
CREATE UNIQUE INDEX ux_membro_um_lider ON membro_grupo (grupo_id) WHERE papel = 'Líder';

-- [DC] PostagemMural — Grupo 1 ◆—"possui"— 0..* PostagemMural; Usuario 1 —"autor"— 0..*  (RF07)
CREATE TABLE postagem_mural (
    id              INTEGER NOT NULL PRIMARY KEY,
    grupo_id        INTEGER NOT NULL REFERENCES grupo(id) ON DELETE CASCADE,
    autor_id        INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    conteudo_texto  VARCHAR(500) NOT NULL CHECK (length(trim(conteudo_texto)) > 0 AND length(conteudo_texto) <= 500),
    data_postagem   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    tipo_evento     VARCHAR(30) NOT NULL DEFAULT 'mensagem'          -- 'mensagem' | 'checkin' (valores não documentados)
);
-- Feed do mural: mais recentes primeiro, por guilda (RNF02: carregar em até 7 s).
CREATE INDEX ix_postagem_grupo_data ON postagem_mural (grupo_id, data_postagem DESC);

-- [DC] RankingGrupo — Grupo 1 ◆—"possui"— 1 RankingGrupo
CREATE TABLE ranking_grupo (
    id                 INTEGER NOT NULL PRIMARY KEY,
    grupo_id           INTEGER NOT NULL UNIQUE REFERENCES grupo(id) ON DELETE CASCADE,
    liga_atual         VARCHAR(30) NOT NULL DEFAULT 'Liga 1',        -- nomes das ligas não documentados
    data_ultimo_reset  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- -----------------------------------------------------------------------------------------------------
-- Componente: Gamificação e Evolução (Loja)
-- -----------------------------------------------------------------------------------------------------

-- [DC] Recompensa
CREATE TABLE recompensa (
    id            INTEGER NOT NULL PRIMARY KEY,
    titulo        VARCHAR(80)  NOT NULL UNIQUE,
    descricao     VARCHAR(300) NOT NULL DEFAULT '',
    preco_moedas  INTEGER NOT NULL CHECK (preco_moedas >= 0),
    tipo          VARCHAR(30) NOT NULL DEFAULT '',
    categoria     VARCHAR(30) NOT NULL DEFAULT '',                    -- [FIG] Personalização/Cupons/Benefícios/Exclusivos
    icone         VARCHAR(40),                                        -- [FIG]
    classe        VARCHAR(20) NOT NULL DEFAULT 'recompensa'           -- [NOVO] discriminador da herança abaixo
                  CHECK (classe IN ('recompensa', 'consumivel'))
);

-- [DC] ItemConsumivel ◁— Recompensa (especialização: herança em tabela própria, mesma chave)
CREATE TABLE item_consumivel (
    id                INTEGER NOT NULL PRIMARY KEY REFERENCES recompensa(id) ON DELETE CASCADE,
    efeito_status     VARCHAR(60) NOT NULL DEFAULT '',
    multiplicador_xp  REAL NOT NULL DEFAULT 1 CHECK (multiplicador_xp > 0)
);

-- [NOVO] Resgate: quem resgatou o quê. O DC só tem Personagem —"inventario"— ItemConsumivel, mas a Loja
-- mostra "Resgatado" também para itens que não são consumíveis. UNIQUE impede cobrar o mesmo item duas vezes.
CREATE TABLE resgate (
    id             INTEGER NOT NULL PRIMARY KEY,
    personagem_id  INTEGER NOT NULL REFERENCES personagem(id) ON DELETE CASCADE,
    recompensa_id  INTEGER NOT NULL REFERENCES recompensa(id) ON DELETE CASCADE,
    data           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (personagem_id, recompensa_id)
);

-- Versão do esquema (lida por `python -m app.banco status` e conferida na inicialização da API).
PRAGMA user_version = 1;

COMMIT;
