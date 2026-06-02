# Efeito do prompt engineering na qualidade de cenários e casos de teste

Codebase da pipeline que executa o **quasi-experimento controlado** descrito no
artigo: submete 6 prompts controlados (P1–P6) a 2 LLMs (Gemini 2.0 Flash e
Llama 3.1 8B), 3 vezes cada, coleta as 36 saídas, avalia-as pela rubrica D1–D4 e
consolida os scores pela Equação 1.

A pipeline reproduz fielmente o **procedimento da Figura 1** do artigo e é
**iterativa por par (prompt × modelo)** e **resumível**.

## Fluxo (Figura 1)

```
Preparação do material de entrada
   └─> Selecionar próximo par (prompt, modelo)
          ├─> Submeter prompt (sessão isolada)
          ├─> Registrar saída em arquivo  [modelo]_[prompt]_[execução].txt
          └─> 3 execuções concluídas?  Não ─(aguardar 30s)─┐
                                       Sim                  │
          <──────────────────────────────────────────────-─┘
   └─> (todos os pares submetidos)
          ├─> Avaliar D1, D2, D3 (por execução)   ┐ avaliação cega
          ├─> Avaliar D4 (comparar 3 saídas)      ┘ (humano e/ou LLM-judge)
          └─> Consolidar scores (Equação 1) e analisar
```

## Estrutura de diretórios

```
.
├── config/
│   └── config.yaml                  # parâmetros do desenho experimental
├── data/
│   ├── prompts/
│   │   ├── P1.txt … P6.txt          # textos dos 6 prompts controlados
│   │   └── prompts.yaml             # manifesto (estilo/característica)
│   └── system_under_test/
│       └── api_specification.md     # material de entrada único (sistema-alvo)
├── src/
│   ├── config.py                    # carregamento da configuração
│   ├── models.py                    # Prompt, ModelSpec, ExecutionResult
│   ├── pipeline.py                  # runner iterativo (Figura 1), resumível
│   ├── adapters/                    # integração com os modelos
│   │   ├── base.py                  #   contrato comum
│   │   ├── gemini_adapter.py        #   Gemini 2.0 Flash (Google AI Studio)
│   │   ├── ollama_adapter.py        #   Llama 3.1 8B (Ollama local)
│   │   └── registry.py
│   ├── evaluation/
│   │   ├── rubric.py                # dimensões D1–D4 e Equação 1
│   │   ├── blinding.py              # anonimização + templates de avaliação cega
│   │   ├── llm_judge.py             # LLM-as-judge (opcional)
│   │   └── consolidate.py           # scores finais + relatório de análise
│   └── cli.py                       # interface de linha de comando
├── results/                         # artefatos gerados (ignorados pelo git)
│   ├── raw_outputs/                 #   36 saídas brutas
│   ├── blind/                       #   cópias anonimizadas + mapeamento
│   ├── evaluations/                 #   templates e scores
│   └── reports/                     #   matriz, scores consolidados, analysis.md
├── run.py                           # atalho: python run.py <subcomando>
└── requirements.txt
```

## Pré-requisitos

Antes de executar a pipeline, garanta os itens abaixo. A coluna "Obrigatório?"
indica o mínimo para reproduzir o experimento completo do artigo (os dois modelos).

| Item | Obrigatório? | Observações |
|---|---|---|
| **Python 3.10+** | Sim | Verifique com `python --version`. |
| **Ambiente virtual (venv)** | Recomendado | Isola as dependências; não é estritamente necessário. |
| Dependências (`requirements.txt`) | Sim | `pip install -r requirements.txt`. |
| **Chave de API do Gemini** | Sim (p/ o Gemini) | Gratuita no [Google AI Studio](https://aistudio.google.com/app/apikey). Vai no `.env` como `GOOGLE_API_KEY`. |
| **Internet** | Sim (p/ o Gemini) | O Gemini roda na nuvem; o Llama é 100% local. |
| **Ollama instalado e rodando** | Sim (p/ o Llama) | [Baixe aqui](https://ollama.com/download). Sobe como serviço após instalar. |
| **Modelo `llama3.1:8b` baixado** | Sim (p/ o Llama) | `ollama pull llama3.1:8b` — download de ~4,9 GB. |
| Hardware p/ o Llama | Sim (p/ o Llama) | ~8 GB de RAM livres. Roda em CPU (mais lento) ou GPU. |

### Preciso de chave de API?

- **Gemini 2.0 Flash** → **sim**, uma chave gratuita do Google AI Studio. As 18 chamadas
  do experimento cabem com folga na camada gratuita.
- **Llama 3.1 8B** → **não**. Roda localmente via Ollama, sem chave e sem custo.
- **LLM-as-judge** (avaliação automática opcional) → usa o Gemini por padrão, ou seja,
  a mesma `GOOGLE_API_KEY` (configurável em `config/config.yaml → llm_judge`).

### Preciso abrir uma venv?

Não é obrigatório, mas é **recomendado** para não misturar as dependências deste
projeto com o seu Python global. O passo a passo abaixo já inclui a criação da venv.

### Quanto tempo leva?

A pipeline aguarda **30 s entre execuções** do mesmo par (fidelidade ao paper), o que
soma ~12 min só de espera, além do tempo de geração. Estimativa total: **20–40 min**,
dominada pela geração do Llama na CPU. Você pode interromper e retomar a qualquer momento
(`python run.py status` mostra o progresso; `run` continua de onde parou).

## Instalação

Passo a passo no Windows (PowerShell), a partir da raiz do projeto:

```powershell
# 1. (Recomendado) criar e ativar o ambiente virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1
#   Se aparecer erro de execução de scripts, rode uma vez nesta sessão:
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# 2. Instalar as dependências Python
pip install -r requirements.txt

# 3. Configurar a chave do Gemini
Copy-Item .env.example .env
#   Abra o .env e preencha GOOGLE_API_KEY=<sua-chave-do-google-ai-studio>

# 4. Preparar o Llama local (instale o Ollama antes: https://ollama.com/download)
ollama pull llama3.1:8b

# 5. Validar que está tudo no lugar
python run.py info     # mostra config: 6 prompts x 2 modelos x 3 execuções = 36
python run.py check    # testa o acesso aos DOIS modelos (chave + Ollama)
```

`python run.py check` deve imprimir `[ok]` para `gemini` e `llama`. Se algum falhar,
a mensagem indica o que corrigir (chave ausente, Ollama fora do ar, modelo não baixado).

## Uso

```powershell
# 1. Conferir configuração e acesso aos modelos
python run.py info
python run.py check

# 2. Executar as 36 submissões (Preparação → Submissão → Registro)
python run.py run
python run.py status            # progresso; pode retomar se interromper

# 3. Anonimizar as saídas e gerar os templates de avaliação cega
python run.py blind

# 4a. Avaliação MANUAL (fiel ao paper):
#     preencha results/evaluations/blind_eval_template.csv  (D1, D2, D3)
#     e         results/evaluations/blind_eval_D4_template.csv (D4)
python run.py consolidate --source manual

# 4b. Avaliação automática opcional por LLM-as-judge:
python run.py judge
python run.py consolidate --source judge

# Atalho de ponta a ponta:
python run.py all            # run → blind → (consolidate manual pendente)
python run.py all --judge    # run → blind → judge → consolidate (judge)
```

## Saídas geradas

| Arquivo | Conteúdo |
|---|---|
| `results/raw_outputs/[modelo]_[prompt]_[exec].txt` | As 36 saídas brutas |
| `results/blind/anonymized/output_NN.txt` | Cópias anonimizadas para leitura cega |
| `results/blind/mapping.csv` | Mapeamento secreto blind_id → (modelo, prompt, exec, grupo) |
| `results/evaluations/blind_eval_template.csv` | Template D1–D3 (preenchimento humano) |
| `results/evaluations/blind_eval_D4_template.csv` | Template D4 por grupo |
| `results/evaluations/llm_judge_*.csv` | Scores do LLM-judge (se usado) |
| `results/reports/evaluation_matrix.csv` | Matriz de avaliação (estrutura da Tabela 8) |
| `results/reports/consolidated_scores.csv` | Score final por par (Equação 1) |
| `results/reports/analysis.md` | Médias por prompt/modelo, ranking e leitura H0/H1 |

## Rubrica e cálculo (Seção 4.4)

Cada saída é avaliada em 4 dimensões (escala 1–5):

- **D1 — Completude**, **D2 — Precisão Técnica**, **D3 — Necessidade de Edição**: por execução.
- **D4 — Estabilidade entre Execuções**: uma vez por par, comparando as 3 saídas.

```
Score(Pi, Mj) = média_{k=1..3}(D1_k + D2_k + D3_k) + D4      (máx. 20)
```

## Notas de fidelidade ao desenho experimental

- **Sessões isoladas**: cada submissão é uma chamada independente, sem histórico.
- **Intervalo de 30s** entre execuções do mesmo par (reduz cache/correlação).
- **Sem ajuste de temperatura**: usa a configuração padrão de cada modelo (variável de controle).
- **Avaliação cega**: identificadores anonimizados; o mapeamento só é usado na consolidação.
- **Resumível**: o estado fica em `results/run_state.json`; reexecutar pula o que já foi feito.

## Solução de problemas

| Sintoma | Causa provável | Como resolver |
|---|---|---|
| `GOOGLE_API_KEY não definida` | `.env` ausente ou sem a chave | Copie `.env.example` para `.env` e preencha a chave. |
| `check` falha no `llama` com erro de conexão | Ollama não está rodando | Instale/abra o Ollama; confirme com `ollama list`. |
| `Modelo 'llama3.1:8b' não encontrado` | Modelo não baixado | `ollama pull llama3.1:8b`. |
| `ModuleNotFoundError` (yaml, google, ollama) | Dependências não instaladas / venv não ativa | Ative a venv e rode `pip install -r requirements.txt`. |
| Geração do Llama muito lenta | Rodando em CPU | Normal; aguarde ou use uma máquina com GPU. Dá para rodar só o Gemini com `run --model gemini`. |
| Resposta vazia do Gemini | Filtro de segurança ou cota | A submissão é registrada como erro; rode `run` de novo para repetir só as pendentes. |
| Quero recomeçar do zero | — | Apague a pasta `results/` (ou só `results/run_state.json` para re-submeter). |

> Você pode rodar parcialmente enquanto prepara o ambiente:
> `python run.py run --model gemini` (só o Gemini) ou `--prompt P1` (só um prompt).
> O experimento **completo** do artigo, porém, exige os dois modelos e os seis prompts.