"""Baseline persistence and regression diff logic."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class BaselineError(ValueError):
    """Raised when baseline.json is missing or invalid."""


@dataclass(frozen=True)
class CaseDiff:
    case_id: str
    change: str  # "regressed", "fixed", "unchanged_pass", "unchanged_fail", "new_pass", "new_fail"
    baseline_status: str | None
    current_status: str
    detail: str = ""


@dataclass(frozen=True)
class CompareReport:
    baseline_run_id: str
    current_run_id: str
    regressed: list[CaseDiff]
    fixed: list[CaseDiff]
    new_failures: list[CaseDiff]
    new_passes: list[CaseDiff]
    unchanged_failures: list[CaseDiff]
    unchanged_passes: list[CaseDiff]
    removed_cases: list[str]
    budget_breached: bool
    budget_errors: list[str]

    @property
    def passed_gate(self) -> bool:
        return not self.regressed and not self.new_failures and not self.budget_breached


def write_baseline(baseline_path: Path, run_record: dict[str, Any]) -> None:
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    baseline_path.write_text(
        json.dumps(run_record, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def load_baseline(baseline_path: Path) -> dict[str, Any]:
    if not baseline_path.exists():
        raise BaselineError(
            f"Baseline not found at {baseline_path}. "
            "Run `agate run` then `agate baseline --set` first."
        )
    try:
        data: Any = json.loads(baseline_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BaselineError(f"Invalid JSON in baseline {baseline_path}: {exc}") from exc
    if not isinstance(data, dict) or "cases" not in data:
        raise BaselineError(f"Baseline {baseline_path} is missing required 'cases' field")
    return data


def _index_cases(run_record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    cases = run_record.get("cases") or []
    result: dict[str, dict[str, Any]] = {}
    for entry in cases:
        if isinstance(entry, dict) and isinstance(entry.get("case_id"), str):
            result[entry["case_id"]] = entry
    return result


def compare_runs(baseline: dict[str, Any], current: dict[str, Any]) -> CompareReport:
    base_map = _index_cases(baseline)
    curr_map = _index_cases(current)

    regressed: list[CaseDiff] = []
    fixed: list[CaseDiff] = []
    new_failures: list[CaseDiff] = []
    new_passes: list[CaseDiff] = []
    unchanged_failures: list[CaseDiff] = []
    unchanged_passes: list[CaseDiff] = []

    for case_id in sorted(curr_map):
        curr = curr_map[case_id]
        curr_passed = bool(curr.get("passed"))
        curr_status = str(curr.get("status", "fail"))
        curr_error = str(curr.get("error") or "")

        if case_id not in base_map:
            diff = CaseDiff(
                case_id=case_id,
                change="new_pass" if curr_passed else "new_fail",
                baseline_status=None,
                current_status=curr_status,
                detail=curr_error,
            )
            if curr_passed:
                new_passes.append(diff)
            else:
                new_failures.append(diff)
            continue

        base = base_map[case_id]
        base_passed = bool(base.get("passed"))
        base_status = str(base.get("status", "fail"))

        if base_passed and not curr_passed:
            regressed.append(
                CaseDiff(
                    case_id=case_id,
                    change="regressed",
                    baseline_status=base_status,
                    current_status=curr_status,
                    detail=curr_error,
                )
            )
        elif not base_passed and curr_passed:
            fixed.append(
                CaseDiff(
                    case_id=case_id,
                    change="fixed",
                    baseline_status=base_status,
                    current_status=curr_status,
                )
            )
        elif curr_passed:
            unchanged_passes.append(
                CaseDiff(
                    case_id=case_id,
                    change="unchanged_pass",
                    baseline_status=base_status,
                    current_status=curr_status,
                )
            )
        else:
            unchanged_failures.append(
                CaseDiff(
                    case_id=case_id,
                    change="unchanged_fail",
                    baseline_status=base_status,
                    current_status=curr_status,
                    detail=curr_error,
                )
            )

    removed_cases = sorted(cid for cid in base_map if cid not in curr_map)
    budget_breached = bool(current.get("budget_breached"))
    budget_errors = [str(e) for e in (current.get("budget_errors") or [])]

    return CompareReport(
        baseline_run_id=str(baseline.get("run_id", "unknown")),
        current_run_id=str(current.get("run_id", "unknown")),
        regressed=regressed,
        fixed=fixed,
        new_failures=new_failures,
        new_passes=new_passes,
        unchanged_failures=unchanged_failures,
        unchanged_passes=unchanged_passes,
        removed_cases=removed_cases,
        budget_breached=budget_breached,
        budget_errors=budget_errors,
    )
