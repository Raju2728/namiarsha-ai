from pathlib import Path
from typing import cast

import pytest

from namiarsha.consent import REVIEW_TTL_SECONDS, ConsentPolicy
from namiarsha.tool_policy import ToolId, ToolRequest
from namiarsha.tool_workflow import (
    AUDIT_LIMIT,
    AuditOutcome,
    AuditUnavailable,
    MockResult,
    MockToolWorkflow,
    ToolAudit,
)

CALCULATOR = ToolRequest(ToolId.OPEN_CALCULATOR)
STATUS = ToolRequest(ToolId.ASSISTANT_STATUS)


def test_exact_approval_simulates_once_and_audits_only_fixed_fields(tmp_path: Path) -> None:
    path = tmp_path / "audit.sqlite3"
    workflow = MockToolWorkflow(ToolAudit(path))
    assert workflow.preview(CALCULATOR) is None
    review = workflow.request_review(CALCULATOR)
    assert review is not None
    result = workflow.approve(review)
    assert result is not None and result.tool is ToolId.OPEN_CALCULATOR
    assert "Dry run verified" in result.message
    assert workflow.approve(review) is None
    entries = ToolAudit(path).recent()
    assert [entry.outcome for entry in entries] == [
        AuditOutcome.DENIED,
        AuditOutcome.SIMULATED,
        AuditOutcome.REVIEWED,
        AuditOutcome.DENIED,
    ]
    assert entries[1].tool is ToolId.OPEN_CALCULATOR
    assert review.review_id.encode() not in path.read_bytes()


def test_stop_and_denial_block_simulation_after_reset(tmp_path: Path) -> None:
    workflow = MockToolWorkflow(ToolAudit(tmp_path / "audit.sqlite3"))
    rejected = workflow.request_review(CALCULATOR)
    pending = workflow.request_review(CALCULATOR)
    assert rejected is not None and pending is not None
    workflow.deny(rejected)
    assert workflow.approve(rejected) is None
    workflow.stop()
    assert workflow.stopped
    assert workflow.preview(STATUS) is None and workflow.request_review(CALCULATOR) is None
    assert workflow.approve(pending) is None
    workflow.reset_stop()
    assert not workflow.stopped and workflow.approve(pending) is None
    assert workflow.preview(STATUS) is not None
    outcomes = {entry.outcome for entry in workflow.audit.recent()}
    assert AuditOutcome.STOPPED in outcomes and AuditOutcome.RESET in outcomes


def test_expired_review_and_incorrect_adapter_result_are_not_reported_as_verified(
    tmp_path: Path,
) -> None:
    now = 0.0
    workflow = MockToolWorkflow(
        ToolAudit(tmp_path / "audit.sqlite3"),
        ConsentPolicy(lambda: now),
        adapter=lambda request: MockResult(ToolId.ASSISTANT_STATUS, "Wrong outcome"),
    )
    expired = workflow.request_review(CALCULATOR)
    assert expired is not None
    now = REVIEW_TTL_SECONDS
    assert workflow.approve(expired) is None
    review = workflow.request_review(CALCULATOR)
    assert review is not None
    assert workflow.approve(review) is None
    assert all(event.outcome is not AuditOutcome.SIMULATED for event in workflow.audit.recent())


def test_audit_retention_and_untrusted_tool_redaction(tmp_path: Path) -> None:
    audit = ToolAudit(tmp_path / "audit.sqlite3")
    for _ in range(AUDIT_LIMIT + 5):
        audit.append(AuditOutcome.DENIED, cast(ToolId, "private-input"))
    audit.append(AuditOutcome.RESET)
    entries = audit.recent()
    assert len(entries) == AUDIT_LIMIT and entries[0].outcome is AuditOutcome.RESET
    assert all(entry.tool is None for entry in entries)
    assert b"private-input" not in (tmp_path / "audit.sqlite3").read_bytes()


def test_audit_failure_revokes_pending_review_and_keeps_stop_latched(tmp_path: Path) -> None:
    directory = tmp_path / "directory-in-place-of-db"
    directory.mkdir()
    consent = ConsentPolicy()
    workflow = MockToolWorkflow(ToolAudit(directory), consent)
    with pytest.raises(AuditUnavailable):
        workflow.request_review(CALCULATOR)
    pending = consent.request_review(CALCULATOR)
    assert pending is not None
    with pytest.raises(AuditUnavailable):
        workflow.stop()
    assert workflow.stopped and consent.approve(pending) is None
    with pytest.raises(AuditUnavailable):
        workflow.reset_stop()
    assert workflow.stopped
