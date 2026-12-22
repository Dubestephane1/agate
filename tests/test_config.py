"""Unit tests for config and eval loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from agentgate.config import ConfigError, load_config, load_eval_cases


def test_missing_config_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "agentgate.yaml")


def test_valid_config_and_cases(tmp_path: Path) -> None:
    (tmp_path / "evals").mkdir()
    cfg_path = tmp_path / "agentgate.yaml"
    cfg_path.write_text(
        """
agent:
  command: "python agent.py"
  timeout_seconds: 10
budget:
  max_cost_usd_per_run: 0.25
  max_tokens_per_case: 500
cases: "evals/*.yaml"
""",
        encoding="utf-8",
    )
    (tmp_path / "evals" / "a.yaml").write_text(
        """
- id: case_one
  input: "hello"
  expect:
    contains_all: ["hi"]
""",
        encoding="utf-8",
    )

    config = load_config(cfg_path)
    assert config.agent.command == "python agent.py"
    assert config.budget.max_cost_usd_per_run == 0.25
    assert config.budget.max_tokens_per_case == 500

    cases = load_eval_cases(config)
    assert len(cases) == 1
    assert cases[0].case_id == "case_one"


def test_duplicate_case_ids_rejected(tmp_path: Path) -> None:
    (tmp_path / "evals").mkdir()
    cfg_path = tmp_path / "agentgate.yaml"
    cfg_path.write_text('agent:\n  command: "python agent.py"\n', encoding="utf-8")
    (tmp_path / "evals" / "dup.yaml").write_text(
        """
- id: same
  input: "a"
- id: same
  input: "b"
""",
        encoding="utf-8",
    )

    config = load_config(cfg_path)
    with pytest.raises(ConfigError, match="Duplicate eval case id"):
        load_eval_cases(config)
