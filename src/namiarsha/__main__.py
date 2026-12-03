"""Start Namiarsha in mock mode from the command line."""

import argparse
from pathlib import Path

from namiarsha.config import ConfigError, load_settings
from namiarsha.ollama_client import OllamaUnavailable, discover_local_models
from namiarsha.system_events import Coverage, read_system_events
from namiarsha.tool_policy import ToolRequestError, decide, parse_tool_request


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Path to a local TOML settings file")
    surface = parser.add_mutually_exclusive_group()
    surface.add_argument("--pet", action="store_true", help="Show the native desktop pet")
    surface.add_argument("--chat", action="store_true", help="Open the standalone chat window")
    surface.add_argument("--preview-tool", metavar="JSON", help="Classify a mock tool proposal")
    surface.add_argument("--list-local-models", action="store_true", help="List installed models")
    surface.add_argument(
        "--system-events", action="store_true", help="Summarize Windows System events"
    )
    args = parser.parse_args(argv)
    try:
        settings = load_settings(args.config)
    except ConfigError as error:
        parser.error(str(error))
    if args.system_events:
        evidence = read_system_events()
        print(evidence.describe())
        return 1 if evidence.coverage is Coverage.UNAVAILABLE else 0
    if args.list_local_models:
        try:
            models = discover_local_models()
        except OllamaUnavailable as error:
            parser.exit(1, f"{error}\n")
        for model in models:
            print(model.name)
        if not models:
            print("No installed local models found.")
        return 0
    if args.preview_tool is not None:
        try:
            request = parse_tool_request(args.preview_tool)
        except ToolRequestError as error:
            parser.error(str(error))
        print(f"Preview for {request.tool.value}: {decide(request).value}.")
        return 0
    if args.pet or args.chat:
        try:
            if args.chat:
                from namiarsha.assistant_panel import run_chat as launch
            else:
                from namiarsha.pet.window import run_pet as launch
        except ModuleNotFoundError as error:
            if error.name != "PySide6":
                raise
            parser.error('Install the desktop dependency with pip install -e ".[pet]".')
        return launch()
    print(f"Namiarsha foundation ready (mode: {settings.mode}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
