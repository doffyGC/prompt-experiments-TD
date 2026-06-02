"""Adapter para o Llama 3.1 8B executado localmente via Ollama.

Requer o servidor Ollama em execução e o modelo baixado:
    ollama pull llama3.1:8b
Opcionalmente respeita OLLAMA_HOST (padrão http://localhost:11434).
"""

from __future__ import annotations

import os

from .base import ModelAdapter
from ..models import ModelSpec


class OllamaAdapter(ModelAdapter):
    def __init__(self, spec: ModelSpec):
        super().__init__(spec)
        self._client_obj = None

    def _client(self):
        if self._client_obj is not None:
            return self._client_obj
        try:
            from ollama import Client
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "Pacote 'ollama' não instalado. Rode: pip install -r requirements.txt"
            ) from exc

        host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").strip()
        self._client_obj = Client(host=host)
        return self._client_obj

    def health_check(self) -> None:
        client = self._client()
        try:
            available = {m.get("model", m.get("name", "")) for m in client.list().get("models", [])}
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                f"Não foi possível conectar ao Ollama em "
                f"{os.environ.get('OLLAMA_HOST', 'http://localhost:11434')}. "
                f"O servidor está rodando? Detalhe: {exc}"
            ) from exc
        # Aviso brando: nomes podem vir com ou sem tag.
        if self.spec.model_name not in available and not any(
            self.spec.model_name.split(":")[0] in a for a in available
        ):
            raise RuntimeError(
                f"Modelo '{self.spec.model_name}' não encontrado no Ollama. "
                f"Rode: ollama pull {self.spec.model_name}"
            )

    def generate(self, prompt_text: str) -> str:
        client = self._client()
        # `generate` é stateless por chamada (sessão isolada, sem histórico).
        # Sem 'options': usa parâmetros padrão do modelo (sem ajuste de temperatura).
        response = client.generate(model=self.spec.model_name, prompt=prompt_text)
        text = response.get("response", "") if isinstance(response, dict) else getattr(response, "response", "")
        if not text:
            raise RuntimeError(f"Resposta vazia do Ollama para {self.spec.model_name}.")
        return text
