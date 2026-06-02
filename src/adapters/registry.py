"""Fábrica de adapters a partir da especificação do modelo."""

from __future__ import annotations

from .base import ModelAdapter
from .gemini_adapter import GeminiAdapter
from .ollama_adapter import OllamaAdapter
from ..models import ModelSpec

_ADAPTERS = {
    "gemini": GeminiAdapter,
    "ollama": OllamaAdapter,
}


def build_adapter(spec: ModelSpec) -> ModelAdapter:
    try:
        cls = _ADAPTERS[spec.adapter]
    except KeyError as exc:
        raise KeyError(
            f"Adapter desconhecido: '{spec.adapter}'. "
            f"Opções: {', '.join(_ADAPTERS)}"
        ) from exc
    return cls(spec)
