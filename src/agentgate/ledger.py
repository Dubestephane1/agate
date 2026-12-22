"""Append-only JSONL outcome ledger for AgentGate runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentgate.runner import RunSummary


def append_run(ledger_path: Path, summary: RunSummary) -> None:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(summary.to_dict(), ensure_ascii=False)
    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def read_latest_run(ledger_path: Path) -> dict[str, Any] | None:
    if not ledger_path.exists():
        return None
    last_line = ""
    with ledger_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped:
                last_line = stripped
    if not last_line:
        return None
    parsed: Any = json.loads(last_line)
    return parsed if isinstance(parsed, dict) else None
