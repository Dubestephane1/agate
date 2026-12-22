# AgentGate (`agate`)

> **Pytest + Sentry for AI agents** — prove your agent didn't regress, hallucinate, or burn your budget before you ship it.

Local-first. Zero API keys sent anywhere. Deterministic pass/fail gates.

## Quick Start (2 minutes)

```bash
pip install -e .

agate init --ci
agate run
agate baseline --set
agate compare
```

## Commands

| Command | Purpose |
| --- | --- |
| `agate init [--ci]` | Create starter `agentgate.yaml`, `evals/smoke.yaml`, `sample_agent.py` (and optional GitHub Actions workflow) |
| `agate run` | Execute eval cases, enforce token/cost budgets, append to `.agentgate/outcomes.jsonl` |
| `agate baseline --set` | Explicitly promote the latest passing run to `.agentgate/baseline.json` |
| `agate compare` | Diff the latest run against `baseline.json`; exit `1` on regression, new failure, or budget breach |

## Agent Contract

Any language or framework works — your command reads one JSON case from `stdin` and writes one JSON object to `stdout`:

```json
// stdin
{"id": "refund_policy_lookup", "input": "What is the refund window?", "metadata": {}}

// stdout
{"output": "Annual plans have a 30 days refund window.", "tools_called": ["search_docs"], "tokens": 120, "cost_usd": 0.0004}
```

## Supported Deterministic Assertions

- `contains_all` — all substrings must appear in output (case-insensitive)
- `contains_any` — at least one substring must appear
- `not_contains` — none of the substrings may appear
- `regex` — all regex patterns must match
- `tool_called` — required tool names must be present in `tools_called`
- `tool_not_called` — forbidden tool names must not be present
- `json_keys` — output (object or JSON string) must contain all listed keys
- `max_latency_ms` — case latency must not exceed limit

## Exit Codes

- `0` — all checks passed / gate passed
- `1` — assertion failure, budget breach, or regression detected
- `2` — configuration, missing file, or usage error
