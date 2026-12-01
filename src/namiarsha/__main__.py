"""Start the mock-only Namiarsha foundation from the command line."""

import argparse
from pathlib import Path

from namiarsha.config import ConfigError, load_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Path to a local TOML settings file")
    args = parser.parse_args(argv)
    try:
        settings = load_settings(args.config)
    except ConfigError as error:
        parser.error(str(error))
    print(f"Namiarsha foundation ready (mode: {settings.mode}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
