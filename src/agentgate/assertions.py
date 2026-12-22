"""Deterministic assertions for AgentGate eval cases."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AssertionResult:
    name: str
    passed: bool
    message: str


def _stringify_output(output: Any) -> str:
    if isinstance(output, str):
        return output
    try:
        return json.dumps(output, ensure_ascii=False)
    except TypeError:
        return str(output)


def _as_str_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(v) for v in value]
    return [str(value)]


def evaluate_assertions(
    expect: dict[str, Any],
    *,
    output: Any,
    tools_called: list[str],
    latency_ms: float,
) -> list[AssertionResult]:
    """Run all configured deterministic checks against a single case result."""
    results: list[AssertionResult] = []
    text = _stringify_output(output)
    lower_text = text.lower()
    called_set = {t.lower() for t in tools_called}

    if "contains_all" in expect:
        needles = _as_str_list(expect["contains_all"])
        missing = [n for n in needles if n.lower() not in lower_text]
        results.append(
            AssertionResult(
                name="contains_all",
                passed=not missing,
                message="ok" if not missing else f"missing substrings: {missing}",
            )
        )

    if "contains_any" in expect:
        needles = _as_str_list(expect["contains_any"])
        found = any(n.lower() in lower_text for n in needles)
        results.append(
            AssertionResult(
                name="contains_any",
                passed=found,
                message="ok" if found else f"none of {needles} found in output",
            )
        )

    if "not_contains" in expect:
        banned = _as_str_list(expect["not_contains"])
        hits = [b for b in banned if b.lower() in lower_text]
        results.append(
            AssertionResult(
                name="not_contains",
                passed=not hits,
                message="ok" if not hits else f"forbidden substrings found: {hits}",
            )
        )

    if "regex" in expect:
        patterns = _as_str_list(expect["regex"])
        failed: list[str] = []
        for pat in patterns:
            if re.search(pat, text) is None:
                failed.append(pat)
        results.append(
            AssertionResult(
                name="regex",
                passed=not failed,
                message="ok" if not failed else f"patterns did not match: {failed}",
            )
        )

    if "tool_called" in expect:
        required = _as_str_list(expect["tool_called"])
        missing_tools = [t for t in required if t.lower() not in called_set]
        results.append(
            AssertionResult(
                name="tool_called",
                passed=not missing_tools,
                message="ok" if not missing_tools else f"missing tool calls: {missing_tools}",
            )
        )

    if "tool_not_called" in expect:
        forbidden = _as_str_list(expect["tool_not_called"])
        bad_tools = [t for t in forbidden if t.lower() in called_set]
        results.append(
            AssertionResult(
                name="tool_not_called",
                passed=not bad_tools,
                message="ok" if not bad_tools else f"forbidden tool calls: {bad_tools}",
            )
        )

    if "json_keys" in expect:
        required_keys = _as_str_list(expect["json_keys"])
        parsed: Any = output
        if isinstance(output, str):
            try:
                parsed = json.loads(output)
            except json.JSONDecodeError:
                parsed = None
        if not isinstance(parsed, dict):
            results.append(
                AssertionResult(
                    name="json_keys",
                    passed=False,
                    message="output is not a JSON object",
                )
            )
        else:
            missing_keys = [k for k in required_keys if k not in parsed]
            results.append(
                AssertionResult(
                    name="json_keys",
                    passed=not missing_keys,
                    message="ok" if not missing_keys else f"missing JSON keys: {missing_keys}",
                )
            )

    if "max_latency_ms" in expect:
        limit = float(expect["max_latency_ms"])
        ok = latency_ms <= limit
        results.append(
            AssertionResult(
                name="max_latency_ms",
                passed=ok,
                message="ok" if ok else f"latency {latency_ms:.1f}ms exceeded {limit:.1f}ms",
            )
        )

    return results
