# Habitus — Backend (FastAPI + SQLite)

Backend do Habitus. Estrutura baseada no Diagrama de Componentes e no Diagrama de Classes.

- **[docs/BANCO_DE_DADOS.md](docs/BANCO_DE_DADOS.md)**: script do banco, configuração, imagens, backup.
- **[docs/ARQUITETURA_BACKEND.md](docs/ARQUITETURA_BACKEND.md)**: rastreabilidade, conflitos entre documentos e regras provisórias.

## Rodar (Windows PowerShell; em Linux/Mac troque `.venv\Scripts\` por `.venv/bin/`)

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python -m app.banco criar --seed
.venv\Scripts\python -m uvicorn app.main:app --reload
```

API em `http://localhost:8000`, com documentação interativa em `http://localhost:8000/docs`.
O banco fica em `dados/habitus.db` e as imagens em `dados/midia/`.

## Banco

```bash
.venv\Scripts\python -m app.banco status     # versão, integridade, linhas
.venv\Scripts\python -m app.banco backup     # cópia do banco + imagens em backups/
```

## Testes

```bash
.venv\Scripts\python -m pytest
```

## Ligar ao frontend

No frontend (`habitus-frontend`), defina `VITE_USE_MOCKS=false` e `VITE_API_URL=http://localhost:8000`. Todas as telas usam a API.
Desafios, Conquistas, Progresso e Notificações funcionam com regras **provisórias**: veja **[docs/REGRAS_PENDENTES.md](docs/REGRAS_PENDENTES.md)** antes de apresentar.

## Automações (reset semanal das ligas, punições)

```bash
.venv\Scripts\python -m app.modules.automacoes
```

Ou defina `HABITUS_SCHEDULER=1` para rodar dentro da API a cada hora.
