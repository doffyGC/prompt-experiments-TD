"""Rubrica de avaliação (Seção 4.4 do artigo).

Quatro dimensões independentes, pontuadas de 1 a 5. D1–D3 são avaliadas por
execução individual; D4 é atribuída uma única vez por par (modelo, prompt),
após comparação das três execuções.

A pontuação final de cada par é dada pela Equação 1:

    Score(Pi, Mj) = [ Σ_{k=1..3} (D1_k + D2_k + D3_k) ] / 3  +  D4

ou seja, a média das somas (D1+D2+D3) das três execuções, somada a D4.
Pontuação máxima: 15 (por execução, em média) + 5 (D4) = 20 pontos.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

SCALE_MIN = 1
SCALE_MAX = 5

# Dimensões por execução (D1–D3) e por par (D4).
PER_EXECUTION_DIMENSIONS = ["D1", "D2", "D3"]
PER_PAIR_DIMENSIONS = ["D4"]
ALL_DIMENSIONS = PER_EXECUTION_DIMENSIONS + PER_PAIR_DIMENSIONS


@dataclass(frozen=True)
class Dimension:
    code: str
    name: str
    description: str
    criteria: Dict[int, str]  # nota -> descrição do critério


D1 = Dimension(
    code="D1",
    name="Completude",
    description="Avalia se a saída contém os elementos esperados de um cenário ou "
    "caso de teste de desempenho.",
    criteria={
        1: "Saída genérica, sem nenhum elemento técnico de teste de desempenho.",
        2: "Menciona vagamente carga ou usuários, sem estrutura identificável.",
        3: "Contém alguns elementos (ex.: objetivo e tipo de teste), mas faltam métricas ou critérios.",
        4: "Contém a maioria dos elementos esperados, com pequenas omissões.",
        5: "Contém todos os elementos: nome, objetivo, tipo de teste, perfil de carga, métricas e critérios de aceite.",
    },
)

D2 = Dimension(
    code="D2",
    name="Precisão Técnica",
    description="Avalia se os termos, valores e conceitos de teste de desempenho "
    "estão corretos e aplicáveis ao contexto do sistema-alvo.",
    criteria={
        1: "Termos incorretos ou inaplicáveis ao domínio de teste de desempenho.",
        2: "Terminologia superficial, sem valores concretos ou métricas reais.",
        3: "Termos corretos, mas valores genéricos ou sem relação com o sistema-alvo.",
        4: "Terminologia correta e valores plausíveis, com pequenas imprecisões.",
        5: "Terminologia precisa, métricas mensuráveis e thresholds numéricos justificáveis para o sistema-alvo.",
    },
)

D3 = Dimension(
    code="D3",
    name="Necessidade de Edição",
    description="Avalia o esforço humano necessário para tornar a saída utilizável "
    "na prática.",
    criteria={
        1: "Inutilizável; requer reescrita completa.",
        2: "Requer edições substanciais em estrutura e conteúdo.",
        3: "Requer edições moderadas em partes específicas.",
        4: "Requer apenas ajustes pontuais ou revisão de valores.",
        5: "Pode ser usado diretamente com edição mínima ou nenhuma.",
    },
)

D4 = Dimension(
    code="D4",
    name="Estabilidade entre Execuções",
    description="Avalia a consistência da saída quando o mesmo prompt é executado "
    "três vezes no mesmo modelo. Atribuída após comparação direta das três saídas.",
    criteria={
        1: "Saídas completamente diferentes nas três execuções (estrutura, conteúdo e valores divergem).",
        2: "Divergência significativa em pelo menos duas execuções.",
        3: "Estrutura semelhante, mas conteúdo varia consideravelmente entre execuções.",
        4: "Pequenas variações de conteúdo; estrutura consistente.",
        5: "Saídas essencialmente equivalentes nas três execuções.",
    },
)

DIMENSIONS: Dict[str, Dimension] = {d.code: d for d in (D1, D2, D3, D4)}


def validate_score(dimension: str, value: int) -> int:
    if dimension not in DIMENSIONS:
        raise ValueError(f"Dimensão inválida: {dimension}")
    if not (SCALE_MIN <= value <= SCALE_MAX):
        raise ValueError(
            f"{dimension} = {value} fora da escala [{SCALE_MIN}, {SCALE_MAX}]."
        )
    return value


def pair_score(d1: List[float], d2: List[float], d3: List[float], d4: float) -> float:
    """Calcula Score(Pi, Mj) pela Equação 1.

    Args:
        d1, d2, d3: listas com as notas das execuções (uma por execução).
        d4: nota única de estabilidade do par.
    """
    if not (len(d1) == len(d2) == len(d3)) or len(d1) == 0:
        raise ValueError("D1, D2 e D3 devem ter o mesmo número (>0) de execuções.")
    n = len(d1)
    soma = sum(d1[k] + d2[k] + d3[k] for k in range(n))
    return soma / n + d4
