"""Consolidação dos scores e análise comparativa (Seções 4.4, 5.3 e 5.5).

Reverte a anonimização usando o mapeamento, calcula o Score de cada par
(prompt, modelo) pela Equação 1 e produz as planilhas e o relatório:

    evaluation_matrix.csv     — matriz de avaliação (estrutura da Tabela 8)
    consolidated_scores.csv   — score final por par (Equação 1)
    analysis.md               — médias por prompt/modelo e ranking

A fonte das notas é selecionável:
    source="manual"  -> blind_eval_template.csv + blind_eval_D4_template.csv
    source="judge"   -> llm_judge_scores.csv    + llm_judge_D4_scores.csv
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List, Tuple

from ..config import ExperimentConfig
from . import rubric
from .blinding import (
    BLIND_TEMPLATE,
    BLIND_D4_TEMPLATE,
    load_mapping,
    BlindUnit,
)
from .llm_judge import JUDGE_SCORES, JUDGE_D4_SCORES

SOURCES = {
    "manual": (BLIND_TEMPLATE, BLIND_D4_TEMPLATE),
    "judge": (JUDGE_SCORES, JUDGE_D4_SCORES),
}


def _read_d13(path: Path) -> Dict[str, Dict[str, int]]:
    """blind_id -> {D1, D2, D3}. Linhas em branco são rejeitadas."""
    scores: Dict[str, Dict[str, int]] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            bid = row["blind_id"].strip()
            try:
                d1 = rubric.validate_score("D1", int(row["D1"]))
                d2 = rubric.validate_score("D2", int(row["D2"]))
                d3 = rubric.validate_score("D3", int(row["D3"]))
            except (ValueError, KeyError) as exc:
                raise ValueError(
                    f"Nota D1–D3 ausente/ inválida para {bid} em {path.name}: {exc}"
                ) from exc
            scores[bid] = {"D1": d1, "D2": d2, "D3": d3}
    return scores


def _read_d4(path: Path) -> Dict[str, int]:
    """group_id -> D4."""
    scores: Dict[str, int] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            gid = row["group_id"].strip()
            try:
                scores[gid] = rubric.validate_score("D4", int(row["D4"]))
            except (ValueError, KeyError) as exc:
                raise ValueError(
                    f"Nota D4 ausente/ inválida para {gid} em {path.name}: {exc}"
                ) from exc
    return scores


def consolidate(cfg: ExperimentConfig, source: str = "manual", logger=None) -> Path:
    log = logger or (lambda m: print(m, flush=True))
    if source not in SOURCES:
        raise ValueError(f"source deve ser um de {list(SOURCES)}; recebido {source!r}")

    d13_file, d4_file = SOURCES[source]
    d13_path = cfg.paths.evaluations / d13_file
    d4_path = cfg.paths.evaluations / d4_file
    for p in (d13_path, d4_path):
        if not p.exists():
            raise FileNotFoundError(
                f"Arquivo de scores não encontrado: {p}\n"
                f"(fonte '{source}'). Preencha o template manual ou rode o LLM-judge."
            )

    units = load_mapping(cfg)
    by_blind = {u.blind_id: u for u in units}
    d13 = _read_d13(d13_path)
    d4 = _read_d4(d4_path)

    # Matriz de avaliação por execução (estrutura da Tabela 8), com origem revelada.
    matrix_rows: List[dict] = []
    # Agrupa por par (model_id, prompt_id) para a Equação 1.
    by_pair: Dict[Tuple[str, str], List[BlindUnit]] = {}
    for bid, scores in d13.items():
        u = by_blind[bid]
        matrix_rows.append(
            {
                "prompt": u.prompt_id,
                "model": u.model_id,
                "execution": u.execution_index,
                "blind_id": bid,
                "group_id": u.group_id,
                "D1": scores["D1"],
                "D2": scores["D2"],
                "D3": scores["D3"],
                "D4": d4.get(u.group_id, ""),
            }
        )
        by_pair.setdefault((u.model_id, u.prompt_id), []).append(u)

    matrix_rows.sort(key=lambda r: (r["prompt"], r["model"], r["execution"]))
    matrix_path = cfg.paths.reports / "evaluation_matrix.csv"
    _write_csv(matrix_path, ["prompt", "model", "execution", "blind_id", "group_id", "D1", "D2", "D3", "D4"], matrix_rows)

    # Score por par (Equação 1).
    consolidated: List[dict] = []
    for (model_id, prompt_id), members in by_pair.items():
        members = sorted(members, key=lambda x: x.execution_index)
        d1 = [d13[m.blind_id]["D1"] for m in members]
        d2 = [d13[m.blind_id]["D2"] for m in members]
        d3 = [d13[m.blind_id]["D3"] for m in members]
        gid = members[0].group_id
        if gid not in d4:
            raise ValueError(f"D4 ausente para o grupo {gid} (par {model_id}/{prompt_id}).")
        d4_val = d4[gid]
        score = rubric.pair_score(d1, d2, d3, d4_val)
        consolidated.append(
            {
                "prompt": prompt_id,
                "model": model_id,
                "n_exec": len(members),
                "D1_mean": round(sum(d1) / len(d1), 3),
                "D2_mean": round(sum(d2) / len(d2), 3),
                "D3_mean": round(sum(d3) / len(d3), 3),
                "D4": d4_val,
                "score": round(score, 3),
            }
        )

    consolidated.sort(key=lambda r: (r["prompt"], r["model"]))
    cons_path = cfg.paths.reports / "consolidated_scores.csv"
    _write_csv(
        cons_path,
        ["prompt", "model", "n_exec", "D1_mean", "D2_mean", "D3_mean", "D4", "score"],
        consolidated,
    )

    _write_analysis(cfg, consolidated, source, log)
    log(f"Consolidação concluída (fonte '{source}').")
    log(f"  Matriz:       {matrix_path}")
    log(f"  Scores:       {cons_path}")
    log(f"  Análise:      {cfg.paths.reports / 'analysis.md'}")
    return cons_path


def _write_csv(path: Path, header: List[str], rows: List[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        w.writerows(rows)


def _mean(values: List[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def _write_analysis(cfg: ExperimentConfig, consolidated: List[dict], source: str, log) -> None:
    prompts = [p.id for p in cfg.prompts]
    models = [m.id for m in cfg.models]
    prompt_meta = {p.id: p for p in cfg.prompts}

    lines: List[str] = []
    lines.append("# Análise dos resultados\n")
    lines.append(f"Fonte das notas: **{source}**.\n")
    lines.append(
        "Score por par calculado pela Equação 1: "
        "`Score = média_execuções(D1+D2+D3) + D4` (máx. 20).\n"
    )

    # Tabela: score por (prompt x modelo).
    lines.append("## Score por par (prompt × modelo)\n")
    header = "| Prompt | Estilo | " + " | ".join(models) + " | Média prompt |"
    sep = "|" + "---|" * (len(models) + 3)
    lines.append(header)
    lines.append(sep)
    by_key = {(r["prompt"], r["model"]): r["score"] for r in consolidated}
    prompt_means: Dict[str, float] = {}
    for pid in prompts:
        vals = []
        cells = []
        for mid in models:
            v = by_key.get((pid, mid))
            cells.append(f"{v:.2f}" if v is not None else "—")
            if v is not None:
                vals.append(v)
        prompt_means[pid] = _mean(vals)
        style = prompt_meta[pid].style if pid in prompt_meta else ""
        lines.append(f"| {pid} | {style} | " + " | ".join(cells) + f" | {prompt_means[pid]:.2f} |")
    lines.append("")

    # Médias por modelo.
    lines.append("## Média por modelo\n")
    lines.append("| Modelo | Score médio |")
    lines.append("|---|---|")
    for mid in models:
        vals = [r["score"] for r in consolidated if r["model"] == mid]
        lines.append(f"| {mid} | {_mean(vals):.2f} |")
    lines.append("")

    # Ranking dos pares.
    lines.append("## Ranking dos pares (maior score primeiro)\n")
    lines.append("| # | Prompt | Modelo | Score |")
    lines.append("|---|---|---|---|")
    for i, r in enumerate(sorted(consolidated, key=lambda x: x["score"], reverse=True), start=1):
        lines.append(f"| {i} | {r['prompt']} | {r['model']} | {r['score']:.2f} |")
    lines.append("")

    # Leitura H0/H1: tendência de prompts mais estruturados (P6 > ... > P1).
    lines.append("## Tendência por estruturação (apoio à análise de H0/H1)\n")
    lines.append(
        "Hipótese H1: prompts mais estruturados (P6) tendem a superar prompts livres (P1).\n"
    )
    lines.append("| Prompt | Score médio |")
    lines.append("|---|---|")
    for pid in prompts:
        lines.append(f"| {pid} | {prompt_means[pid]:.2f} |")
    if prompt_means.get("P1") is not None and prompt_means.get("P6") is not None:
        delta = prompt_means["P6"] - prompt_means["P1"]
        sentido = "superior" if delta > 0 else ("inferior" if delta < 0 else "igual")
        lines.append("")
        lines.append(
            f"Diferença P6 − P1 = **{delta:+.2f}** (P6 {sentido} a P1). "
            "Dada a escala reduzida do quasi-experimento, esta é uma inspeção de "
            "padrões de pontuação, sem afirmação de significância estatística."
        )
    lines.append("")

    (cfg.paths.reports / "analysis.md").write_text("\n".join(lines), encoding="utf-8")
