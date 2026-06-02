"""Adapter para o Gemini 2.0 Flash via Google AI Studio.

Requer a variável de ambiente GOOGLE_API_KEY e o pacote `google-generativeai`.
"""

from __future__ import annotations

import os

from .base import ModelAdapter
from ..models import ModelSpec


class GeminiAdapter(ModelAdapter):
    def __init__(self, spec: ModelSpec):
        super().__init__(spec)
        self._model = None  # inicialização preguiçosa

    def _client(self):
        if self._model is not None:
            return self._model

        api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError(
                "GOOGLE_API_KEY não definida. Crie um .env a partir de .env.example "
                "e preencha a chave do Google AI Studio."
            )

        try:
            import google.generativeai as genai
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "Pacote 'google-generativeai' não instalado. "
                "Rode: pip install -r requirements.txt"
            ) from exc

        genai.configure(api_key=api_key)
        # Sem generation_config: usa a configuração padrão do modelo (sem ajuste de
        # temperatura), conforme variável de controle da Tabela 7.
        self._model = genai.GenerativeModel(self.spec.model_name)
        return self._model

    def health_check(self) -> None:
        self._client()

    def generate(self, prompt_text: str) -> str:
        model = self._client()
        # Cada chamada cria uma requisição independente (sessão isolada, sem histórico).
        response = model.generate_content(prompt_text)
        text = getattr(response, "text", None)
        if not text:
            raise RuntimeError(
                f"Resposta vazia do Gemini para o modelo {self.spec.model_name}. "
                f"Possível bloqueio por filtros de segurança: {response}"
            )
        return text
