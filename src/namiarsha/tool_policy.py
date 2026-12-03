"""Parse and classify allowlisted mock proposals without executing them."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

_MAX_PROPOSAL_BYTES = 4096


class ToolRequestError(ValueError):
    """An untrusted tool proposal is invalid or unsupported."""


class ToolId(StrEnum):
    ASSISTANT_STATUS = "assistant.status"
    OPEN_CALCULATOR = "app.open_calculator"


class Decision(StrEnum):
    DRY_RUN = "dry-run only"
    CONSENT_REQUIRED = "consent required"
    DENIED = "denied"


@dataclass(frozen=True, slots=True)
class ToolRequest:
    tool: ToolId


_RULES: Mapping[ToolId, Decision] = MappingProxyType(
    {
        ToolId.ASSISTANT_STATUS: Decision.DRY_RUN,
        ToolId.OPEN_CALCULATOR: Decision.CONSENT_REQUIRED,
    }
)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    values: dict[str, object] = {}
    for key, value in pairs:
        if key in values:
            raise ToolRequestError("The proposal contains duplicate keys.")
        values[key] = value
    return values


def parse_tool_request(payload: str) -> ToolRequest:
    return _allowlisted_request(_parse_tool_id(payload))


def parse_tool_proposal(payload: str) -> ToolRequest | None:
    tool = _parse_tool_id(payload)
    return None if tool == "none" else _allowlisted_request(tool)


def _parse_tool_id(payload: str) -> str:
    if len(payload) > _MAX_PROPOSAL_BYTES:
        raise ToolRequestError("The proposal exceeds the size limit.")
    try:
        if len(payload.encode("utf-8")) > _MAX_PROPOSAL_BYTES:
            raise ToolRequestError("The proposal exceeds the size limit.")
        raw = json.loads(payload, object_pairs_hook=_unique_object)
    except (json.JSONDecodeError, UnicodeEncodeError, RecursionError) as error:
        raise ToolRequestError("The proposal must contain valid JSON.") from error

    if not isinstance(raw, dict) or raw.keys() != {"tool", "arguments"}:
        raise ToolRequestError("The proposal must contain only tool and arguments.")
    if not isinstance(raw["tool"], str) or raw["arguments"] != {}:
        raise ToolRequestError("This registry requires a tool ID and empty arguments.")
    return raw["tool"]


def _allowlisted_request(tool: str) -> ToolRequest:
    try:
        return ToolRequest(ToolId(tool))
    except ValueError as error:
        raise ToolRequestError("The tool is not allowlisted.") from error


def decide(request: ToolRequest, *, emergency_stop: bool = False) -> Decision:
    if (
        emergency_stop
        or not isinstance(request, ToolRequest)
        or not isinstance(request.tool, ToolId)
    ):
        return Decision.DENIED
    return _RULES.get(request.tool, Decision.DENIED)
