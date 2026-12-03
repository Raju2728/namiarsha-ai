from types import SimpleNamespace

import pytest

from namiarsha import system_metrics
from namiarsha.system_metrics import CpuTimes, WindowsMetrics, cpu_usage_percent


@pytest.mark.parametrize(
    ("after", "expected"),
    [
        (CpuTimes(130, 170, 130), 70.0),
        (CpuTimes(150, 150, 100), 0.0),
        (CpuTimes(100, 150, 120), 100.0),
        (CpuTimes(100, 100, 100), None),
        (CpuTimes(90, 150, 120), None),
        (CpuTimes(150, 130, 120), None),
        (CpuTimes(100, 150, 99), None),
        (CpuTimes(130, 180, 150, primary_group_only=True), None),
    ],
)
def test_cpu_uses_deltas_that_account_for_kernel_idle(
    after: CpuTimes, expected: float | None
) -> None:
    assert cpu_usage_percent(CpuTimes(100, 100, 100), after) == expected


def test_non_windows_metrics_are_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(system_metrics, "sys", SimpleNamespace(platform="linux"))
    source = WindowsMetrics()
    assert source.cpu_times() is None
    assert source.physical_memory() is None
