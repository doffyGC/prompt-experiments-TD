"""Anonimização das saídas para avaliação cega (Seção 5.4).

Gera, a partir dos 36 arquivos brutos:

  * cópias anonimizadas com identificadores neutros (output_01..output_36),
    embaralhadas por uma semente fixa, sem indicar prompt ou modelo;
  * um agrupamento anonimizado (G01..G12) que reúne as 3 execuções de um mesmo
    par (modelo, prompt) — necessário para avaliar D4 sem revelar a origem;
  * o mapeamento secreto (mapping.csv) blind_id -> (modelo, prompt, execução, grupo);
  * os templates de avaliação em branco que o avaliador humano preenche:
        - blind_eval_template.csv      (D1, D2, D3 por saída)
        - blind_eval_D4_template.csv   (D4 por grupo)

O mapeamento NÃO deve ser consultado pelo avaliador antes do preenchimento.
A consolidação usa o mapeamento para reverter a anonimização.
"""

from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Dict, List

from ..config import ExperimentConfig


MAPPING_FILE = "mapping.csv"
ANON_DIRNAME = "anonymized"
BLIND_TEMPLATE = "blind_eval_template.csv"
BLIND_D4_TEMPLATE = "blind_eval_D4_template.csv"


@dataclass
class BlindUnit:
    blind_id: str       # ex.: "output_07"
    group_id: str       # ex.: "G03"
    model_id: str
    prompt_id: str
    execution_index: int
    source_filename: str


def _expected_codes(cfg: ExperimentConfig):
    for prompt, model in product(cfg.prompts, cfg.models):
        for i in range(1, cfg.executions_per_pair + 1):
            yield model, prompt, i


def create_blind_set(cfg: ExperimentConfig) -> List[BlindUnit]:
    """Cria o conjunto anonimizado e os templates de avaliação em branco."""
    raw_dir = cfg.paths.raw_outputs
    anon_dir = cfg.paths.blind / ANON_DIRNAME
    anon_dir.mkdir(parents=True, exist_ok=True)

    # 1) Atribui um group_id anonimizado a cada par (modelo, prompt), embaralhado.
    pairs = [(m.id, p.id) for p, m in product(cfg.prompts, cfg.models)]
    rng = random.Random(cfg.blinding_seed)
    shuffled_pairs = pairs[:]
    rng.shuffle(shuffled_pairs)
    group_of: Dict[tuple, str] = {
        pair: f"G{idx:02d}" for idx, pair in enumerate(shuffled_pairs, start=1)
    }

    # 2) Coleta todas as saídas existentes e embaralha a ordem dos blind_ids.
    units_src: List[tuple] = []  # (model_id, prompt_id, exec, filename)
    missing: List[str] = []
    for model, prompt, i in _expected_codes(cfg):
        code = f"{model.id}_{prompt.id}_{i}"
        fname = f"{code}.txt"
        if (raw_dir / fname).exists():
            units_src.append((model.id, prompt.id, i, fname))
        else:
            missing.append(code)

    if missing:
        raise FileNotFoundError(
            "Saídas ausentes — rode a pipeline antes de anonimizar:\n  "
            + ", ".join(missing)
        )

    order = units_src[:]
    rng.shuffle(order)

    units: List[BlindUnit] = []
    for blind_idx, (model_id, prompt_id, exec_i, fname) in enumerate(order, start=1):
        blind_id = f"output_{blind_idx:02d}"
        group_id = group_of[(model_id, prompt_id)]
        # Copia o conteúdo para o arquivo anonimizado.
        content = (raw_dir / fname).read_text(encoding="utf-8")
        (anon_dir / f"{blind_id}.txt").write_text(content, encoding="utf-8")
        units.append(
            BlindUnit(
                blind_id=blind_id,
                group_id=group_id,
                model_id=model_id,
                prompt_id=prompt_id,
                execution_index=exec_i,
                source_filename=fname,
            )
        )

    _write_mapping(cfg, units)
    _write_blind_templates(cfg, units)
    return units


def _write_mapping(cfg: ExperimentConfig, units: List[BlindUnit]) -> None:
    path = cfg.paths.blind / MAPPING_FILE
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["blind_id", "group_id", "model_id", "prompt_id", "execution_index", "source_filename"])
        for u in sorted(units, key=lambda x: x.blind_id):
            w.writerow([u.blind_id, u.group_id, u.model_id, u.prompt_id, u.execution_index, u.source_filename])


def _write_blind_templates(cfg: ExperimentConfig, units: List[BlindUnit]) -> None:
    # Template D1–D3 (por saída anonimizada), ordenado por blind_id.
    d_path = cfg.paths.evaluations / BLIND_TEMPLATE
    with d_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["blind_id", "group_id", "D1", "D2", "D3"])
        for u in sorted(units, key=lambda x: x.blind_id):
            w.writerow([u.blind_id, u.group_id, "", "", ""])

    # Template D4 (por grupo), listando os blind_ids de cada grupo para comparação.
    groups: Dict[str, List[str]] = {}
    for u in units:
        groups.setdefault(u.group_id, []).append(u.blind_id)

    d4_path = cfg.paths.evaluations / BLIND_D4_TEMPLATE
    with d4_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group_id", "blind_ids_to_compare", "D4"])
        for gid in sorted(groups):
            ids = " | ".join(sorted(groups[gid]))
            w.writerow([gid, ids, ""])


def load_mapping(cfg: ExperimentConfig) -> List[BlindUnit]:
    path = cfg.paths.blind / MAPPING_FILE
    if not path.exists():
        raise FileNotFoundError(
            f"Mapeamento não encontrado em {path}. Rode a anonimização primeiro."
        )
    units: List[BlindUnit] = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            units.append(
                BlindUnit(
                    blind_id=row["blind_id"],
                    group_id=row["group_id"],
                    model_id=row["model_id"],
                    prompt_id=row["prompt_id"],
                    execution_index=int(row["execution_index"]),
                    source_filename=row["source_filename"],
                )
            )
    return units
