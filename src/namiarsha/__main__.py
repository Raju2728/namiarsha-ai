"""Start Namiarsha in mock mode from the command line."""

import argparse
from pathlib import Path

from namiarsha.config import ConfigError, load_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Path to a local TOML settings file")
    parser.add_argument("--pet", action="store_true", help="Show the native desktop pet")
    args = parser.parse_args(argv)
    try:
        settings = load_settings(args.config)
    except ConfigError as error:
        parser.error(str(error))
    if args.pet:
        try:
            from namiarsha.pet.window import run_pet
        except ModuleNotFoundError as error:
            if error.name != "PySide6":
                raise
            parser.error('Install the desktop dependency with pip install -e ".[pet]".')
        return run_pet()
    print(f"Namiarsha foundation ready (mode: {settings.mode}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
