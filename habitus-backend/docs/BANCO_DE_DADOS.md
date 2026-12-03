# Habitus — Banco de dados (SQLite) e armazenamento de imagens



## 1. Resumo

| O quê | Onde |
|---|---|
| Script de criação (fonte única do esquema) | [`app/banco/schema.sql`](../app/banco/schema.sql) |
| Criar / ver estado / backup | `python -m app.banco …` ([`app/banco/__main__.py`](../app/banco/__main__.py)) |
| Configuração | arquivo `.env` na raiz do backend (modelo: `.env.example`) |
| Banco | `dados/habitus.db` |
| Imagens | `dados/midia/{provas,perfil,capa}/<uuid>.png\|jpg`, servidas em `/midia/...` |
| Backup | a pasta `dados/` inteira (banco **e** imagens juntos) |

Por que SQLite: está definido no Relatório (§9 e RNF04). É um arquivo único, sem servidor para instalar, e roda igual em Windows, Mac e Linux (RNF10).

## 2. Configurar do zero (passo a passo)

```bash
cd habitus-backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt   # Linux/Mac: .venv/bin/python
copy .env.example .env                                     # Linux/Mac: cp .env.example .env
.venv\Scripts\python -m app.banco gerar-chave              # cole o resultado em HABITUS_SECRET_KEY no .env
.venv\Scripts\python -m app.banco criar --seed             # cria dados/habitus.db + catálogo da Loja
.venv\Scripts\python -m app.banco status                   # confere versão, integridade e contagens
.venv\Scripts\python -m uvicorn app.main:app --reload      # API em http://localhost:8000 (docs em /docs)
```

A API também cria o banco sozinha na primeira inicialização. O comando `criar` serve para fazer isso de forma explícita e já carregar a Loja.

### Variáveis do `.env`
| Variável | Padrão | Para quê |
|---|---|---|
| `HABITUS_AMBIENTE` | `desenvolvimento` | Em `producao`, a API **se recusa a subir** com a chave padrão ou fraca (< 32 bytes) ou com CORS `*` |
| `HABITUS_DADOS_DIR` | `dados` | Pasta do banco e das imagens. Um caminho relativo é resolvido **a partir da raiz do backend**, não da pasta onde você está |
| `HABITUS_DATABASE_URL` | `sqlite:///<dados>/habitus.db` | Só se quiser o banco em outro lugar |
| `HABITUS_UPLOADS_DIR` | `<dados>/midia` | Só se quiser as imagens em outro lugar |
| `HABITUS_SECRET_KEY` | chave de desenvolvimento | Assina os tokens de login. **Trocar** fora do seu computador |
| `HABITUS_TOKEN_MINUTOS` | `480` | Validade do login (PROVISÓRIO: não documentado) |
| `HABITUS_CORS_ORIGINS` | `http://localhost:5173` | Endereço do frontend |
| `HABITUS_SCHEDULER` | `0` | `1` = roda as automações (reset semanal) dentro da API |

Uma variável definida no sistema vale mais que a do `.env`.

## 3. Modelo de dados

```mermaid
erDiagram
    usuario ||--|| personagem : "possui (composição)"
    usuario ||--o{ amizade : "amigoDe"
    usuario ||--o{ atividade : "cadastra"
    atividade ||--o{ checkin : "registra (composição)"
    checkin ||--o| prova_conclusao : "anexa (composição)"
    grupo ||--|{ membro_grupo : "contém (composição)"
    usuario ||--o{ membro_grupo : "participa"
    grupo ||--o{ postagem_mural : "possui (composição)"
    usuario ||--o{ postagem_mural : "autor"
    grupo ||--|| ranking_grupo : "possui (composição)"
    recompensa ||--o| item_consumivel : "especialização"
    personagem ||--o{ resgate : "[NOVO]"
    recompensa ||--o{ resgate : "[NOVO]"
```

As 13 tabelas correspondem às 11 classes do Diagrama de Classes mais duas tabelas de ligação:
- **`amizade`** guarda o `amigoDe` do diagrama.
- **`resgate`** é **[NOVO]**: não está no diagrama, foi necessária para a Loja e precisa de aprovação.

O mapeamento coluna a coluna está comentado dentro de `schema.sql`, e a tabela resumida está em `ARQUITETURA_BACKEND.md` §3.

### Regras que o próprio banco garante
Elas ficam no banco, e não só no Python, porque o banco é o único ponto que vê duas requisições ao mesmo tempo (RNF05). Foram testadas com requisições simultâneas e também com a verificação do Python desligada.

| Regra | Como | Origem |
|---|---|---|
| E-mail e nome de usuário únicos, sem diferenciar maiúsculas | `UNIQUE COLLATE NOCASE` | RF01, UC002 ("codinome") |
| Saldo de moedas nunca negativo | `CHECK (moedas_ouro >= 0)` | [DC] `gastarMoedas()` |
| Mesmo item da Loja não é cobrado duas vezes | `UNIQUE (personagem_id, recompensa_id)` | — |
| 1 check-in por atividade por dia (XP não pago em dobro) | índice único `(atividade_id, date(data_hora))` | **PROVISÓRIO** |
| Prova só JPG/PNG e até 10 MB | `CHECK` em `prova_conclusao` | RNF06 |
| No máximo 1 Líder por guilda | índice único parcial | [DCU] |
| Valores fechados (frequência, categoria, papel) | `CHECK (… IN (…))` | telas / [DCU] |
| Composições apagam em cascata | `ON DELETE CASCADE` + `PRAGMA foreign_keys=ON` em toda conexão | [DC] losangos preenchidos |

## 4. Como cada atividade da documentação usa o banco

| Atividade (fonte) | Tabelas | O que acontece |
|---|---|---|
| **Criar Conta** (RF01) | `usuario`, `personagem` | Grava a senha como hash scrypt (nunca o texto). O personagem nasce no nível 1 |
| **Fazer Login** (RF01) | `usuario` | Compara o hash e devolve um token JWT. Nada de sessão é gravado no banco |
| **Gestão de perfil** (RF04) | `usuario` | Só nome, nome de exibição, nascimento, gênero e bio são editáveis por `PATCH` |
| **Foto de perfil e capa** ([DC], Figma) | `usuario.foto_perfil`, `usuario.foto_capa` + arquivo | Ver §5 |
| **Cadastrar Atividade** (UC001) | `atividade` | Fluxo 6a: conta as ativas (índice `usuario_id, status_ativa`) |
| **Check-in + Prova** (UC003, RF05, RF06) | `checkin`, `prova_conclusao`, `personagem`, `membro_grupo`, `postagem_mural` + arquivo | Ver §5. Tudo numa única transação: se algo falha, nada é gravado e a foto é apagada |
| **Mural** (RF07) | `postagem_mural` | Índice `(grupo_id, data_postagem DESC)` para o feed (RNF02) |
| **Guildas** (RF03) | `grupo`, `membro_grupo`, `ranking_grupo` | Código de convite único |
| **Ranking** (RF08) | `membro_grupo.pontuacao_semanal`, `personagem.xp_atual` | |
| **Loja** | `recompensa`, `resgate`, `personagem.moedas_ouro` | Saldo e resgate na mesma transação |
| **Reset semanal** ([DCU], ator Sistema) | `ranking_grupo`, `membro_grupo` | `python -m app.modules.automacoes`, ou `HABITUS_SCHEDULER=1` |

## 5. Envio e armazenamento de imagens (UC003)

```
Frontend ──multipart "prova"──► POST /atividades/{id}/checkins
   1. lê no máximo 10 MB + 1 byte (não carrega arquivos gigantes na memória)
   2. valida tipo pelo Content-Type E pelos primeiros bytes do arquivo (JPG FF D8 FF / PNG 89 50 4E 47)
   3. grava em dados/midia/provas/<uuid4>.<ext>   (o nome NUNCA vem do cliente)
   4. grava prova_conclusao(url_imagem='/midia/provas/<uuid>.png', tamanho, tipo) + check-in + XP + post
   5. falha em 4 → desfaz a transação e apaga o arquivo do passo 3
Exibição: GET /midia/provas/<uuid>.png  (cabeçalhos nosniff e cache)
```

**Decisões que a equipe precisa conhecer:**
- **Quem pode ver as fotos.** Hoje qualquer pessoa com o link vê a foto. O link tem um identificador aleatório de 122 bits, impossível de adivinhar, mas um link vazado continua funcionando. A documentação não define a privacidade das provas. Restringir aos membros da guilda exige uma rota autenticada e uma mudança no frontend (`<img>` não envia o token).
- **A foto de perfil e a capa estão implementadas por decisão da equipe** (registrada em 26/11/2026). O [DC] tem `fotoPerfil` e `fotoCapa`, e o Figma tem o "+" no avatar e "Alterar capa". Mas o escopo do semestre ([REL §10]) diz "foto de avatar **padrão**", o que é um conflito a registrar no relatório. Detalhes:
  - `PUT /perfil/imagens/perfil|capa` (multipart, campo `imagem`) grava em `dados/midia/perfil/` ou `dados/midia/capa/`. `DELETE` na mesma rota volta ao padrão.
  - Valem as mesmas regras da prova: JPG/PNG conferido pelos bytes, até 10 MB. O limite do RNF06 foi aplicado **por analogia**, porque não há limite documentado para fotos de perfil.
  - A foto antiga é apagada **depois** que a nova é gravada no banco. Se o banco falhar, a foto nova é apagada e a antiga continua.
  - O `PATCH /perfil` **não** aceita `fotoPerfil`/`fotoCapa`. Assim ninguém consegue apontar a própria foto para um site externo.
  - **Arquitetura:** o Diagrama de Componentes liga o Armazenamento de Mídia só à Validação. Para não criar uma dependência fora do diagrama, quem grava o arquivo é o gateway (`app/api/auth.py`), e o módulo de usuários só guarda o endereço. Na versão 2 do diagrama (`Diagrama de Componentes v2.drawio.html`), isso aparece como a seta verde "API Router e Gateway → Armazenamento: foto de perfil e capa".
  - Não houve mudança no `schema.sql`: as colunas já existiam.
- **Arquivos órfãos.** Se um usuário ou atividade for apagado no banco, as fotos dele continuam na pasta. Ainda não há limpeza automática.
- **Não há reconhecimento de imagem** para conferir se a prova é verdadeira. Isso está fora do escopo pelo [REL §10].

## 6. Operação

| Tarefa | Comando |
|---|---|
| Ver estado (versão, integridade, linhas, espaço das imagens) | `python -m app.banco status` |
| Backup (pode rodar com a API ligada) | `python -m app.banco backup` → `backups/habitus-AAAAMMDD-HHMMSS/` com `habitus.db` + `midia/` |
| Restaurar | Pare a API e copie `habitus.db` e `midia/` do backup para `dados/` |
| Começar do zero | `python -m app.banco recriar --sim` (o banco atual é **movido** para `backups/`, não apagado) |
| Recarregar a Loja | `python -m app.banco seed` (não duplica itens) |
| Inspecionar o banco à mão | DB Browser for SQLite, ou `sqlite3 dados/habitus.db` (pare a API antes de editar) |

**Versão do esquema:** fica em `PRAGMA user_version`, hoje **2**. Um banco novo recebe `schema.sql` (versão 1) e depois todas as migrações de `app/banco/migracoes/`, em ordem.

**Banco antigo:** na inicialização (ou com `python -m app.banco criar`), a API:
1. faz uma **cópia de segurança automática** em `backups/pre-migracao-vN-*.db`;
2. aplica só as migrações que faltam.

Cada migração é uma transação: ou entra inteira, ou nada. Um banco sem versão ou mais novo que o código faz a API **parar com uma mensagem**.

**Para mudar o esquema:**
1. Crie `app/banco/migracoes/003_descricao.sql`, com `BEGIN; …; PRAGMA user_version = 3; COMMIT;`.
2. Atualize os modelos Python.
3. Rode os testes. `tests/test_banco.py` falha se o banco migrado e os modelos divergirem.

Nunca edite `schema.sql` nem uma migração que já foi aplicada em algum banco.

**Migração 002** (Desafios, Conquistas, histórico de XP, Notificações, Preferências): 7 tabelas novas e o catálogo de 6 conquistas. Não altera nem apaga linhas existentes. Quem já tinha XP ganha uma linha de "saldo inicial" no histórico. As regras provisórias estão em [`REGRAS_PENDENTES.md`](REGRAS_PENDENTES.md).

## 7. Limites do SQLite para conhecer
- **Uma escrita por vez.** Com o modo WAL, as leituras não esperam, e uma escrita espera até 15 s pela anterior. É adequado para o tamanho de uma turma. **Não fiz teste de carga.**
- **Rede.** O arquivo do banco não deve ficar em pasta de rede nem em OneDrive ou Dropbox sincronizando, porque isso pode corrompê-lo.
- **Fuso horário.** Datas são gravadas em UTC, então o "dia" do check-in vira à meia-noite UTC (21h no horário de Brasília). O fuso do usuário não está definido na documentação.
