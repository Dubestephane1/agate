"""Command-line interface for AgentGate (`agate`)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from agentgate.baseline import BaselineError, compare_runs, load_baseline, write_baseline
from agentgate.config import ConfigError, load_config, load_eval_cases
from agentgate.ledger import append_run, read_latest_run
from agentgate.runner import RunSummary, run_suite
from agentgate.templates import (
    AGENTGATE_YAML,
    GITHUB_WORKFLOW_YAML,
    SAMPLE_AGENT_PY,
    SMOKE_EVAL_YAML,
)

DEFAULT_CONFIG = "agentgate.yaml"


def _write_if_missing(path: Path, content: str, created: list[str], skipped: list[str]) -> None:
    if path.exists():
        skipped.append(str(path))
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    created.append(str(path))


def _cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.dir).resolve()
    created: list[str] = []
    skipped: list[str] = []

    _write_if_missing(root / "agentgate.yaml", AGENTGATE_YAML, created, skipped)
    _write_if_missing(root / "evals" / "smoke.yaml", SMOKE_EVAL_YAML, created, skipped)
    _write_if_missing(root / "sample_agent.py", SAMPLE_AGENT_PY, created, skipped)

    if args.ci:
        _write_if_missing(
            root / ".github" / "workflows" / "agentgate.yml",
            GITHUB_WORKFLOW_YAML,
            created,
            skipped,
        )

    if created:
        print("Created:")
        for item in created:
            print(f"  + {item}")
    if skipped:
        print("Skipped (already exists):")
        for item in skipped:
            print(f"  - {item}")

    print("\nNext steps:")
    print("  1. agate run")
    print("  2. agate baseline --set")
    print("  3. agate compare")
    return 0


def _print_run_summary(summary: RunSummary) -> None:
    print(f"Run {summary.run_id}  ({summary.passed}/{summary.total} passed)")
    for case in summary.cases:
        label = case.status.upper()
        tok = f"  tokens={case.tokens}" if case.tokens is not None else ""
        cost = f"  cost=${case.cost_usd:.4f}" if case.cost_usd is not None else ""
        print(f"  [{label:<13}] {case.case_id} ({case.latency_ms:.0f}ms){tok}{cost}")
        for a in case.assertions:
            if not a.passed:
                print(f"      - {a.name}: {a.message}")
        if case.error:
            print(f"      - error: {case.error}")

    print(
        f"\nTotals: tokens={summary.total_tokens}  cost=${summary.total_cost_usd:.4f}  "
        f"passed={summary.passed}  failed={summary.failed}"
    )
    if summary.budget_breached:
        print("BUDGET BREACH:")
        for err in summary.budget_errors:
            print(f"  - {err}")


def _cmd_run(args: argparse.Namespace) -> int:
    try:
        config = load_config(Path(args.config))
        cases = load_eval_cases(config)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    summary = run_suite(config, cases)
    append_run(config.ledger_path, summary)
    _print_run_summary(summary)
    print(f"Ledger appended: {config.ledger_path}")
    return 0 if summary.all_passed else 1


def _cmd_baseline(args: argparse.Namespace) -> int:
    if not args.set:
        print("Error: use `agate baseline --set` to explicitly promote a run.", file=sys.stderr)
        return 2

    try:
        config = load_config(Path(args.config))
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    latest = read_latest_run(config.ledger_path)
    if latest is None:
        print(
            f"Error: no runs found in {config.ledger_path}. Run `agate run` first.",
            file=sys.stderr,
        )
        return 2

    if not args.force and (int(latest.get("failed", 0)) > 0 or bool(latest.get("budget_breached"))):
        print(
            "Error: refusing to set a failing or budget-breached run as baseline. "
            "Fix the failures first (or pass --force if intentional).",
            file=sys.stderr,
        )
        return 1

    write_baseline(config.baseline_path, latest)
    print(
        f"Baseline set to run {latest.get('run_id')} "
        f"({latest.get('passed')}/{latest.get('total')} passed) -> {config.baseline_path}"
    )
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    try:
        config = load_config(Path(args.config))
        baseline = load_baseline(config.baseline_path)
    except (ConfigError, BaselineError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    current = read_latest_run(config.ledger_path)
    if current is None:
        print(
            f"Error: no runs found in {config.ledger_path}. Run `agate run` first.",
            file=sys.stderr,
        )
        return 2

    report = compare_runs(baseline, current)
    print(f"Compare run {report.current_run_id} vs baseline {report.baseline_run_id}")

    for diff in report.regressed:
        detail = f" ({diff.detail})" if diff.detail else ""
        print(f"  [REGRESSED     ] {diff.case_id}{detail}")
    for diff in report.new_failures:
        detail = f" ({diff.detail})" if diff.detail else ""
        print(f"  [NEW FAILURE   ] {diff.case_id}{detail}")
    for diff in report.fixed:
        print(f"  [FIXED         ] {diff.case_id}")
    for diff in report.new_passes:
        print(f"  [NEW PASS      ] {diff.case_id}")
    for diff in report.unchanged_failures:
        print(f"  [STILL FAILING ] {diff.case_id}")
    for cid in report.removed_cases:
        print(f"  [REMOVED       ] {cid}")

    if report.budget_breached:
        print("BUDGET BREACH:")
        for err in report.budget_errors:
            print(f"  - {err}")

    print(
        f"\nSummary: regressed={len(report.regressed)}  new_failures={len(report.new_failures)}  "
        f"fixed={len(report.fixed)}  unchanged_pass={len(report.unchanged_passes)}  "
        f"unchanged_fail={len(report.unchanged_failures)}  removed={len(report.removed_cases)}"
    )

    if report.passed_gate:
        print("GATE: PASS")
        return 0

    print("GATE: FAIL")
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agate",
        description="AgentGate — local-first guardrail and regression gate for AI agents.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create starter config and sample eval suite.")
    p_init.add_argument("--dir", default=".", help="Target directory (default: current).")
    p_init.add_argument("--ci", action="store_true", help="Also generate GitHub Actions workflow.")
    p_init.set_defaults(func=_cmd_init)

    p_run = sub.add_parser("run", help="Run evals, check budgets, append outcomes.jsonl.")
    p_run.add_argument("--config", default=DEFAULT_CONFIG, help="Path to agentgate.yaml.")
    p_run.set_defaults(func=_cmd_run)

    p_base = sub.add_parser("baseline", help="Manage the explicit baseline.json bar.")
    p_base.add_argument("--config", default=DEFAULT_CONFIG, help="Path to agentgate.yaml.")
    p_base.add_argument("--set", action="store_true", help="Promote the latest run to baseline.")
    p_base.add_argument(
        "--force",
        action="store_true",
        help="Allow promoting a run even if it has failures or a budget breach.",
    )
    p_base.set_defaults(func=_cmd_baseline)

    p_cmp = sub.add_parser("compare", help="Compare latest run against baseline.json.")
    p_cmp.add_argument("--config", default=DEFAULT_CONFIG, help="Path to agentgate.yaml.")
    p_cmp.set_defaults(func=_cmd_compare)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    func = args.func
    return int(func(args))
