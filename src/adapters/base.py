"""Interface comum a todos os adapters de modelo."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import ModelSpec


class ModelAdapter(ABC):
    """Contrato mínimo para submeter um prompt a um LLM em sessão isolada.

    Cada chamada a `generate` representa uma sessão independente, sem histórico
    de conversa anterior (Seção 5.3, item 2 do artigo).
    """

    def __init__(self, spec: ModelSpec):
        self.spec = spec

    @abstractmethod
    def generate(self, prompt_text: str) -> str:
        """Submete `prompt_text` ao modelo e devolve o texto da resposta.

        Não deve definir temperatura nem outros parâmetros de amostragem:
        o experimento usa a configuração padrão de cada modelo (Tabela 7).
        """
        raise NotImplementedError

    def health_check(self) -> None:
        """Valida pré-condições (chaves, conectividade). Levanta exceção se inválido.

        Implementação padrão: sem verificação. Adapters concretos podem sobrescrever.
        """
        return None
