"""End-to-end tests for the AgentGate CLI, runner, ledger, budget, and compare gate."""

from __future__ import annotations

import json
from pathlib import Path

from agentgate.cli import main


def test_full_cli_lifecycle_and_regression_detection(tmp_path: Path) -> None:
    # 1. init --ci
    assert main(["init", "--dir", str(tmp_path), "--ci"]) == 0
    config_path = tmp_path / "agentgate.yaml"
    assert config_path.exists()
    assert (tmp_path / ".github" / "workflows" / "agentgate.yml").exists()

    # 2. run passes on starter agent
    assert main(["run", "--config", str(config_path)]) == 0
    ledger_path = tmp_path / ".agentgate" / "outcomes.jsonl"
    assert ledger_path.exists()
    lines = ledger_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1

    # 3. baseline --set succeeds for passing run
    assert main(["baseline", "--config", str(config_path), "--set"]) == 0
    baseline_path = tmp_path / ".agentgate" / "baseline.json"
    assert baseline_path.exists()

    # 4. compare passes immediately against itself
    assert main(["compare", "--config", str(config_path)]) == 0

    # 5. break the sample agent to introduce a silent regression
    agent_path = tmp_path / "sample_agent.py"
    original = agent_path.read_text(encoding="utf-8")
    broken = original.replace(
        "Annual plans have a 30 days refund window from purchase.",
        "Sorry, we do not talk about refunds.",
    )
    agent_path.write_text(broken, encoding="utf-8")

    # 6. run fails (exit 1) and appends second outcome line
    assert main(["run", "--config", str(config_path)]) == 1
    lines = ledger_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2

    # 7. compare detects regression (exit 1)
    assert main(["compare", "--config", str(config_path)]) == 1

    # 8. baseline --set refuses to overwrite with a failing run
    assert main(["baseline", "--config", str(config_path), "--set"]) == 1

    # 9. budget breach test (tokens > max_tokens_per_case)
    budget_agent = original.replace('"tokens": 120', '"tokens": 999999')
    agent_path.write_text(budget_agent, encoding="utf-8")
    assert main(["run", "--config", str(config_path)]) == 1
    latest = json.loads(ledger_path.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert latest["budget_breached"] is True
    assert main(["compare", "--config", str(config_path)]) == 1
