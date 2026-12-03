"""Direct loopback HTTP and read-only discovery of installed Ollama models."""

import json
import re
from contextlib import closing
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from typing import Literal, cast

OllamaPath = Literal["/tags", "/ps", "/show", "/chat"]
_MAX_INVENTORY_BYTES = 256 * 1024
_TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}")


class OllamaUnavailable(RuntimeError):
    """The loopback service did not return the expected local data."""


@dataclass(frozen=True, slots=True)
class LocalModel:
    name: str
    size_bytes: int


def request_ollama_json(
    path: OllamaPath,
    payload: dict[str, object] | None = None,
    *,
    timeout: float,
    max_bytes: int | None = None,
) -> dict[str, object]:
    body = None if payload is None else json.dumps(payload).encode()
    method = "GET" if body is None else "POST"
    try:
        with closing(HTTPConnection("127.0.0.1", 11434, timeout=timeout)) as connection:
            connection.request(method, "/api" + path, body, {"Content-Type": "application/json"})
            with connection.getresponse() as response:
                if response.status != 200:
                    raise OllamaUnavailable(f"Local Ollama returned HTTP {response.status}.")
                if max_bytes is None:
                    data = json.load(response)
                else:
                    raw = response.read(max_bytes + 1)
                    if len(raw) > max_bytes:
                        raise OllamaUnavailable("Local Ollama response exceeded the size limit.")
                    data = json.loads(raw)
    except (OSError, HTTPException) as error:
        raise OllamaUnavailable("Could not reach local Ollama or read its response.") from error
    except (ValueError, RecursionError) as error:
        raise OllamaUnavailable("Local Ollama did not return usable JSON.") from error
    if not isinstance(data, dict):
        raise OllamaUnavailable("Local Ollama response must be a JSON object.")
    return cast(dict[str, object], data)


def discover_local_models() -> tuple[LocalModel, ...]:
    return parse_local_models(
        request_ollama_json("/tags", timeout=2, max_bytes=_MAX_INVENTORY_BYTES)
    )


def parse_local_models(data: dict[str, object]) -> tuple[LocalModel, ...]:
    entries = data.get("models")
    if not isinstance(entries, list):
        raise OllamaUnavailable("Local Ollama response is missing the model inventory.")

    models: dict[str, LocalModel] = {}
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("remote_host") or entry.get("remote_model"):
            continue
        name, size = entry.get("name"), entry.get("size")
        if not isinstance(name, str) or _TAG.fullmatch(name) is None:
            continue
        if name.casefold().endswith((":cloud", "-cloud")) or type(size) is not int or size <= 0:
            continue
        models.setdefault(name, LocalModel(name, size))
    return tuple(models[name] for name in sorted(models))
