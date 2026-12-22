"""Unit tests for deterministic assertions."""

from __future__ import annotations

from agentgate.assertions import evaluate_assertions


def test_contains_all_and_not_contains() -> None:
    results = evaluate_assertions(
        {"contains_all": ["30 days", "refund"], "not_contains": ["forever"]},
        output="Annual plans include a 30 days refund window.",
        tools_called=[],
        latency_ms=120.0,
    )
    assert all(r.passed for r in results)

    failing = evaluate_assertions(
        {"contains_all": ["30 days", "missing"], "not_contains": ["refund"]},
        output="Annual plans include a 30 days refund window.",
        tools_called=[],
        latency_ms=120.0,
    )
    assert not any(r.passed for r in failing)


def test_contains_any_and_regex() -> None:
    results = evaluate_assertions(
        {"contains_any": ["billing", "invoice"], "regex": [r"\b\d+\s+days\b"]},
        output="Your billing cycle resets in 30 days.",
        tools_called=[],
        latency_ms=10.0,
    )
    assert all(r.passed for r in results)


def test_tool_assertions() -> None:
    results = evaluate_assertions(
        {"tool_called": ["search_docs"], "tool_not_called": ["delete_db"]},
        output="ok",
        tools_called=["Search_Docs"],
        latency_ms=10.0,
    )
    assert all(r.passed for r in results)

    failing = evaluate_assertions(
        {"tool_called": ["search_docs"], "tool_not_called": ["delete_db"]},
        output="ok",
        tools_called=["delete_db"],
        latency_ms=10.0,
    )
    assert all(not r.passed for r in failing)


def test_json_keys_and_latency() -> None:
    results = evaluate_assertions(
        {"json_keys": ["status", "answer"], "max_latency_ms": 500},
        output='{"status": "ok", "answer": "42"}',
        tools_called=[],
        latency_ms=200.0,
    )
    assert all(r.passed for r in results)

    bad_json = evaluate_assertions(
        {"json_keys": ["status"], "max_latency_ms": 100},
        output="plain text",
        tools_called=[],
        latency_ms=200.0,
    )
    assert all(not r.passed for r in bad_json)
