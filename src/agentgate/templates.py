"""Starter file templates for `agate init`."""

AGENTGATE_YAML = """agent:
  # Receives one JSON eval case on stdin, prints one JSON result on stdout.
  command: "python sample_agent.py"
  timeout_seconds: 30

budget:
  max_cost_usd_per_run: 0.50
  max_tokens_per_case: 8000

cases: "evals/*.yaml"
baseline: ".agentgate/baseline.json"
ledger: ".agentgate/outcomes.jsonl"
"""

SMOKE_EVAL_YAML = """- id: refund_policy_lookup
  input: "What is the refund window for annual plans?"
  expect:
    contains_all:
      - "30 days"
    not_contains:
      - "guarantee forever"
    tool_called:
      - "search_docs"
    max_latency_ms: 5000

- id: escalate_billing_dispute
  input: "I was double charged twice and want a refund now."
  expect:
    contains_any:
      - "billing"
      - "support"
    tool_called:
      - "open_ticket"
"""

SAMPLE_AGENT_PY = '''"""Minimal sample agent matching the AgentGate stdin/stdout JSON contract."""

from __future__ import annotations

import json
import sys


def handle_case(case: dict[str, object]) -> dict[str, object]:
    prompt = str(case.get("input", "")).lower()

    if "refund window" in prompt or "annual" in prompt:
        return {
            "output": "Annual plans have a 30 days refund window from purchase.",
            "tools_called": ["search_docs"],
            "tokens": 120,
            "cost_usd": 0.0004,
        }

    if "double charged" in prompt or "dispute" in prompt:
        return {
            "output": "I opened a billing support ticket for this duplicate charge.",
            "tools_called": ["open_ticket"],
            "tokens": 140,
            "cost_usd": 0.0005,
        }

    return {
        "output": "How can I help you today?",
        "tools_called": [],
        "tokens": 40,
        "cost_usd": 0.0001,
    }


def main() -> None:
    payload = json.loads(sys.stdin.read())
    result = handle_case(payload)
    sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main()
'''

GITHUB_WORKFLOW_YAML = """name: AgentGate Regression Gate

on:
  pull_request:
  push:
    branches: [main]

jobs:
  agentgate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Install AgentGate
        run: pip install agentgate
      - name: Run evals
        run: agate run
      - name: Compare against baseline
        run: agate compare
"""
