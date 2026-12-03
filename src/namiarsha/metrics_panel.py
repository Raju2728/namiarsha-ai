"""On-demand CPU, memory and storage snapshot for Control Center."""

from datetime import datetime

from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QHideEvent
from PySide6.QtWidgets import QFormLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from namiarsha.system_metrics import (
    CpuTimes,
    MetricsSource,
    ResourceSnapshot,
    WindowsMetrics,
    cpu_usage_percent,
)

_SAMPLE_MS = 500
_GIB = 1024**3


class MetricsPanel(QWidget):
    snapshot_collected = Signal(object)

    def __init__(self, source: MetricsSource | None = None) -> None:
        super().__init__()
        self._source = WindowsMetrics() if source is None else source
        self._baseline: CpuTimes | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(_SAMPLE_MS)
        self._timer.timeout.connect(self._finish)

        self.cpu = QLabel("—", self)
        self.cpu.setAccessibleName("CPU usage")
        self.memory = QLabel("—", self)
        self.memory.setAccessibleName("Physical memory")
        self.storage = QLabel("—", self)
        self.storage.setAccessibleName("Windows volume")
        self.status = QLabel("Refresh to take a local snapshot.", self)
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.refresh = QPushButton("&Refresh", self)
        self.refresh.setAutoDefault(False)
        self.refresh.clicked.connect(self._start)

        values = QFormLayout()
        values.setVerticalSpacing(12)
        values.addRow("CPU usage", self.cpu)
        values.addRow("Physical memory", self.memory)
        values.addRow("Windows volume", self.storage)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addLayout(values)
        layout.addWidget(self.status)
        layout.addWidget(self.refresh)
        layout.addStretch()

    def _start(self) -> None:
        if self._timer.isActive():
            self._cancel()
            return
        if not self.isVisible():
            return
        self.cpu.setText("—")
        self.memory.setText("—")
        self.storage.setText("—")
        self._baseline = self._source.cpu_times()
        if self._baseline is None:
            self._finish()
        else:
            self.status.setText("Sampling CPU…")
            self.refresh.setText("&Cancel")
            self._timer.start()

    def _finish(self) -> None:
        baseline, self._baseline = self._baseline, None
        sample = self._source.cpu_times() if baseline is not None else None
        cpu = cpu_usage_percent(baseline, sample) if baseline and sample else None
        primary_group_only = baseline is not None and baseline.primary_group_only
        if cpu is None:
            self.cpu.setText("Unavailable")
        else:
            scope = " · primary processor group" if primary_group_only else ""
            self.cpu.setText(f"{cpu:.1f}%{scope}")

        memory = self._source.physical_memory()
        if memory is None:
            self.memory.setText("Unavailable")
        else:
            used_gib = memory.used_bytes / _GIB
            total_gib = memory.total_bytes / _GIB
            self.memory.setText(f"{used_gib:.1f} of {total_gib:.1f} GiB used")

        storage = self._source.windows_storage()
        self.storage.setText(
            "Unavailable" if storage is None else
            f"{storage.available_bytes / _GIB:.1f} of {storage.total_bytes / _GIB:.1f} GiB free"
        )
        if cpu is None or memory is None or storage is None:
            self.status.setText("Some Windows counters were unavailable. You can refresh again.")
        else:
            self.status.setText("Snapshot complete. Refresh again to update.")
        self.refresh.setText("&Refresh")
        self.snapshot_collected.emit(
            ResourceSnapshot(datetime.now().astimezone(), cpu, primary_group_only, memory, storage)
        )

    def _cancel(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
            self._baseline = None
            self.status.setText("Sampling canceled. Refresh to start again.")
            self.refresh.setText("&Refresh")

    def hideEvent(self, event: QHideEvent) -> None:
        self._cancel()
        super().hideEvent(event)
