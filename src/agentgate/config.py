"""Configuration and eval case loading/validation for AgentGate."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigError(ValueError):
    """Raised when agentgate.yaml or an eval file is missing or invalid."""


@dataclass(frozen=True)
class AgentConfig:
    command: str
    timeout_seconds: float = 30.0


@dataclass(frozen=True)
class BudgetConfig:
    max_cost_usd_per_run: float | None = None
    max_tokens_per_case: int | None = None


@dataclass(frozen=True)
class ProjectConfig:
    agent: AgentConfig
    budget: BudgetConfig
    cases_glob: str
    baseline_path: Path
    ledger_path: Path
    root_dir: Path


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    input_data: Any
    expect: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    source_file: str = ""


def _require_mapping(data: Any, label: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ConfigError(f"{label} must be a mapping")
    return data


def _as_optional_float(value: Any, label: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{label} must be a number")
    result = float(value)
    if result < 0:
        raise ConfigError(f"{label} must be non-negative")
    return result


def _as_optional_int(value: Any, label: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{label} must be an integer")
    if value < 0:
        raise ConfigError(f"{label} must be non-negative")
    return value


def load_config(config_path: Path) -> ProjectConfig:
    if not config_path.exists():
        raise ConfigError(f"Config file not found: {config_path}. Run `agate init` first.")

    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {config_path}: {exc}") from exc

    data = _require_mapping(raw, str(config_path))

    agent_raw = _require_mapping(data.get("agent"), "agent")
    command = agent_raw.get("command")
    if not isinstance(command, str) or not command.strip():
        raise ConfigError("agent.command must be a non-empty string")

    timeout_raw = agent_raw.get("timeout_seconds", 30.0)
    timeout = _as_optional_float(timeout_raw, "agent.timeout_seconds")
    if timeout is None or timeout <= 0:
        raise ConfigError("agent.timeout_seconds must be > 0")

    budget_raw = data.get("budget") or {}
    budget_map = _require_mapping(budget_raw, "budget")
    budget = BudgetConfig(
        max_cost_usd_per_run=_as_optional_float(
            budget_map.get("max_cost_usd_per_run"),
            "budget.max_cost_usd_per_run",
        ),
        max_tokens_per_case=_as_optional_int(
            budget_map.get("max_tokens_per_case"),
            "budget.max_tokens_per_case",
        ),
    )

    cases_glob = data.get("cases", "evals/*.yaml")
    if not isinstance(cases_glob, str) or not cases_glob.strip():
        raise ConfigError("cases must be a non-empty glob string")

    baseline_str = data.get("baseline", ".agentgate/baseline.json")
    ledger_str = data.get("ledger", ".agentgate/outcomes.jsonl")
    if not isinstance(baseline_str, str) or not baseline_str.strip():
        raise ConfigError("baseline must be a non-empty path string")
    if not isinstance(ledger_str, str) or not ledger_str.strip():
        raise ConfigError("ledger must be a non-empty path string")

    root_dir = config_path.resolve().parent
    return ProjectConfig(
        agent=AgentConfig(command=command.strip(), timeout_seconds=timeout),
        budget=budget,
        cases_glob=cases_glob.strip(),
        baseline_path=(root_dir / baseline_str).resolve(),
        ledger_path=(root_dir / ledger_str).resolve(),
        root_dir=root_dir,
    )


def load_eval_cases(config: ProjectConfig) -> list[EvalCase]:
    paths = sorted(config.root_dir.glob(config.cases_glob))
    if not paths:
        raise ConfigError(f"No eval files matched pattern: {config.cases_glob}")

    cases: list[EvalCase] = []
    seen_ids: set[str] = set()

    for path in paths:
        if not path.is_file():
            continue
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ConfigError(f"Invalid YAML in eval file {path}: {exc}") from exc

        if raw is None:
            continue
        if not isinstance(raw, list):
            raise ConfigError(f"Eval file {path} must contain a list of cases")

        rel = str(path.resolve().relative_to(config.root_dir))
        for idx, item in enumerate(raw):
            entry = _require_mapping(item, f"{rel}[{idx}]")
            case_id = entry.get("id")
            if not isinstance(case_id, str) or not case_id.strip():
                raise ConfigError(f"{rel}[{idx}].id must be a non-empty string")
            case_id = case_id.strip()
            if case_id in seen_ids:
                raise ConfigError(f"Duplicate eval case id: {case_id}")
            seen_ids.add(case_id)

            if "input" not in entry:
                raise ConfigError(f"{rel}[{idx}] ({case_id}) is missing required 'input' field")

            expect_raw = entry.get("expect") or {}
            expect = _require_mapping(expect_raw, f"{rel}[{idx}].expect")

            meta_raw = entry.get("metadata") or {}
            metadata = _require_mapping(meta_raw, f"{rel}[{idx}].metadata")

            cases.append(
                EvalCase(
                    case_id=case_id,
                    input_data=entry["input"],
                    expect=expect,
                    metadata=metadata,
                    source_file=rel,
                )
            )

    if not cases:
        raise ConfigError(f"Eval files matched {config.cases_glob}, but contained 0 cases")

    return cases
