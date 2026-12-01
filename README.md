# Namiarsha

Namiarsha is a local-first Windows desktop companion in development. The first milestone release includes a mock-only command-line entry point, local TOML configuration, and an opt-in Ollama screening tool. The desktop pet and app-level inference are planned milestones.

## Run on Windows

From the checkout root in PowerShell, with Python 3.13 available:

```powershell
python -m venv .venv
$NamiarshaPython = '.\.venv\Scripts\python.exe'
& $NamiarshaPython -m pip install -r requirements-dev.lock
& $NamiarshaPython -m pip install --no-index --no-build-isolation --no-deps -e .
& $NamiarshaPython -m namiarsha --config configs/mock.toml
```

The command prints `Namiarsha foundation ready (mode: mock).` Running without `--config` uses the same mode. Invalid or unreadable configuration exits with code 2. Startup does not contact Ollama.

## Verify

```powershell
& $NamiarshaPython -m pytest
& $NamiarshaPython -m ruff check .
& $NamiarshaPython -m mypy
```

The optional benchmark uses synthetic prompts and reports routing accuracy, latency, and residency for installed local Ollama models. It requires an idle service on loopback and does not execute proposed actions.

```powershell
& $NamiarshaPython scripts/benchmark_ollama.py gemma3:4b
```
