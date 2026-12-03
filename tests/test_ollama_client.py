import json
from io import BytesIO

import pytest

from namiarsha import ollama_client
from namiarsha.ollama_client import LocalModel, OllamaUnavailable, discover_local_models


class Response(BytesIO):
    def __init__(self, status: int, body: bytes) -> None:
        super().__init__(body)
        self.status = status


class Connection:
    def __init__(self, response: Response) -> None:
        self.response = response
        self.requests: list[tuple[str, str, bytes | None]] = []
        self.closed = False

    def request(self, method: str, path: str, body: bytes | None, headers: dict[str, str]) -> None:
        self.requests.append((method, path, body))

    def getresponse(self) -> Response:
        return self.response

    def close(self) -> None:
        self.closed = True


def install_connection(monkeypatch: pytest.MonkeyPatch, status: int, body: bytes) -> Connection:
    connection = Connection(Response(status, body))

    def connect(host: str, port: int, *, timeout: float) -> Connection:
        assert (host, port, timeout) == ("127.0.0.1", 11434, 2)
        return connection

    monkeypatch.setattr(ollama_client, "HTTPConnection", connect)
    return connection


def test_inventory_uses_fixed_read_only_endpoint_and_filters_remote_tags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = json.dumps(
        {
            "models": [
                {"name": "zeta:1b", "size": 100},
                {"name": "alpha:4b", "size": 200},
                {"name": "alpha:4b", "size": 200},
                {"name": "one:latest", "size": 42, "remote_host": "https://example.invalid"},
                {"name": "two:latest", "size": 42, "remote_model": "remote"},
                {"name": "three:120b-cloud", "size": 42},
                {"name": "four:cloud", "size": 42},
                {"name": "bad\nname", "size": 42},
                {"name": "bad:size", "size": False},
                {"name": "zero:size", "size": 0},
                "invalid",
            ]
        }
    ).encode()
    connection = install_connection(monkeypatch, 200, body)
    assert discover_local_models() == (LocalModel("alpha:4b", 200), LocalModel("zeta:1b", 100))
    assert connection.requests == [("GET", "/api/tags", None)]
    assert connection.closed and connection.response.closed


@pytest.mark.parametrize(
    "status,body",
    [
        (302, b""),
        (503, b""),
        (200, b"not JSON"),
        (200, b"[]"),
        (200, b"{}"),
        pytest.param(200, b" " * (256 * 1024 + 1), id="oversized-response"),
    ],
)
def test_inventory_rejects_redirects_errors_and_malformed_data(
    monkeypatch: pytest.MonkeyPatch, status: int, body: bytes
) -> None:
    connection = install_connection(monkeypatch, status, body)
    with pytest.raises(OllamaUnavailable):
        discover_local_models()
    assert connection.closed and len(connection.requests) == 1


def test_timeout_reports_local_ollama_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable(host: str, port: int, *, timeout: float) -> Connection:
        raise TimeoutError

    monkeypatch.setattr(ollama_client, "HTTPConnection", unavailable)
    with pytest.raises(OllamaUnavailable, match="local Ollama"):
        discover_local_models()
