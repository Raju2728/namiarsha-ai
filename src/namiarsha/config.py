"""Load and validate settings before starting the application."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


class ConfigError(ValueError):
    """The supplied settings could not be loaded safely."""


@dataclass(frozen=True, slots=True)
class Settings:
    mode: Literal["mock"] = "mock"


def load_settings(path: Path | None = None) -> Settings:
    if path is None:
        return Settings()
    try:
        with path.open("rb") as source:
            config = tomllib.load(source)
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError("Unable to read configuration as TOML.") from error

    if config.keys() - {"mode"}:
        raise ConfigError("Unknown configuration keys.")
    if config.get("mode", "mock") != "mock":
        raise ConfigError('The supported configuration mode is "mock".')
    return Settings()
