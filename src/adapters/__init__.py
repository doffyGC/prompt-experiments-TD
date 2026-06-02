"""Adapters de modelos: encapsulam a submissão de prompts a cada LLM."""

from .base import ModelAdapter
from .registry import build_adapter

__all__ = ["ModelAdapter", "build_adapter"]
