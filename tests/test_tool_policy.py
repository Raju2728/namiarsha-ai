from typing import cast

import pytest

from namiarsha.tool_policy import (
    Decision,
    ToolId,
    ToolRequest,
    ToolRequestError,
    decide,
    parse_tool_request,
)


@pytest.mark.parametrize(
    ("tool", "expected"),
    [
        (ToolId.ASSISTANT_STATUS, Decision.DRY_RUN),
        (ToolId.OPEN_CALCULATOR, Decision.CONSENT_REQUIRED),
    ],
)
def test_allowlist_makes_preview_only_decisions(tool: ToolId, expected: Decision) -> None:
    request = parse_tool_request(f'{{"tool": "{tool}", "arguments": {{}}}}')
    assert request == ToolRequest(tool)
    assert decide(request) is expected
    assert decide(request, emergency_stop=True) is Decision.DENIED


@pytest.mark.parametrize(
    "payload",
    [
        "{}",
        "[]",
        "{",
        '{"tool": "shell", "arguments": {}}',
        '{"tool": "none", "arguments": {}}',
        '{"tool": "assistant.status", "arguments": {}, "approved": true}',
        '{"tool": "assistant.status", "tool": "app.open_calculator", "arguments": {}}',
        '{"tool": "app.open_calculator", "arguments": {"executable": "calc.exe"}}',
        '{"tool": "assistant.status", "arguments": {"x": 1, "x": 2}}',
        '{"tool": "assistant.status", "arguments": null}',
        '{"tool": true, "arguments": {}}',
        " " * 4097,
        '"' + "é" * 2500 + '"',
        "[" * 1500 + "]" * 1500,
        chr(0xD800),
    ],
)
def test_invalid_or_adversarial_proposals_fail_closed(payload: str) -> None:
    with pytest.raises(ToolRequestError):
        parse_tool_request(payload)


def test_policy_rejects_a_forged_typed_request() -> None:
    assert decide(ToolRequest(cast(ToolId, "assistant.status"))) is Decision.DENIED
