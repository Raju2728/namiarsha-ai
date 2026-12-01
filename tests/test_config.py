from pathlib import Path

import pytest

from namiarsha.config import ConfigError, Settings, load_settings


def test_default_settings() -> None:
    assert load_settings() == Settings(mode="mock")


def test_explicit_mock_settings(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('mode = "mock"', encoding="utf-8")
    assert load_settings(path) == Settings(mode="mock")


@pytest.mark.parametrize(
    "contents", [b'mode = "live"', b"mode = false", b"extra = 1", b"[", b"\xff"]
)
def test_invalid_settings_fail_closed(tmp_path: Path, contents: bytes) -> None:
    path = tmp_path / "config.toml"
    path.write_bytes(contents)
    with pytest.raises(ConfigError):
        load_settings(path)


def test_missing_explicit_settings_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="Unable to read configuration"):
        load_settings(tmp_path / "missing.toml")
