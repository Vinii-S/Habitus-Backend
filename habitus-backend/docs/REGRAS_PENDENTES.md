# Regras que a equipe precisa decidir


Desafios, Conquistas, Progresso e Notificações **funcionam**, mas várias regras **não estão em nenhum documento**
(Relatório, Casos de Uso, Diagrama de Classes, Diagrama de Componentes). Para não travar o projeto, usei valores
**PROVISÓRIOS**, cada um com a evidência que encontrei. Esta lista existe para a equipe decidir, item por item.

Para cada item: **o que está valendo hoje**, **de onde veio** e **onde se muda**.

## 1. XP e níveis

| # | Regra | Hoje | Evidência | Onde mudar |
|---|---|---|---|---|
| X1 | XP para subir de nível | 750 × nível, acumulado (nível 2 aos 750, nível 3 aos 1.500…) | Única tela: nível 4 com 2.430/3.000 | `gamificacao/regras.py` → `XP_POR_NIVEL` |
| X2 | XP de uma tarefa | 100 por check-in (nenhuma tela tem campo de XP) | Prévia "+ 100 XP" no Figma | `regras.py` → `XP_PADRAO_ATIVIDADE` |
| X3 | Moedas da Loja | 1 moeda por XP ganho | Loja mostra 2.430 pontos = 2.430 XP | `regras.py` → `MOEDAS_POR_XP` |
| X4 | Multiplicadores (streak, itens) | **não aplicados** | [EQP] cita multiplicadores sem fórmula | `gamificacao/service.py` → `calcular_pontuacao_xp` |
| X5 | Títulos dos níveis 1–8 | texto do Figma; acima de 8, "Nível N" | Tela Progresso | `regras.py` → `JORNADA` |
| X6 | Benefícios de cada nível | só texto do nível 5, **sem efeito** | Tela Progresso | `regras.py` → `BENEFICIOS_POR_NIVEL` |
| X7 | "Metas do nível" | só 2: alcançar o XP do próximo nível e desbloquear conquistas | O Figma mostra 4 metas sem regra | `gamificacao/conquistas.py` → `painel_progresso` |
| X8 | Todo XP conta para o ranking semanal da guilda | sim (tarefa, desafio e conquista) | nenhuma | `gamificacao/service.py` → `conceder_xp` |

## 2. Desafios da guilda

| # | Regra | Hoje | Onde mudar |
|---|---|---|---|
| D1 | Quem cria | Líder ou Admin da guilda | `grupos/desafios.py` → `criar` |
| D2 | XP do desafio | **fixo em 200**, e o líder não escolhe (para ninguém criar um desafio de 1 milhão de XP). Todos os desafios do Figma valem +200 | `desafios.py` → `XP_DESAFIO` |
| D3 | Como se conclui | `meta` check-ins de tarefas da **categoria** do desafio, feitos **depois de entrar** e antes do fim | `desafios.py` → `registrar_checkin` |
| D4 | Duração | de 1 a 30 dias; começa hoje ou numa data futura | `desafios.py` → `DURACAO_MAX_DIAS` |
| D5 | "Desafio da semana" (destaque) | o ativo com mais participantes | `desafios.py` → `painel` |
| D6 | "Progresso da guilda no desafio" | % de membros que **participam** (é o que a tela mostra: "7 de 7 membros participando") | `painel` |
| D7 | Histórico | "Concluído" para quem concluiu e "Não concluído" para os demais | `painel` |
| D8 | Desafio de grupo, com meta coletiva (ex.: "Ler juntos: 500 páginas somadas") | **não suportado**: hoje toda meta é individual | — |

## 3. Conquistas

O catálogo fica no banco (tabela `conquista`) com o critério **como dado**. Mudar uma meta é um `UPDATE` numa migração, não exige programar.

| Conquista do Figma | Hoje | Situação |
|---|---|---|
| Sequência imbatível | 30 dias seguidos de check-in (mesma atividade), +500 | igual ao Figma |
| Foco total ("Complete 50 treinos") | 50 check-ins de **Saúde**, +250 | **interpretação**: "treino" foi lido como tarefa de Saúde |
| Mente da leitura ("Leia 10 livros") | 10 check-ins de **Leitura**, +125 | **interpretação**: o sistema não sabe quantos livros a pessoa leu |
| Trabalho em equipe | participar de 10 desafios, +400 | igual ao Figma |
| Explorador ("5 **tipos** de desafios diferentes") | concluir 5 desafios, +225 | **simplificado**: não existe "tipo" de desafio |
| Desafiador | concluir 50 desafios, +450 | igual ao Figma |
| Hidratação em dia, Rotina matinal, Noites tranquilas | **fora** | o sistema não mede água, horário de acordar nem de dormir |
| Líder da guilda ("nível máximo da guilda") | **fora** | não há regra para a guilda subir de nível |
| Mestre da leitura, conquistas do Ranking (Top 1, etc.) | **fora** | sem critério mensurável definido |

Critérios disponíveis: `checkins_total`, `sequencia`, `checkins_categoria`, `desafios_participados`, `desafios_concluidos`. Um critério novo, como "ficar em 1º no ranking", exige programação.

## 4. Notificações

| # | Quando o sistema avisa | Quem recebe | Tipo (interruptor em Configurações) |
|---|---|---|---|
| N1 | Check-in feito | o próprio usuário | Tarefas |
| N2 | Desafio concluído | o próprio | Desafios |
| N3 | Conquista desbloqueada | o próprio | Conquistas |
| N4 | Subiu de nível | o próprio | Progresso e níveis |
| N5 | Alguém entrou na guilda | os **outros** membros | Guilda |
| N6 | Mensagem no mural | os **outros** membros | Guilda |
| N7 | Desafio novo | os **outros** membros | Desafios |

Ficaram **de fora**:
- **"Lembrete de tarefa":** o Figma tem, mas o Relatório (§10) exclui lembretes diários.
- **"Atualização no sistema":** precisa de alguém para escrevê-las.
- **"Sua guilda completou um desafio":** não há meta coletiva (D8).

Os textos estão todos em `app/api/eventos.py`. A lista mostra as 50 notificações mais recentes, e as antigas não são apagadas (**decidir** a retenção).

## 5. Arquitetura (avisar o professor/equipe)

- **Diagrama de Componentes atualizado:** `Diagrama de Componentes v2.drawio.html` (para ver), `v2.drawio` (para editar) e `v2.puml` (código PlantUML), na pasta FIGMA, ao lado do original, que **não foi alterado**. Verde = novo, laranja = alterado. A versão 2 **ainda precisa ser aprovada** pela equipe.
- **Notificações não existiam no Diagrama de Componentes.** Viraram um módulo próprio que só depende de Autenticação. Quem cria as notificações é o gateway, para não criar setas novas entre os módulos. Já está na versão 2.
- **Desafios ficaram dentro de "Grupos / Guildas", e Conquistas dentro de "Gamificação".** As setas que o check-in usa já existiam no diagrama: VALID → GRUPOS e VALID → GAME.
- **Nenhuma dessas entidades está no Diagrama de Classes.** As tabelas estão na migração `app/banco/migracoes/002_*.sql`. Se aceitas, **atualizar o diagrama de classes**.
