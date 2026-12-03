import pytest

from namiarsha.ollama_chat import (
    LocalProposal,
    LocalReply,
    chat_payload,
    parse_proposal,
    parse_reply,
    proposal_payload,
)
from namiarsha.ollama_client import OllamaUnavailable
from namiarsha.tool_policy import ToolId, ToolRequest


def test_chat_payload_limits_context_and_contains_only_explicit_message() -> None:
    payload = chat_payload("local:1b", "hello")
    assert payload["messages"] == [{"role": "user", "content": "hello"}]
    assert payload["options"] == {"num_ctx": 2048, "num_predict": 256}
    assert payload["keep_alive"] == "30s" and payload["stream"] is False
    assert "tools" not in payload
    assert "format" not in payload
    with pytest.raises(OllamaUnavailable):
        chat_payload("local:1b", "x" * 513)


@pytest.mark.parametrize(
    "override",
    [
        {"done": False},
        {"model": "different:1b"},
        {"message": {"role": "tool", "content": "unexpected"}},
        {"message": {"role": "assistant", "content": "unexpected", "tool_calls": [{}]}},
        {"message": {"role": "assistant", "content": " "}},
    ],
)
def test_chat_reply_rejects_unexpected_or_nontext_result(override: dict[str, object]) -> None:
    reply = {"done": True, "model": "local:1b", "message": {"role": "assistant", "content": "hi"}}
    assert parse_reply(reply, "local:1b") == LocalReply("hi", None, None)
    with pytest.raises(OllamaUnavailable):
        parse_reply(reply | override, "local:1b")


@pytest.mark.parametrize("reported", [True, -1, 1.5, "7", 2**63])
def test_chat_ignores_invalid_token_count_and_preserves_zero(reported: object) -> None:
    reply = {
        "done": True,
        "model": "local:1b",
        "message": {"role": "assistant", "content": "hi"},
        "prompt_eval_count": reported,
        "eval_count": 0,
    }
    assert parse_reply(reply, "local:1b") == LocalReply("hi", None, 0)


def test_proposal_payload_uses_schema_without_callable_tools() -> None:
    payload = proposal_payload("local:1b", "Open Calculator")
    assert "tools" not in payload
    assert payload["options"] == {"num_ctx": 2048, "num_predict": 128, "temperature": 0}
    messages = payload["messages"]
    assert isinstance(messages, list) and len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1] == {"role": "user", "content": "Open Calculator"}
    schema = payload["format"]
    assert isinstance(schema, dict) and schema["additionalProperties"] is False


def proposal_reply(content: str) -> dict[str, object]:
    return {
        "done": True,
        "model": "local:1b",
        "message": {"role": "assistant", "content": content},
        "prompt_eval_count": 18,
        "eval_count": 9,
    }


@pytest.mark.parametrize(
    ("name", "expected"),
    [("none", None), ("app.open_calculator", ToolRequest(ToolId.OPEN_CALCULATOR))],
)
def test_proposal_returns_typed_request_or_no_match(
    name: str, expected: ToolRequest | None
) -> None:
    response = proposal_reply(f'{{"tool":"{name}","arguments":{{}}}}')
    assert parse_proposal(response, "local:1b") == LocalProposal(expected, 18, 9)


@pytest.mark.parametrize(
    "content",
    [
        '{"tool":"shell","arguments":{}}',
        '{"tool":"none","arguments":{},"approved":true}',
        '{"tool":"none","tool":"assistant.status","arguments":{}}',
        '{"tool":"app.open_calculator","arguments":{"executable":"calc.exe"}}',
        '{"tool":"app.open_calculator","arguments":',
        '```json\n{"tool":"none","arguments":{}}\n```',
    ],
)
def test_proposal_rejects_untrusted_response(content: str) -> None:
    with pytest.raises(OllamaUnavailable, match="invalid tool proposal"):
        parse_proposal(proposal_reply(content), "local:1b")


def test_proposal_rejects_output_that_hit_the_token_limit() -> None:
    response = proposal_reply('{"tool":"none","arguments":{}}') | {"done_reason": "length"}
    with pytest.raises(OllamaUnavailable, match="output limit"):
        parse_proposal(response, "local:1b")
