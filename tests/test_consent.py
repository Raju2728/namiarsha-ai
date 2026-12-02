from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import cast

from namiarsha.consent import MAX_OPEN_REVIEWS, REVIEW_TTL_SECONDS, ConsentPolicy
from namiarsha.tool_policy import Decision, ToolId, ToolRequest, parse_tool_request


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


CALCULATOR = ToolRequest(ToolId.OPEN_CALCULATOR)
STATUS = ToolRequest(ToolId.ASSISTANT_STATUS)


def test_approved_normalized_proposal_is_dry_run_only_and_single_use() -> None:
    policy = ConsentPolicy()
    proposal = parse_tool_request('{"arguments":{},"tool":"app.open_calculator"}')
    review = policy.request_review(proposal)
    assert review is not None and review.request == CALCULATOR
    assert policy.consume_for_dry_run(review, b"unissued") is Decision.DENIED
    grant = policy.approve(review)
    assert grant is not None
    assert policy.approve(review) is None
    assert policy.consume_for_dry_run(review, grant) is Decision.DRY_RUN
    assert policy.consume_for_dry_run(review, grant) is Decision.DENIED


def test_changed_request_wrong_token_and_duplicate_occurrence_are_denied() -> None:
    policy = ConsentPolicy()
    first = policy.request_review(CALCULATOR)
    second = policy.request_review(CALCULATOR)
    assert first is not None and second is not None and first != second
    grant = policy.approve(first)
    other_grant = policy.approve(second)
    assert grant is not None and other_grant is not None

    changed = replace(first, request=STATUS)
    assert policy.approve(changed) is None
    assert policy.consume_for_dry_run(changed, grant) is Decision.DENIED
    forged = replace(first, request=ToolRequest(cast(ToolId, "app.open_calculator")))
    assert policy.consume_for_dry_run(forged, grant) is Decision.DENIED
    assert policy.consume_for_dry_run(second, grant) is Decision.DENIED
    assert policy.consume_for_dry_run(first, cast(bytes, "not a token")) is Decision.DENIED
    assert policy.consume_for_dry_run(first, grant) is Decision.DRY_RUN
    assert policy.consume_for_dry_run(second, other_grant) is Decision.DRY_RUN


def test_denial_revokes_pending_and_approved_reviews() -> None:
    policy = ConsentPolicy()
    pending = policy.request_review(CALCULATOR)
    approved = policy.request_review(CALCULATOR)
    assert pending is not None and approved is not None
    grant = policy.approve(approved)
    assert grant is not None
    policy.deny(pending)
    policy.deny(approved)
    assert policy.approve(pending) is None
    assert policy.consume_for_dry_run(approved, grant) is Decision.DENIED


def test_foreign_or_malformed_review_cannot_use_a_grant() -> None:
    policy = ConsentPolicy()
    review = policy.request_review(CALCULATOR)
    assert review is not None
    grant = policy.approve(review)
    assert grant is not None
    other_policy = ConsentPolicy()
    assert other_policy.approve(review) is None
    assert other_policy.consume_for_dry_run(review, grant) is Decision.DENIED
    malformed_id = replace(review, review_id=cast(str, []))
    assert policy.consume_for_dry_run(malformed_id, grant) is Decision.DENIED
    assert policy.request_review(cast(ToolRequest, None)) is None


def test_review_and_grant_expire_at_original_deadline() -> None:
    clock = Clock()
    policy = ConsentPolicy(clock)
    pending = policy.request_review(CALCULATOR)
    approved = policy.request_review(CALCULATOR)
    assert pending is not None and approved is not None
    clock.now = REVIEW_TTL_SECONDS - 0.5
    grant = policy.approve(approved)
    assert grant is not None
    clock.now = REVIEW_TTL_SECONDS
    assert policy.approve(pending) is None
    assert policy.consume_for_dry_run(approved, grant) is Decision.DENIED


def test_stop_revokes_all_grants_and_reset_does_not_resurrect_them() -> None:
    policy = ConsentPolicy()
    review = policy.request_review(CALCULATOR)
    assert review is not None
    grant = policy.approve(review)
    assert grant is not None
    policy.stop()
    assert policy.request_review(CALCULATOR) is None
    assert policy.consume_for_dry_run(review, grant) is Decision.DENIED
    policy.reset_stop()
    assert policy.consume_for_dry_run(review, grant) is Decision.DENIED
    assert policy.request_review(CALCULATOR) is not None


def test_registry_denies_reviews_for_non_consent_tools_and_bounds_capacity() -> None:
    clock = Clock()
    policy = ConsentPolicy(clock)
    assert policy.request_review(STATUS) is None
    assert policy.request_review(ToolRequest(cast(ToolId, "shell"))) is None
    for _ in range(MAX_OPEN_REVIEWS):
        assert policy.request_review(CALCULATOR) is not None
    assert policy.request_review(CALCULATOR) is None
    clock.now = REVIEW_TTL_SECONDS
    assert policy.request_review(CALCULATOR) is not None


def test_concurrent_replay_can_consume_only_once() -> None:
    policy = ConsentPolicy()
    review = policy.request_review(CALCULATOR)
    assert review is not None
    grant = policy.approve(review)
    assert grant is not None
    with ThreadPoolExecutor(max_workers=8) as pool:
        attempts = [pool.submit(policy.consume_for_dry_run, review, grant) for _ in range(16)]
    outcomes = [attempt.result() for attempt in attempts]
    assert outcomes.count(Decision.DRY_RUN) == 1
    assert outcomes.count(Decision.DENIED) == 15
