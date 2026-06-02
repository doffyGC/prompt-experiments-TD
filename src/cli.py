"""Interface de linha de comando da pipeline experimental.

Subcomandos (mapeiam as etapas da Figura 1):

    info         Mostra a configuração carregada (prompts, modelos, totais).
    check        Valida acesso aos modelos (chaves/Ollama) sem submeter nada.
    run          Executa as submissões (Preparação -> Submissão -> Registro).
    status       Mostra o progresso das submissões.
    blind        Anonimiza as saídas e gera os templates de avaliação cega.
    judge        Roda o LLM-as-judge (avaliação automática opcional).
    consolidate  Calcula os scores (Equação 1) e gera o relatório de análise.
    all          run -> blind -> [judge] -> consolidate, em sequência.

Uso:
    python -m src.cli <subcomando> [opções]
    python run.py <subcomando> [opções]
"""

from __future__ import annotations

import argparse
import sys

from .config import load_config
from .pipeline import ExperimentPipeline


def _cmd_info(args) -> int:
    cfg = load_config(args.config)
    print("Configuração do experimento")
    print("=" * 70)
    print(f"Execuções por par : {cfg.executions_per_pair}")
    print(f"Intervalo entre exec.: {cfg.delay_between_executions_seconds}s")
    print(f"Total de submissões : {cfg.total_submissions}")
    print(f"Especificação API : {cfg.api_specification_path}")
    print("\nModelos:")
    for m in cfg.models:
        print(f"  - {m.id:8s} {m.display_name} [{m.adapter}:{m.model_name}] ({m.category})")
    print("\nPrompts:")
    for p in cfg.prompts:
        print(f"  - {p.id}: {p.style} — {p.main_characteristic}")
    print(f"\nLLM-judge: {'habilitado' if cfg.llm_judge.enabled else 'desabilitado'} "
          f"({cfg.llm_judge.model_name})")
    return 0


def _cmd_check(args) -> int:
    from .adapters import build_adapter

    cfg = load_config(args.config)
    rc = 0
    for m in cfg.models:
        try:
            build_adapter(m).health_check()
            print(f"[ok]   {m.id}: {m.display_name} acessível")
        except Exception as exc:  # noqa: BLE001
            rc = 1
            print(f"[FAIL] {m.id}: {exc}")
    return rc


def _cmd_run(args) -> int:
    cfg = load_config(args.config)
    pipe = ExperimentPipeline(cfg)
    pipe.run(only_model=args.model, only_prompt=args.prompt)
    return 0


def _cmd_status(args) -> int:
    cfg = load_config(args.config)
    st = ExperimentPipeline(cfg).status()
    print(f"Submissões concluídas: {st['done']}/{st['total']}")
    if st["errors"]:
        print(f"Com erro ({len(st['errors'])}): " + ", ".join(st["errors"]))
    if st["pending"]:
        print(f"Pendentes ({len(st['pending'])}): " + ", ".join(st["pending"]))
    if not st["pending"] and not st["errors"]:
        print("Todas as submissões foram concluídas com sucesso.")
    return 0


def _cmd_blind(args) -> int:
    from .evaluation.blinding import create_blind_set

    cfg = load_config(args.config)
    units = create_blind_set(cfg)
    print(f"Anonimização concluída: {len(units)} saídas.")
    print(f"  Cópias anonimizadas: {cfg.paths.blind / 'anonymized'}")
    print(f"  Mapeamento (oculto): {cfg.paths.blind / 'mapping.csv'}")
    print(f"  Template D1–D3:      {cfg.paths.evaluations / 'blind_eval_template.csv'}")
    print(f"  Template D4:         {cfg.paths.evaluations / 'blind_eval_D4_template.csv'}")
    return 0


def _cmd_judge(args) -> int:
    from .evaluation.llm_judge import run_judge

    cfg = load_config(args.config)
    run_judge(cfg)
    return 0


def _cmd_consolidate(args) -> int:
    from .evaluation.consolidate import consolidate

    cfg = load_config(args.config)
    consolidate(cfg, source=args.source)
    return 0


def _cmd_all(args) -> int:
    from .evaluation.blinding import create_blind_set
    from .evaluation.consolidate import consolidate
    from .evaluation.llm_judge import run_judge

    cfg = load_config(args.config)
    pipe = ExperimentPipeline(cfg)
    pipe.run()
    create_blind_set(cfg)
    if cfg.llm_judge.enabled or args.judge:
        run_judge(cfg)
        consolidate(cfg, source="judge")
    else:
        print("\nLLM-judge desabilitado. Preencha os templates de avaliação cega em")
        print(f"  {cfg.paths.evaluations}")
        print("e rode: python -m src.cli consolidate --source manual")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="prompt-experiments", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None, help="Caminho para config.yaml (padrão: config/config.yaml)")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("info", help="Mostra a configuração").set_defaults(func=_cmd_info)
    sub.add_parser("check", help="Valida acesso aos modelos").set_defaults(func=_cmd_check)

    pr = sub.add_parser("run", help="Executa as submissões")
    pr.add_argument("--model", default=None, help="Restringe a um id de modelo (ex.: gemini)")
    pr.add_argument("--prompt", default=None, help="Restringe a um id de prompt (ex.: P1)")
    pr.set_defaults(func=_cmd_run)

    sub.add_parser("status", help="Progresso das submissões").set_defaults(func=_cmd_status)
    sub.add_parser("blind", help="Anonimiza saídas e gera templates").set_defaults(func=_cmd_blind)
    sub.add_parser("judge", help="Roda o LLM-as-judge").set_defaults(func=_cmd_judge)

    pc = sub.add_parser("consolidate", help="Calcula scores e gera análise")
    pc.add_argument("--source", choices=["manual", "judge"], default="manual",
                    help="Fonte das notas (padrão: manual)")
    pc.set_defaults(func=_cmd_consolidate)

    pa = sub.add_parser("all", help="run -> blind -> [judge] -> consolidate")
    pa.add_argument("--judge", action="store_true", help="Força rodar o LLM-judge ao final")
    pa.set_defaults(func=_cmd_all)

    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
