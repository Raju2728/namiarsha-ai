import subprocess
import sys
from pathlib import Path

import pytest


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
