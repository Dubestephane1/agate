"""Allow running via `python -m agentgate`."""

from agentgate.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
