from collections.abc import Callable

import pytest

from namiarsha.system_events import Coverage, EventEvidence, count_event_window


def test_empty_and_complete_evidence() -> None:
    assert count_event_window(lambda *_: 0) == EventEvidence(0, Coverage.COMPLETE)
    batches = iter((12, 20, 0))
    assert count_event_window(lambda *_: next(batches)) == EventEvidence(32, Coverage.COMPLETE)


def test_count_is_capped_and_requests_a_bounded_batch() -> None:
    def read(size: int, timeout_ms: int) -> int:
        assert size == 33 and 0 < timeout_ms <= 750
        return size

    assert count_event_window(read) == EventEvidence(32, Coverage.CAPPED)


def fail_read(*_: int) -> int:
    raise OSError("fixture simulates unavailable log")


@pytest.mark.parametrize("read", [fail_read, lambda *_: 34])
def test_unavailable_is_distinct_from_empty(read: Callable[[int, int], int]) -> None:
    assert count_event_window(read) == EventEvidence(0, Coverage.UNAVAILABLE)


def test_elapsed_budget_preserves_partial_count() -> None:
    times = iter((0.0, 0.0, 1.0))
    result = count_event_window(lambda *_: 3, lambda: next(times))
    assert result == EventEvidence(3, Coverage.PARTIAL)
    assert result.describe().endswith("at least 3 (incomplete read).")


def test_cancellation_prevents_another_event_batch() -> None:
    calls = 0

    def read(*_: int) -> int:
        nonlocal calls
        calls += 1
        return 2

    evidence = count_event_window(read, cancelled=lambda: calls > 0)
    assert calls == 1
    assert evidence == EventEvidence(2, Coverage.PARTIAL)
