"""Native desktop entry point for status and pet preferences."""

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from namiarsha.assistant_panel import AssistantActivity, AssistantPanel
from namiarsha.desktop_style import CONTROL_CENTER_STYLE
from namiarsha.pet.window import SIZE_OPTIONS, PetOverlay
from namiarsha.tool_workflow import MockToolWorkflow
from namiarsha.tools_panel import ToolsPanel
from namiarsha.windows_shortcut import ASSISTANT_SHORTCUT


class ControlCenter(QDialog):
    def __init__(
        self, pet: PetOverlay, assistant: AssistantPanel, workflow: MockToolWorkflow | None = None
    ) -> None:
        super().__init__()
        self.setWindowTitle("Namiarsha Control Center")
        self.resize(460, 290)
        self.setStyleSheet(CONTROL_CENTER_STYLE)
        self._pet = pet
        self._assistant = assistant

        self.assistant_status = QLabel(assistant.activity.value, self)
        self.pet_status = QLabel(pet.presentation.state.value, self)
        self.shortcut_status = QLabel(self)
        self.set_shortcut_available(False)
        self.assistant_button = QPushButton("&Open assistant", self)
        self.assistant_button.setObjectName("openAssistant")
        self.assistant_button.setAutoDefault(False)
        self.assistant_button.clicked.connect(self.open_assistant)
        self.assistant_button.setEnabled(not pet.presentation.gaming)

        overview = QWidget(self)
        overview_form = QFormLayout(overview)
        overview_form.setContentsMargins(20, 18, 20, 18)
        overview_form.setVerticalSpacing(12)
        overview_form.addRow("Assistant", self.assistant_status)
        overview_form.addRow("Pet", self.pet_status)
        overview_form.addRow("Assistant shortcut", self.shortcut_status)
        overview_form.addRow(self.assistant_button)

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
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 18)
        layout.setSpacing(12)
        title = QLabel("Control center", self)
        title.setObjectName("centerTitle")
        layout.addWidget(title)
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

    def _sync_preferences(self) -> None:
        self.pet_size.setCurrentIndex(self.pet_size.findData(self._pet.width()))
        self.reduced_motion.setChecked(self._pet.presentation.reduced_motion)

    def _sync_activity(self, activity: AssistantActivity) -> None:
        self.assistant_status.setText(activity.value)
