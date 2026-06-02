"""Estruturas de dados centrais do experimento.

Representam os elementos do desenho experimental: prompts controlados,
especificações de modelo e o resultado de uma execução (submissão) individual.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Optional


@dataclass(frozen=True)
class Prompt:
    """Um prompt controlado (variável independente)."""

    id: str                  # ex.: "P1"
    text: str                # texto completo submetido ao modelo
    style: str               # ex.: "Livre (baseline)"
    main_characteristic: str # ex.: "Sem estrutura, linguagem natural mínima"


@dataclass(frozen=True)
class ModelSpec:
    """Especificação de um LLM avaliado (Tabela 1)."""

    id: str            # identificador curto usado nos nomes de arquivo, ex.: "gemini"
    display_name: str  # ex.: "Gemini 2.0 Flash"
    adapter: str       # qual adapter instanciar: "gemini" | "ollama"
    model_name: str    # nome técnico do modelo, ex.: "gemini-2.0-flash"
    provider: str = ""
    category: str = ""


@dataclass
class ExecutionResult:
    """Resultado de uma submissão (um par prompt/modelo em uma das 3 execuções)."""

    model_id: str
    prompt_id: str
    execution_index: int          # 1, 2 ou 3
    output_text: str
    started_at: str               # ISO-8601 UTC
    finished_at: str              # ISO-8601 UTC
    model_name: str = ""
    error: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    @property
    def code(self) -> str:
        """Código identificador [modelo]_[prompt]_[execução] (Seção 5.3, item 3)."""
        return f"{self.model_id}_{self.prompt_id}_{self.execution_index}"

    @property
    def filename(self) -> str:
        return f"{self.code}.txt"

    def to_dict(self) -> dict:
        return asdict(self)


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
