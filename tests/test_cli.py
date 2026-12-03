import subprocess
import sys
from pathlib import Path

import pytest

from namiarsha import __main__ as entrypoint
from namiarsha import assistant_panel
from namiarsha.__main__ import main
from namiarsha.ollama_client import LocalModel, OllamaUnavailable
from namiarsha.pet import window
from namiarsha.system_events import Coverage, EventEvidence


def run_cli(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "namiarsha", *arguments],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


@pytest.mark.parametrize("explicit_config", [False, True])
def test_cli_starts_in_mock_mode(tmp_path: Path, explicit_config: bool) -> None:
    arguments: list[str] = []
    if explicit_config:
        config = tmp_path / "settings.toml"
        config.write_text('mode = "mock"', encoding="utf-8")
        arguments.extend(["--config", str(config)])
    result = run_cli(*arguments)
    assert result.returncode == 0
    assert result.stdout.strip() == "Namiarsha foundation ready (mode: mock)."
    assert result.stderr == ""


def test_cli_reports_bad_config(tmp_path: Path) -> None:
    config = tmp_path / "settings.toml"
    config.write_text('mode = "live"', encoding="utf-8")
    result = run_cli("--config", str(config))
    assert result.returncode == 2
    assert result.stdout == ""
    assert 'supported configuration mode is "mock"' in result.stderr


def test_pet_entry_point_is_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    launches: list[bool] = []

    def run_pet() -> int:
        launches.append(True)
        return 0

    monkeypatch.setattr(window, "run_pet", run_pet)
    assert main([]) == 0
    assert launches == []
    assert main(["--pet"]) == 0
    assert len(launches) == 1


def test_chat_entry_point_opens_the_standalone_window(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(assistant_panel, "run_chat", lambda: 12)
    assert main(["--chat"]) == 12


def test_tool_preview_reports_consent_required() -> None:
    result = run_cli("--preview-tool", '{"tool":"app.open_calculator","arguments":{}}')
    assert result.returncode == 0
    assert result.stdout.strip() == "Preview for app.open_calculator: consent required."
    assert not result.stderr


def test_tool_preview_rejects_unknown_tools() -> None:
    result = run_cli("--preview-tool", '{"tool":"shell","arguments":{}}')
    assert result.returncode == 2
    assert not result.stdout
    assert "not allowlisted" in result.stderr


def test_system_event_evidence_is_explicit_and_reports_unavailable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runs: list[bool] = []

    def read() -> EventEvidence:
        runs.append(True)
        return EventEvidence(0, Coverage.UNAVAILABLE)

    monkeypatch.setattr(entrypoint, "read_system_events", read)
    assert main([]) == 0 and not runs
    capsys.readouterr()
    assert main(["--system-events"]) == 1 and runs == [True]
    assert capsys.readouterr().out.strip().endswith(": unavailable.")


def test_model_inventory_cli_is_opt_in(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[bool] = []

    def discover() -> tuple[LocalModel, ...]:
        calls.append(True)
        return (LocalModel("test:1b", 10),)

    monkeypatch.setattr(entrypoint, "discover_local_models", discover)
    assert main([]) == 0 and not calls
    capsys.readouterr()
    assert main(["--list-local-models"]) == 0
    assert capsys.readouterr().out == "test:1b\n"
    assert calls == [True]


def test_model_inventory_cli_reports_unavailable_without_fallback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def unavailable() -> tuple[LocalModel, ...]:
        raise OllamaUnavailable("Local inventory unavailable.")

    monkeypatch.setattr(entrypoint, "discover_local_models", unavailable)
    with pytest.raises(SystemExit) as error:
        main(["--list-local-models"])
    assert error.value.code == 1
    result = capsys.readouterr()
    assert not result.out and result.err == "Local inventory unavailable.\n"
