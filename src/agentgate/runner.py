"""Execute eval cases against an agent command via the stdin/stdout JSON contract."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from agentgate.assertions import AssertionResult, evaluate_assertions
from agentgate.config import EvalCase, ProjectConfig


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    passed: bool
    status: str  # "pass", "fail", "error", "timeout", "budget_breach"
    latency_ms: float
    tokens: int | None
    cost_usd: float | None
    tools_called: list[str]
    assertions: list[AssertionResult]
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "passed": self.passed,
            "status": self.status,
            "latency_ms": round(self.latency_ms, 2),
            "tokens": self.tokens,
            "cost_usd": round(self.cost_usd, 6) if self.cost_usd is not None else None,
            "tools_called": self.tools_called,
            "assertions": [asdict(a) for a in self.assertions],
            "error": self.error,
        }


@dataclass(frozen=True)
class RunSummary:
    run_id: str
    timestamp: str
    total: int
    passed: int
    failed: int
    total_tokens: int
    total_cost_usd: float
    budget_breached: bool
    budget_errors: list[str]
    cases: list[CaseResult]

    @property
    def all_passed(self) -> bool:
        return self.failed == 0 and not self.budget_breached

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "timestamp": self.timestamp,
            "total": self.total,
            "passed": self.passed,
            "failed": self.failed,
            "total_tokens": self.total_tokens,
            "total_cost_usd": round(self.total_cost_usd, 6),
            "budget_breached": self.budget_breached,
            "budget_errors": self.budget_errors,
            "cases": [c.to_dict() for c in self.cases],
        }


def _parse_command(command: str) -> list[str]:
    parts = shlex.split(command, posix=sys.platform != "win32")
    if parts and parts[0] == "python":
        parts[0] = sys.executable
    return parts


def _run_single_case(config: ProjectConfig, case: EvalCase) -> CaseResult:
    payload = json.dumps(
        {
            "id": case.case_id,
            "input": case.input_data,
            "metadata": case.metadata,
        }
    )
    cmd = _parse_command(config.agent.command)
    start = time.perf_counter()

    try:
        proc = subprocess.run(
            cmd,
            input=payload,
            text=True,
            capture_output=True,
            cwd=str(config.root_dir),
            timeout=config.agent.timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        latency_ms = (time.perf_counter() - start) * 1000.0
        return CaseResult(
            case_id=case.case_id,
            passed=False,
            status="timeout",
            latency_ms=latency_ms,
            tokens=None,
            cost_usd=None,
            tools_called=[],
            assertions=[],
            error=f"timed out after {config.agent.timeout_seconds}s",
        )
    except OSError as exc:
        latency_ms = (time.perf_counter() - start) * 1000.0
        return CaseResult(
            case_id=case.case_id,
            passed=False,
            status="error",
            latency_ms=latency_ms,
            tokens=None,
            cost_usd=None,
            tools_called=[],
            assertions=[],
            error=f"failed to start command: {exc}",
        )

    latency_ms = (time.perf_counter() - start) * 1000.0

    if proc.returncode != 0:
        stderr_snippet = (proc.stderr or "").strip()[:300]
        return CaseResult(
            case_id=case.case_id,
            passed=False,
            status="error",
            latency_ms=latency_ms,
            tokens=None,
            cost_usd=None,
            tools_called=[],
            assertions=[],
            error=f"agent exited with code {proc.returncode}: {stderr_snippet}",
        )

    try:
        response = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return CaseResult(
            case_id=case.case_id,
            passed=False,
            status="error",
            latency_ms=latency_ms,
            tokens=None,
            cost_usd=None,
            tools_called=[],
            assertions=[],
            error=f"agent stdout was not valid JSON: {exc}",
        )

    if not isinstance(response, dict):
        return CaseResult(
            case_id=case.case_id,
            passed=False,
            status="error",
            latency_ms=latency_ms,
            tokens=None,
            cost_usd=None,
            tools_called=[],
            assertions=[],
            error="agent JSON output must be an object",
        )

    output = response.get("output", "")
    tools_raw = response.get("tools_called") or []
    tools_called = [str(t) for t in tools_raw] if isinstance(tools_raw, list) else []

    tokens_raw = response.get("tokens")
    tokens = int(tokens_raw) if isinstance(tokens_raw, (int, float)) else None

    cost_raw = response.get("cost_usd")
    cost_usd = float(cost_raw) if isinstance(cost_raw, (int, float)) else None

    assertions = evaluate_assertions(
        case.expect,
        output=output,
        tools_called=tools_called,
        latency_ms=latency_ms,
    )

    max_tokens = config.budget.max_tokens_per_case
    if max_tokens is not None and tokens is not None and tokens > max_tokens:
        return CaseResult(
            case_id=case.case_id,
            passed=False,
            status="budget_breach",
            latency_ms=latency_ms,
            tokens=tokens,
            cost_usd=cost_usd,
            tools_called=tools_called,
            assertions=assertions,
            error=f"tokens {tokens} exceeded max_tokens_per_case ({max_tokens})",
        )

    all_ok = all(a.passed for a in assertions)
    return CaseResult(
        case_id=case.case_id,
        passed=all_ok,
        status="pass" if all_ok else "fail",
        latency_ms=latency_ms,
        tokens=tokens,
        cost_usd=cost_usd,
        tools_called=tools_called,
        assertions=assertions,
        error=None,
    )


def run_suite(config: ProjectConfig, cases: list[EvalCase]) -> RunSummary:
    results = [_run_single_case(config, case) for case in cases]
    total_tokens = sum(r.tokens or 0 for r in results)
    total_cost_usd = sum(r.cost_usd or 0.0 for r in results)
    passed = sum(1 for r in results if r.passed)
    failed = len(results) - passed

    budget_errors: list[str] = []
    max_cost = config.budget.max_cost_usd_per_run
    if max_cost is not None and total_cost_usd > max_cost:
        budget_errors.append(
            f"total cost ${total_cost_usd:.4f} exceeded max_cost_usd_per_run (${max_cost:.4f})"
        )

    for r in results:
        if r.status == "budget_breach" and r.error:
            budget_errors.append(f"{r.case_id}: {r.error}")

    return RunSummary(
        run_id=uuid.uuid4().hex[:12],
        timestamp=datetime.now(UTC).isoformat(),
        total=len(results),
        passed=passed,
        failed=failed,
        total_tokens=total_tokens,
        total_cost_usd=total_cost_usd,
        budget_breached=bool(budget_errors),
        budget_errors=budget_errors,
        cases=results,
    )
