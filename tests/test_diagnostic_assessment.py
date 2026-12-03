from datetime import UTC, datetime

import pytest

from namiarsha.diagnostic_assessment import assess_evidence
from namiarsha.network_evidence import NetworkEvidence
from namiarsha.system_events import Coverage, EventEvidence
from namiarsha.system_metrics import PhysicalMemory, ResourceSnapshot


@pytest.mark.parametrize("coverage", [Coverage.PARTIAL, Coverage.CAPPED])
def test_incomplete_events_stay_a_lower_bound(coverage: Coverage) -> None:
    result = assess_evidence(EventEvidence(4, coverage), NetworkEvidence(2, 2, 0), None)
    assert "lower bound" in result[0]
    assert "zero operational interfaces with an eligible" in result[1]
    assert "refresh" in result[2]
    assert "cause undetermined" in result[-1]


def test_unavailable_evidence_is_distinct_from_observed_zero() -> None:
    missing = assess_evidence(EventEvidence(0, Coverage.UNAVAILABLE), None, None)
    empty = assess_evidence(EventEvidence(0, Coverage.COMPLETE), NetworkEvidence(3, 0, 0), None)
    assert "missing" in missing[0] and "missing" in missing[1]
    assert "zero matching events" in empty[0]
    assert "zero operational non-loopback interfaces" in empty[1]


def test_preserves_snapshot_scope_missing_counter_and_exact_free_space() -> None:
    snapshot = ResourceSnapshot(
        datetime(2026, 12, 3, 14, 15, 16, tzinfo=UTC),
        23.4,
        True,
        None,
        PhysicalMemory(1024**3, 0),
    )
    result = assess_evidence(
        EventEvidence(1, Coverage.COMPLETE), NetworkEvidence(2, 1, 1), snapshot
    )
    assert "Event Viewer" in result[0] and "Reachability is untested" in result[1]
    assert "14:15:16 UTC" in result[2]
    assert "CPU 23.4% (primary processor group)" in result[2]
    assert "memory unavailable" in result[2] and "0 bytes free" in result[2]
