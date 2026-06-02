"""LLM-as-judge: avaliação automática opcional das saídas pela rubrica D1–D4.

Complementa (não substitui) o avaliador humano. Lê as saídas anonimizadas e
produz scores no MESMO formato dos templates manuais, de modo que a consolidação
trate ambas as fontes de forma intercambiável:

    llm_judge_scores.csv       (blind_id, group_id, D1, D2, D3)
    llm_judge_D4_scores.csv    (group_id, D4)

O modelo-juiz é definido em config.yaml -> llm_judge. As pontuações vêm
acompanhadas de uma justificativa, salva em llm_judge_rationales.json para
auditoria.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Dict, List

from ..adapters import build_adapter
from ..config import ExperimentConfig
from ..models import ModelSpec
from . import rubric
from .blinding import ANON_DIRNAME, load_mapping, BlindUnit

JUDGE_SCORES = "llm_judge_scores.csv"
JUDGE_D4_SCORES = "llm_judge_D4_scores.csv"
JUDGE_RATIONALES = "llm_judge_rationales.json"


def _rubric_block(dimension_codes: List[str]) -> str:
    lines = []
    for code in dimension_codes:
        d = rubric.DIMENSIONS[code]
        lines.append(f"{d.code} — {d.name}: {d.description}")
        for score in sorted(d.criteria):
            lines.append(f"    {score} = {d.criteria[score]}")
    return "\n".join(lines)


def _parse_json(text: str) -> dict:
    """Extrai o primeiro objeto JSON de uma resposta possivelmente cercada por texto."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        raise ValueError(f"Resposta do juiz sem JSON reconhecível: {text[:200]!r}")
    return json.loads(match.group(0))


def _build_judge(cfg: ExperimentConfig):
    spec = ModelSpec(
        id="judge",
        display_name="LLM Judge",
        adapter=cfg.llm_judge.adapter,
        model_name=cfg.llm_judge.model_name,
    )
    return build_adapter(spec)


def _score_d1d3(judge, output_text: str) -> dict:
    prompt = f"""You are an impartial evaluator of performance test artifacts.
Score the OUTPUT below on three independent dimensions, each on an integer scale from 1 to 5,
strictly following the rubric. Do not reward verbosity; judge against the criteria only.

RUBRIC:
{_rubric_block(["D1", "D2", "D3"])}

OUTPUT TO EVALUATE:
\"\"\"
{output_text}
\"\"\"

Respond ONLY with a JSON object of the form:
{{"D1": <int>, "D2": <int>, "D3": <int>, "rationale": "<one short sentence per dimension>"}}"""
    raw = judge.generate(prompt)
    data = _parse_json(raw)
    return {
        "D1": rubric.validate_score("D1", int(data["D1"])),
        "D2": rubric.validate_score("D2", int(data["D2"])),
        "D3": rubric.validate_score("D3", int(data["D3"])),
        "rationale": data.get("rationale", ""),
    }


def _score_d4(judge, outputs: List[str]) -> dict:
    joined = "\n\n".join(
        f"--- EXECUTION {i + 1} ---\n{txt}" for i, txt in enumerate(outputs)
    )
    prompt = f"""You are an impartial evaluator. The same prompt was run {len(outputs)} times on the
same model, producing the executions below. Score their STABILITY (consistency across runs)
on an integer scale from 1 to 5, strictly following the rubric.

RUBRIC:
{_rubric_block(["D4"])}

EXECUTIONS:
{joined}

Respond ONLY with a JSON object of the form:
{{"D4": <int>, "rationale": "<one short sentence>"}}"""
    raw = judge.generate(prompt)
    data = _parse_json(raw)
    return {
        "D4": rubric.validate_score("D4", int(data["D4"])),
        "rationale": data.get("rationale", ""),
    }


def run_judge(cfg: ExperimentConfig, logger=None) -> None:
    log = logger or (lambda m: print(m, flush=True))
    units = load_mapping(cfg)
    anon_dir = cfg.paths.blind / ANON_DIRNAME
    judge = _build_judge(cfg)

    rationales: Dict[str, dict] = {}

    # D1–D3 por saída.
    log(f"LLM-judge: pontuando D1–D3 de {len(units)} saídas com "
        f"'{cfg.llm_judge.model_name}'...")
    d13_rows = []
    for u in sorted(units, key=lambda x: x.blind_id):
        text = (anon_dir / f"{u.blind_id}.txt").read_text(encoding="utf-8")
        scored = _score_d1d3(judge, text)
        d13_rows.append([u.blind_id, u.group_id, scored["D1"], scored["D2"], scored["D3"]])
        rationales[u.blind_id] = {"rationale": scored["rationale"]}
        log(f"  {u.blind_id}: D1={scored['D1']} D2={scored['D2']} D3={scored['D3']}")

    scores_path = cfg.paths.evaluations / JUDGE_SCORES
    with scores_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["blind_id", "group_id", "D1", "D2", "D3"])
        w.writerows(d13_rows)

    # D4 por grupo.
    groups: Dict[str, List[BlindUnit]] = {}
    for u in units:
        groups.setdefault(u.group_id, []).append(u)

    log(f"LLM-judge: pontuando D4 de {len(groups)} grupos...")
    d4_rows = []
    for gid in sorted(groups):
        members = sorted(groups[gid], key=lambda x: x.execution_index)
        outputs = [(anon_dir / f"{m.blind_id}.txt").read_text(encoding="utf-8") for m in members]
        scored = _score_d4(judge, outputs)
        d4_rows.append([gid, scored["D4"]])
        rationales[gid] = {"rationale": scored["rationale"]}
        log(f"  {gid}: D4={scored['D4']}")

    d4_path = cfg.paths.evaluations / JUDGE_D4_SCORES
    with d4_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group_id", "D4"])
        w.writerows(d4_rows)

    (cfg.paths.evaluations / JUDGE_RATIONALES).write_text(
        json.dumps(rationales, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log(f"LLM-judge concluído. Scores em {scores_path.name} e {d4_path.name}.")
