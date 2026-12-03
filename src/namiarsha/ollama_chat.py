"""Cancellable, loopback-only Qt chat transport with explicit model verification."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, cast

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest

from namiarsha.ollama_client import OllamaUnavailable, parse_local_models
from namiarsha.tool_policy import ToolId, ToolRequest, ToolRequestError, parse_tool_proposal

_MAX_RESPONSE_BYTES = 256 * 1024
_MAX_REPLY_CHARS = 8192
_PROPOSAL_PROMPT = (
    "Classify the user's request for a simulation preview. Use assistant.status only to "
    "preview assistant status. Use app.open_calculator only for a direct request to open "
    "Windows Calculator. Otherwise use none, including ambiguous, quoted, conflicting or "
    "multiple requests. Return only the tool ID and an empty arguments object."
)


@dataclass(frozen=True, slots=True)
class LocalReply:
    text: str
    prompt_tokens: int | None
    generated_tokens: int | None


@dataclass(frozen=True, slots=True)
class LocalProposal:
    request: ToolRequest | None
    prompt_tokens: int | None
    generated_tokens: int | None


def _token_count(value: object) -> int | None:
    # JSON booleans are not counts. Ollama reports counts as signed 64-bit integers.
    if type(value) is int and 0 <= value < 2**63:
        return value
    return None


def chat_payload(model: str, text: str) -> dict[str, object]:
    if not text or len(text) > 512:
        raise OllamaUnavailable("The local message is empty or exceeds 512 characters.")
    return {
        "model": model,
        "messages": [{"role": "user", "content": text}],
        "stream": False,
        "think": False,
        "keep_alive": "30s",
        "options": {"num_ctx": 2048, "num_predict": 256},
    }


def proposal_payload(model: str, text: str) -> dict[str, object]:
    payload = chat_payload(model, text)
    return payload | {
        "messages": [
            {"role": "system", "content": _PROPOSAL_PROMPT},
            {"role": "user", "content": text},
        ],
        "format": {
            "type": "object",
            "properties": {
                "tool": {"type": "string", "enum": ["none", *(tool.value for tool in ToolId)]},
                "arguments": {"type": "object", "additionalProperties": False},
            },
            "required": ["tool", "arguments"],
            "additionalProperties": False,
        },
        "options": {"num_ctx": 2048, "num_predict": 128, "temperature": 0},
    }


def parse_reply(data: dict[str, object], model: str) -> LocalReply:
    message = data.get("message")
    if data.get("model") != model or data.get("done") is not True or not isinstance(message, dict):
        raise OllamaUnavailable("Local Ollama returned an incomplete or unexpected reply.")
    content = message.get("content")
    if (
        message.get("role") != "assistant"
        or message.get("tool_calls")
        or not isinstance(content, str)
        or not content.strip()
        or len(content) > _MAX_REPLY_CHARS
    ):
        raise OllamaUnavailable("Local Ollama did not return a usable text reply.")
    return LocalReply(
        content,
        _token_count(data.get("prompt_eval_count")),
        _token_count(data.get("eval_count")),
    )


def parse_proposal(data: dict[str, object], model: str) -> LocalProposal:
    reply = parse_reply(data, model)
    if data.get("done_reason") == "length":
        raise OllamaUnavailable("The local proposal reached the output limit.")
    try:
        request = parse_tool_proposal(reply.text)
    except ToolRequestError as error:
        raise OllamaUnavailable("The local model returned an invalid tool proposal.") from error
    return LocalProposal(request, reply.prompt_tokens, reply.generated_tokens)


class OllamaChat(QObject):
    models_found = Signal(object)
    reply_received = Signal(object)
    proposal_received = Signal(object)
    failed = Signal(str)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._network = QNetworkAccessManager(self)
        self._network.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self._reply: QNetworkReply | None = None
        self._buffer = bytearray()
        self._deadline = QTimer(self)
        self._deadline.setSingleShot(True)
        self._deadline.timeout.connect(
            lambda: self._fail("Local Ollama exceeded the request deadline.")
        )

    def list_models(self) -> None:
        self._request(
            "/tags",
            None,
            2000,
            lambda data: self.models_found.emit(
                tuple(model.name for model in parse_local_models(data))
            ),
        )

    def send(self, model: str, text: str, *, proposal: bool = False) -> None:
        try:
            payload = proposal_payload(model, text) if proposal else chat_payload(model, text)
        except OllamaUnavailable as error:
            self.failed.emit(str(error))
            return

        def verify_inventory(data: dict[str, object]) -> None:
            if not any(entry.name == model for entry in parse_local_models(data)):
                raise OllamaUnavailable("The selected model is no longer installed locally.")
            self._request("/show", {"model": model}, 2000, verify_model)

        def deliver(data: dict[str, object]) -> None:
            if proposal:
                self.proposal_received.emit(parse_proposal(data, model))
            else:
                self.reply_received.emit(parse_reply(data, model))

        def verify_model(data: dict[str, object]) -> None:
            if data.get("remote_host") or data.get("remote_model"):
                raise OllamaUnavailable("The selected model resolves to a remote backend.")
            self._request("/chat", payload, 30000, deliver)

        self._request("/tags", None, 2000, verify_inventory)

    def cancel(self) -> None:
        reply, self._reply = self._reply, None
        self._deadline.stop()
        self._buffer.clear()
        if reply is not None:
            reply.abort()
            reply.deleteLater()

    def _fail(self, message: str) -> None:
        self.cancel()
        self.failed.emit(message)

    def _request(
        self,
        path: Literal["/tags", "/show", "/chat"],
        payload: dict[str, object] | None,
        deadline_ms: int,
        received: Callable[[dict[str, object]], None],
    ) -> None:
        if self._reply is not None:
            return
        request = QNetworkRequest(QUrl("http://127.0.0.1:11434/api" + path))
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
        )
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        reply = (
            self._network.get(request)
            if payload is None
            else self._network.post(request, json.dumps(payload).encode())
        )
        reply.setReadBufferSize(_MAX_RESPONSE_BYTES + 1)
        self._reply = reply
        reply.readyRead.connect(lambda: self._drain(reply))
        reply.finished.connect(lambda: self._receive(reply, received))
        self._deadline.start(deadline_ms)

    def _drain(self, reply: QNetworkReply) -> None:
        if reply is not self._reply:
            return
        self._buffer.extend(reply.read(_MAX_RESPONSE_BYTES + 1 - len(self._buffer)).data())
        if len(self._buffer) > _MAX_RESPONSE_BYTES:
            self._fail("Local Ollama response exceeded the size limit.")

    def _receive(self, reply: QNetworkReply, received: Callable[[dict[str, object]], None]) -> None:
        if reply is not self._reply:
            return
        self._drain(reply)
        if reply is not self._reply:
            return
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status != 200 or reply.error() is not QNetworkReply.NetworkError.NoError:
            self._fail("Local Ollama could not complete the request.")
            return
        self._reply = None
        self._deadline.stop()
        reply.deleteLater()
        try:
            data = json.loads(self._buffer)
        except (ValueError, RecursionError):
            self._fail("Local Ollama did not return usable JSON.")
            return
        self._buffer.clear()
        if not isinstance(data, dict):
            self._fail("Local Ollama response must be a JSON object.")
            return
        try:
            received(cast(dict[str, object], data))
        except OllamaUnavailable as error:
            self._fail(str(error))
