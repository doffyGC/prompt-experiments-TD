# Especificação do Sistema-Alvo (Material de Entrada Único)

> Documento-base padronizado, consolidado na etapa de **Preparação** da pipeline
> (Figura 1 do artigo). É o material de entrada único utilizado em todos os prompts.
> Os prompts P1–P6 referenciam este sistema; aqueles que incluem contexto/endpoints
> (P2, P4, P5, P6) embutem trechos desta especificação diretamente em seu texto.

## Visão geral

API REST para **gerenciamento de gincanas escolares**, empregada em ambiente real de
uso em uma instituição de ensino. Representa um cenário realista com múltiplas operações
concorrentes, especialmente em momentos de alta interação simultânea (atualizações de
pontuação e consultas ao ranking em tempo real).

## Entidades de domínio

- **Provas** (challenges/exams): provas/desafios da gincana.
- **Equipes** (teams): equipes participantes.
- **Participantes** (participants): alunos cadastrados nas equipes.
- **Ranking**: pontuação e classificação das equipes, atualizada em tempo real.

## Endpoints principais

| Método | Caminho              | Descrição                       |
|--------|----------------------|---------------------------------|
| POST   | /api/provas/         | Cria uma prova                  |
| GET    | /api/provas/         | Lista as provas criadas         |
| PUT    | /api/provas/{id}     | Atualiza uma prova existente    |
| DELETE | /api/provas/{id}     | Remove uma prova existente      |

A API é composta por operações CRUD para as principais entidades do domínio (provas,
equipes e participantes), além de funcionalidades associadas ao cálculo e atualização
do ranking das equipes durante a execução da gincana.

## Características relevantes para teste de desempenho

- Operações concorrentes em picos de interação (atualização de pontuação, consulta ao ranking).
- Requisito de referência (P6): cada endpoint deve suportar ao menos **100 usuários concorrentes**.
- Domínio delimitado e compreensível, reduzindo ambiguidades de interpretação dos requisitos.
