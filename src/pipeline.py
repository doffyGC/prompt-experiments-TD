"""Runner da pipeline experimental (Figura 1 do artigo).

Implementa o procedimento de execução iterativo sobre cada par (prompt, modelo):

    Preparação do material de entrada
        -> Selecionar próximo par (prompt, modelo)
            -> Submeter prompt (sessão isolada)
            -> Registrar saída em arquivo
            -> 3 execuções concluídas?  Não -> aguardar 30s -> repete
                                        Sim -> segue
        -> (todos os pares submetidos)

A etapa de avaliação (D1–D4) e a consolidação são tratadas por módulos próprios
(`evaluation/`), pois envolvem avaliador humano cego e/ou LLM-as-judge.

A pipeline é **resumível**: o estado de cada submissão é persistido em
`results/run_state.json`. Reexecutar pula submissões já concluídas, permitindo
retomar após interrupções sem repetir chamadas aos modelos.
"""

from __future__ import annotations

import json
import time
from itertools import product
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .adapters import build_adapter
from .config import ExperimentConfig
from .models import ExecutionResult, ModelSpec, Prompt, utcnow_iso

# Tipo do callback de log (permite injetar logging custom; padrão = print).
Logger = Callable[[str], None]


class ExperimentPipeline:
    def __init__(self, config: ExperimentConfig, logger: Optional[Logger] = None):
        self.cfg = config
        self.log = logger or (lambda msg: print(msg, flush=True))
        self._state: Dict[str, dict] = {}

    # ------------------------------------------------------------------ estado
    def _load_state(self) -> None:
        path = self.cfg.paths.run_state
        if path.exists():
            self._state = json.loads(path.read_text(encoding="utf-8"))
        else:
            self._state = {}

    def _save_state(self) -> None:
        self.cfg.paths.run_state.write_text(
            json.dumps(self._state, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _is_done(self, code: str) -> bool:
        entry = self._state.get(code)
        if not entry or entry.get("status") != "ok":
            return False
        # Confirma que o arquivo de saída ainda existe.
        out_file = self.cfg.paths.raw_outputs / f"{code}.txt"
        return out_file.exists()

    # -------------------------------------------------------------- preparação
    def prepare_input(self) -> str:
        """Etapa 1 da Figura 1: consolida a especificação da API (material único).

        Devolve o conteúdo da especificação e valida sua existência. O conteúdo
        está embutido nos próprios prompts (P2/P4/P5/P6); aqui garantimos que o
        documento-base canônico está presente e versionado.
        """
        spec_path = self.cfg.api_specification_path
        if not spec_path.exists():
            raise FileNotFoundError(
                f"Especificação da API não encontrada: {spec_path}"
            )
        return spec_path.read_text(encoding="utf-8")

    # --------------------------------------------------------------- execução
    def run(self, only_model: Optional[str] = None, only_prompt: Optional[str] = None) -> List[ExecutionResult]:
        """Executa o procedimento completo de submissão.

        Args:
            only_model: se informado, restringe a um id de modelo.
            only_prompt: se informado, restringe a um id de prompt.

        Returns:
            Lista de ExecutionResult das submissões realizadas nesta chamada
            (não inclui as puladas por já estarem concluídas).
        """
        self.cfg.paths.ensure()
        self._load_state()

        self.log("=" * 70)
        self.log("PREPARAÇÃO — consolidando material de entrada (especificação da API)")
        self.prepare_input()
        self.log(f"  Material: {self.cfg.api_specification_path}")

        models = [m for m in self.cfg.models if only_model in (None, m.id)]
        prompts = [p for p in self.cfg.prompts if only_prompt in (None, p.id)]
        pairs = list(product(prompts, models))

        self.log(
            f"Pares a processar: {len(pairs)} "
            f"({len(prompts)} prompts x {len(models)} modelos) "
            f"x {self.cfg.executions_per_pair} execuções"
        )

        produced: List[ExecutionResult] = []

        # Loop externo: SELECIONAR PRÓXIMO PAR (prompt, modelo)
        for pair_idx, (prompt, model) in enumerate(pairs, start=1):
            self.log("-" * 70)
            self.log(
                f"[Par {pair_idx}/{len(pairs)}] modelo='{model.id}' prompt='{prompt.id}' "
                f"({prompt.style})"
            )
            adapter = build_adapter(model)

            # Loop interno: repetir até 3 EXECUÇÕES CONCLUÍDAS
            for exec_index in range(1, self.cfg.executions_per_pair + 1):
                code = f"{model.id}_{prompt.id}_{exec_index}"

                if self._is_done(code):
                    self.log(f"  exec {exec_index}: já concluída — pulando ({code}.txt)")
                    continue

                # AGUARDAR 30s antes de execuções subsequentes do mesmo par
                # (reduz efeitos de cache/correlação — Seção 5.3, item 2).
                if exec_index > 1:
                    delay = self.cfg.delay_between_executions_seconds
                    self.log(f"  aguardando {delay}s antes da execução {exec_index}...")
                    time.sleep(delay)

                result = self._submit(adapter, model, prompt, exec_index)
                self._register(result)  # REGISTRAR SAÍDA EM ARQUIVO
                produced.append(result)

                if result.error:
                    self.log(f"  exec {exec_index}: ERRO — {result.error}")
                else:
                    chars = len(result.output_text)
                    self.log(f"  exec {exec_index}: ok ({chars} chars) -> {result.filename}")

        self.log("=" * 70)
        ok = sum(1 for e in self._state.values() if e.get("status") == "ok")
        self.log(f"Submissões concluídas no total: {ok}/{self.cfg.total_submissions}")
        return produced

    # --------------------------------------------------------------- internos
    def _submit(self, adapter, model: ModelSpec, prompt: Prompt, exec_index: int) -> ExecutionResult:
        """SUBMETER PROMPT em sessão isolada."""
        started = utcnow_iso()
        error = None
        output = ""
        try:
            output = adapter.generate(prompt.text)
        except Exception as exc:  # noqa: BLE001 — registramos o erro e seguimos
            error = f"{type(exc).__name__}: {exc}"
        finished = utcnow_iso()

        return ExecutionResult(
            model_id=model.id,
            prompt_id=prompt.id,
            execution_index=exec_index,
            output_text=output,
            started_at=started,
            finished_at=finished,
            model_name=model.model_name,
            error=error,
        )

    def _register(self, result: ExecutionResult) -> None:
        """REGISTRAR SAÍDA: grava o arquivo texto e atualiza o estado."""
        if not result.error:
            out_path = self.cfg.paths.raw_outputs / result.filename
            out_path.write_text(result.output_text, encoding="utf-8")

        self._state[result.code] = {
            "model_id": result.model_id,
            "prompt_id": result.prompt_id,
            "execution_index": result.execution_index,
            "model_name": result.model_name,
            "status": "error" if result.error else "ok",
            "error": result.error,
            "started_at": result.started_at,
            "finished_at": result.finished_at,
            "filename": result.filename if not result.error else None,
        }
        self._save_state()

    # ---------------------------------------------------------------- status
    def status(self) -> dict:
        """Resumo do progresso das submissões."""
        self._load_state()
        total = self.cfg.total_submissions
        done = sum(1 for c in self._expected_codes() if self._is_done(c))
        errors = [c for c, e in self._state.items() if e.get("status") == "error"]
        pending = [c for c in self._expected_codes() if not self._is_done(c)]
        return {
            "total": total,
            "done": done,
            "pending": pending,
            "errors": errors,
        }

    def _expected_codes(self) -> List[str]:
        codes = []
        for prompt, model in product(self.cfg.prompts, self.cfg.models):
            for i in range(1, self.cfg.executions_per_pair + 1):
                codes.append(f"{model.id}_{prompt.id}_{i}")
        return codes
