"""Carregamento e validação da configuração do experimento.

Lê `config/config.yaml`, o manifesto de prompts e as variáveis de ambiente (.env),
expondo objetos tipados para o restante da pipeline.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import List

import yaml
from dotenv import load_dotenv

from .models import ModelSpec, Prompt

# Raiz do projeto = diretório-pai de src/
ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Paths:
    raw_outputs: Path
    blind: Path
    evaluations: Path
    reports: Path
    run_state: Path

    def ensure(self) -> None:
        for p in (self.raw_outputs, self.blind, self.evaluations, self.reports):
            p.mkdir(parents=True, exist_ok=True)
        self.run_state.parent.mkdir(parents=True, exist_ok=True)


@dataclass
class LLMJudgeConfig:
    enabled: bool
    adapter: str
    model_name: str


@dataclass
class ExperimentConfig:
    executions_per_pair: int
    delay_between_executions_seconds: int
    isolated_sessions: bool
    blinding_seed: int
    models: List[ModelSpec]
    prompts: List[Prompt]
    api_specification_path: Path
    llm_judge: LLMJudgeConfig
    paths: Paths

    @property
    def total_submissions(self) -> int:
        return len(self.prompts) * len(self.models) * self.executions_per_pair

    def model(self, model_id: str) -> ModelSpec:
        for m in self.models:
            if m.id == model_id:
                return m
        raise KeyError(f"Modelo desconhecido: {model_id}")


def _resolve(path_str: str) -> Path:
    p = Path(path_str)
    return p if p.is_absolute() else (ROOT / p)


def _load_prompts(manifest_path: Path) -> List[Prompt]:
    data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    prompts: List[Prompt] = []
    base = manifest_path.parent
    for entry in data["prompts"]:
        text = (base / entry["file"]).read_text(encoding="utf-8").strip()
        prompts.append(
            Prompt(
                id=entry["id"],
                text=text,
                style=entry.get("style", ""),
                main_characteristic=entry.get("main_characteristic", ""),
            )
        )
    return prompts


def load_config(config_path: str | os.PathLike | None = None) -> ExperimentConfig:
    """Carrega a configuração completa do experimento."""
    load_dotenv(ROOT / ".env")

    cfg_path = Path(config_path) if config_path else (ROOT / "config" / "config.yaml")
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    exp = raw["experiment"]
    models = [
        ModelSpec(
            id=m["id"],
            display_name=m["display_name"],
            adapter=m["adapter"],
            model_name=m["model_name"],
            provider=m.get("provider", ""),
            category=m.get("category", ""),
        )
        for m in raw["models"]
    ]

    prompts = _load_prompts(_resolve(raw["prompts"]["manifest"]))

    paths_raw = raw["paths"]
    paths = Paths(
        raw_outputs=_resolve(paths_raw["raw_outputs"]),
        blind=_resolve(paths_raw["blind"]),
        evaluations=_resolve(paths_raw["evaluations"]),
        reports=_resolve(paths_raw["reports"]),
        run_state=_resolve(paths_raw["run_state"]),
    )

    judge_raw = raw.get("llm_judge", {})
    judge = LLMJudgeConfig(
        enabled=bool(judge_raw.get("enabled", False)),
        adapter=judge_raw.get("adapter", "gemini"),
        model_name=judge_raw.get("model_name", "gemini-2.0-flash"),
    )

    return ExperimentConfig(
        executions_per_pair=int(exp["executions_per_pair"]),
        delay_between_executions_seconds=int(exp["delay_between_executions_seconds"]),
        isolated_sessions=bool(exp.get("isolated_sessions", True)),
        blinding_seed=int(exp.get("blinding_seed", 42)),
        models=models,
        prompts=prompts,
        api_specification_path=_resolve(raw["input"]["api_specification"]),
        llm_judge=judge,
        paths=paths,
    )
