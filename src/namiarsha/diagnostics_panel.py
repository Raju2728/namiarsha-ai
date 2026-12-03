"""On-demand Windows event and local network evidence for Control Center."""

from collections.abc import Callable
from threading import Event

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QHideEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from namiarsha.diagnostic_assessment import assess_evidence
from namiarsha.network_evidence import NetworkEvidence, read_local_network
from namiarsha.system_events import Coverage, EventEvidence, read_system_events
from namiarsha.system_metrics import ResourceSnapshot

_EVIDENCE_LINKS = (
    '<a href="https://learn.microsoft.com/en-us/windows/win32/api/winevt/nf-winevt-evtquery" '
    'style="color:#493085">Event Log</a> · '
    '<a href="https://doc.qt.io/qtforpython-6.10/PySide6/QtNetwork/QNetworkInterface.html" '
    'style="color:#493085">Network interfaces</a> · '
    '<a href="https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/'
    'nf-processthreadsapi-getsystemtimes" style="color:#493085">CPU</a> · '
    '<a href="https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/'
    'ns-sysinfoapi-memorystatusex" style="color:#493085">Memory</a> · '
    '<a href="https://learn.microsoft.com/en-us/windows/win32/api/fileapi/'
    'nf-fileapi-getdiskfreespaceexw" style="color:#493085">Storage</a>'
)


class _ReadSignals(QObject):
    completed = Signal(object, object)


class _ReadEvidence(QRunnable):
    def __init__(
        self,
        event_reader: Callable[[Callable[[], bool]], EventEvidence],
        network_reader: Callable[[], NetworkEvidence | None],
    ) -> None:
        super().__init__()
        self._event_reader = event_reader
        self._network_reader = network_reader
        self.cancelled = Event()
        self.signals = _ReadSignals()

    def run(self) -> None:
        try:
            events = self._event_reader(self.cancelled.is_set)
        except OSError:
            events = EventEvidence(0, Coverage.UNAVAILABLE)
        try:
            network = None if self.cancelled.is_set() else self._network_reader()
        except OSError:
            network = None
        self.signals.completed.emit(events, network)


class DiagnosticsPanel(QWidget):
    def __init__(
        self,
        reader: Callable[[Callable[[], bool]], EventEvidence] = read_system_events,
        network_reader: Callable[[], NetworkEvidence | None] = read_local_network,
    ) -> None:
        super().__init__()
        self._reader = reader
        self._network_reader = network_reader
        self._cancelled: Event | None = None
        self._events: EventEvidence | None = None
        self._network: NetworkEvidence | None = None
        self._resources: ResourceSnapshot | None = None

        events, self.summary = self._card(
            "Windows System log", "Critical, error, and warning events · Last 24 hours",
            "Refresh to read recent events.",
        )
        network, self.network = self._card(
            "Local network", "Adapter status and address configuration",
            "Refresh to check local interfaces.",
        )
        assessment, self.assessment = self._card(
            "Evidence assessment", "Latest readings from each source",
            "Refresh evidence or take a System snapshot to begin.",
        )
        sources = QLabel(_EVIDENCE_LINKS, assessment)
        sources.setAccessibleName("Evidence sources")
        sources.setWordWrap(True)
        sources.setTextFormat(Qt.TextFormat.RichText)
        sources.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        sources.setOpenExternalLinks(True)
        assessment_layout = assessment.layout()
        if assessment_layout is not None:
            assessment_layout.addWidget(sources)

        scroll = QScrollArea(self)
        scroll.setObjectName("diagnosticEvidence")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("diagnosticCards")
        cards = QVBoxLayout(content)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(12)
        for card in (assessment, events, network):
            cards.addWidget(card)
        cards.addStretch()
        scroll.setWidget(content)

        self.refresh = QPushButton("&Refresh evidence", self)
        self.resources = QPushButton("Open &System snapshot", self)
        self.refresh.setAutoDefault(False)
        self.resources.setAutoDefault(False)
        self.refresh.clicked.connect(self._refresh)
        controls = QHBoxLayout()
        controls.addWidget(self.refresh)
        controls.addWidget(self.resources)
        controls.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)
        layout.addLayout(controls)
        layout.addWidget(scroll, 1)

    def _card(self, title: str, scope: str, initial: str) -> tuple[QFrame, QLabel]:
        card = QFrame(self)
        card.setObjectName("statusCard")
        heading = QLabel(title, card)
        heading.setObjectName("cardValue")
        detail = QLabel(scope, card)
        detail.setObjectName("cardLabel")
        detail.setWordWrap(True)
        summary = QLabel(initial, card)
        summary.setWordWrap(True)
        summary.setAccessibleName(f"{title} summary")
        summary.setTextFormat(Qt.TextFormat.PlainText)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        for label in (heading, detail, summary):
            layout.addWidget(label)
        return card, summary

    def _refresh(self) -> None:
        if self._cancelled is not None:
            self._cancel()
            return
        if not self.isVisible():
            return
        job = _ReadEvidence(self._reader, self._network_reader)
        job.signals.completed.connect(self._complete, Qt.ConnectionType.QueuedConnection)
        self._cancelled = job.cancelled
        if not QThreadPool.globalInstance().tryStart(job):
            self._cancelled = None
            self.summary.setText("Diagnostics is busy. Try refreshing again.")
            return
        self.refresh.setText("&Cancel")
        self.summary.setText("Reading Windows System events…")
        self.network.setText("Waiting for adapter snapshot…")
        self._events = None
        self._network = None
        self.assessment.setText("Collecting event and network evidence…")

    @Slot(object, object)
    def _complete(self, evidence: EventEvidence, network: NetworkEvidence | None) -> None:
        cancelled, self._cancelled = self._cancelled, None
        self.refresh.setText("&Refresh evidence")
        self.refresh.setEnabled(True)
        if cancelled is None or cancelled.is_set():
            self.summary.setText("Refresh canceled.")
            self.network.setText("Refresh canceled.")
            self._update_assessment()
            return
        self._events = evidence
        self._network = network
        if evidence.coverage is Coverage.UNAVAILABLE:
            self.summary.setText("Windows event evidence is unavailable.")
        elif evidence.coverage is Coverage.COMPLETE:
            self.summary.setText(f"Matching events: {evidence.count}.")
        else:
            reason = (
                "sample limit reached"
                if evidence.coverage is Coverage.CAPPED
                else "incomplete read"
            )
            self.summary.setText(f"Matching events: at least {evidence.count} ({reason}).")
        if network is None:
            self.network.setText("Local network evidence is unavailable.")
        else:
            self.network.setText(
                f"Operational interfaces: {network.operational} of {network.interfaces}\n"
                f"Operational with a non-link-local unicast address: {network.with_unicast}"
            )
        self._update_assessment()

    @Slot(object)
    def update_resources(self, snapshot: ResourceSnapshot) -> None:
        self._resources = snapshot
        if self._cancelled is None:
            self._update_assessment()

    def _update_assessment(self) -> None:
        observations = assess_evidence(self._events, self._network, self._resources)
        self.assessment.setText("\n".join(observations))

    def _cancel(self) -> None:
        if self._cancelled is not None and not self._cancelled.is_set():
            self._cancelled.set()
            self.refresh.setEnabled(False)
            self.summary.setText("Discarding this read. Waiting for Windows to finish.")

    def hideEvent(self, event: QHideEvent) -> None:
        self._cancel()
        super().hideEvent(event)
