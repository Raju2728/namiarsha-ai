"""Native desktop entry point for status and pet preferences."""

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from namiarsha.actions_panel import ActionsPanel
from namiarsha.assistant_panel import AssistantActivity, AssistantPanel
from namiarsha.desktop_brand import BrandMark, brand_pixmap
from namiarsha.desktop_style import CONTROL_CENTER_STYLE
from namiarsha.diagnostics_panel import DiagnosticsPanel
from namiarsha.metrics_panel import MetricsPanel
from namiarsha.pet.window import SIZE_OPTIONS, PetOverlay
from namiarsha.tool_workflow import MockToolWorkflow
from namiarsha.tools_panel import ToolsPanel
from namiarsha.windows_shortcut import ASSISTANT_SHORTCUT


def _status_card(parent: QWidget, title: str, value: QLabel) -> QFrame:
    card = QFrame(parent)
    card.setObjectName("statusCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(13, 10, 13, 10)
    layout.setSpacing(4)
    heading = QLabel(title, card)
    heading.setObjectName("cardLabel")
    value.setObjectName("cardValue")
    value.setWordWrap(True)
    value.setAccessibleName(title)
    layout.addWidget(heading)
    layout.addWidget(value)
    layout.addStretch()
    return card


class ControlCenter(QDialog):
    def __init__(
        self, pet: PetOverlay, assistant: AssistantPanel, workflow: MockToolWorkflow | None = None
    ) -> None:
        super().__init__()
        self.setWindowTitle("Namiarsha Control Center")
        self.setWindowIcon(QIcon(brand_pixmap(64, self.devicePixelRatioF())))
        self.resize(590, 420)
        self.setStyleSheet(CONTROL_CENTER_STYLE)
        self._pet = pet
        self._assistant = assistant

        self.assistant_status = QLabel(assistant.activity_text, self)
        self.pet_status = QLabel(pet.presentation.state.value, self)
        self.shortcut_status = QLabel(self)
        self.set_shortcut_available(False)
        self.assistant_button = QPushButton("&Open assistant", self)
        self.assistant_button.setObjectName("openAssistant")
        self.assistant_button.setAutoDefault(False)
        self.assistant_button.clicked.connect(self.open_assistant)
        self.assistant_button.setEnabled(not pet.presentation.gaming)

        overview = QWidget(self)
        overview_layout = QVBoxLayout(overview)
        overview_layout.setContentsMargins(14, 14, 14, 14)
        overview_layout.setSpacing(10)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        cards.addWidget(_status_card(overview, "Assistant", self.assistant_status), 2)
        cards.addWidget(_status_card(overview, "Desktop pet", self.pet_status), 1)
        overview_layout.addLayout(cards)
        overview_layout.addWidget(_status_card(overview, "Keyboard shortcut", self.shortcut_status))
        overview_layout.addStretch()

        self.pet_size = QComboBox(self)
        self.pet_size.setAccessibleName("Pet size")
        for label, side in SIZE_OPTIONS:
            self.pet_size.addItem(label, side)
        self.reduced_motion = QCheckBox("&Reduced motion", self)
        appearance = QWidget(self)
        appearance_form = QFormLayout(appearance)
        appearance_form.setContentsMargins(20, 18, 20, 18)
        appearance_form.setVerticalSpacing(12)
        appearance_form.addRow("Pet &size", self.pet_size)
        appearance_form.addRow(self.reduced_motion)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(overview, "&Overview")
        self.tabs.addTab(appearance, "&Appearance")
        self.tools = ToolsPanel(workflow) if workflow is not None else None
        if self.tools is not None:
            self.tabs.addTab(self.tools, "&Tools")
        self.metrics = MetricsPanel()
        self.tabs.addTab(self.metrics, "&System")
        self.actions_panel = ActionsPanel(workflow) if workflow is not None else None
        if self.actions_panel is not None:
            self.tabs.addTab(self.actions_panel, "Ac&tions")
        self.diagnostics = DiagnosticsPanel()
        self.tabs.addTab(self.diagnostics, "&Diagnostics")
        self.diagnostics.resources.clicked.connect(self._show_resources)
        self.metrics.snapshot_collected.connect(self.diagnostics.update_resources)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 18)
        layout.setSpacing(14)
        banner = QFrame(self)
        banner.setObjectName("centerBanner")
        banner_layout = QHBoxLayout(banner)
        banner_layout.setContentsMargins(13, 11, 13, 11)
        banner_layout.setSpacing(12)
        banner_layout.addWidget(BrandMark(banner, 48, 4))
        title = QLabel("Control center", banner)
        title.setObjectName("centerTitle")
        banner_layout.addWidget(title, 1)
        banner_layout.addWidget(self.assistant_button)
        layout.addWidget(banner)
        layout.addWidget(self.tabs)

        self.pet_size.activated.connect(self._apply_size)
        self.reduced_motion.clicked.connect(pet.set_reduced_motion)
        pet.appearance_changed.connect(self._sync_preferences)
        pet.status_changed.connect(self.pet_status.setText)
        pet.gaming_changed.connect(self._apply_gaming)
        assistant.activity_changed.connect(self._sync_activity)
        self._sync_preferences()

    def show_center(self) -> None:
        if not self._pet.presentation.gaming:
            self.show()
            self.raise_()
            self.activateWindow()

    def open_assistant(self) -> None:
        if not self._pet.presentation.gaming:
            self._assistant.show_for_input()

    def set_shortcut_available(self, available: bool) -> None:
        self.shortcut_status.setText(
            ASSISTANT_SHORTCUT if available else "Unavailable · use the pet or tray menu"
        )

    def _apply_gaming(self, enabled: bool) -> None:
        self.assistant_button.setEnabled(not enabled)
        if enabled:
            if self.tools is not None:
                self.tools.cancel_review()
            self.hide()
            if self._assistant.isVisible():
                self._assistant.reject()

    def done(self, result: int) -> None:
        if self.tools is not None:
            self.tools.cancel_review()
        super().done(result)

    def _apply_size(self, index: int) -> None:
        self._pet.set_size(SIZE_OPTIONS[index][1])

    def _show_resources(self) -> None:
        self.tabs.setCurrentWidget(self.metrics)
        self.metrics.refresh.setFocus()

    def _sync_preferences(self) -> None:
        self.pet_size.setCurrentIndex(self.pet_size.findData(self._pet.width()))
        self.reduced_motion.setChecked(self._pet.presentation.reduced_motion)

    def _sync_activity(self, _activity: AssistantActivity) -> None:
        self.assistant_status.setText(self._assistant.activity_text)
