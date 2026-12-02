"""A local, mock-only text entry point for the mini assistant."""

from collections.abc import Callable
from enum import StrEnum

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)


class AssistantActivity(StrEnum):
    READY = "Ready in mock mode"
    WORKING = "Preparing mock response…"
    SUCCESS = "Mock response ready"
    ERROR = "Mock response failed"
    CANCELED = "Canceled"


class MockReplyError(Exception):
    """The mock responder could not produce a reply."""


def mock_reply(text: str) -> str:
    return f"Mock received: {text}"


class AssistantPanel(QDialog):
    activity_changed = Signal(object)

    def __init__(self, respond: Callable[[str], str] = mock_reply) -> None:
        super().__init__()
        self.setWindowTitle("Namiarsha Assistant")
        self.resize(340, 230)

        self.prompt = QLineEdit(self)
        self.prompt.setMaxLength(512)
        self.prompt.setAccessibleName("Message")
        label = QLabel("&Message", self)
        label.setBuddy(self.prompt)
        self.send = QPushButton("&Send", self)
        self.cancel = QPushButton("&Cancel", self)
        self.send.setAutoDefault(False)
        self.cancel.setAutoDefault(False)
        self._respond = respond
        self._activity = AssistantActivity.READY
        self.status = QLabel(self._activity.value, self)
        self.reply = QPlainTextEdit(self)
        self.reply.setReadOnly(True)
        self.reply.setAccessibleName("Mock response")

        controls = QHBoxLayout()
        controls.addStretch()
        controls.addWidget(self.send)
        controls.addWidget(self.cancel)
        layout = QVBoxLayout(self)
        for widget in (label, self.prompt, self.status, self.reply):
            layout.addWidget(widget)
        layout.addLayout(controls)

        self._pending: str | None = None
        self._reply_timer = QTimer(self)
        self._reply_timer.setSingleShot(True)
        self._reply_timer.timeout.connect(self._finish)
        self.prompt.returnPressed.connect(self._submit)
        self.prompt.textChanged.connect(self._update_controls)
        self.send.clicked.connect(self._submit)
        self.cancel.clicked.connect(self._cancel)
        self._update_controls()

    @property
    def activity(self) -> AssistantActivity:
        return self._activity

    def _set_activity(self, activity: AssistantActivity) -> None:
        self._activity = activity
        self.status.setText(activity.value)
        self.activity_changed.emit(activity)

    def show_for_input(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self.prompt.setFocus()

    def _update_controls(self) -> None:
        busy = self._pending is not None
        self.prompt.setReadOnly(busy)
        self.send.setEnabled(not busy and bool(self.prompt.text().strip()))
        self.cancel.setEnabled(busy)

    def _submit(self) -> None:
        text = self.prompt.text().strip()
        if self._pending is not None or not text:
            return
        self._pending = text
        self.reply.clear()
        self._update_controls()
        self._reply_timer.start(200)
        self._set_activity(AssistantActivity.WORKING)

    def _finish(self) -> None:
        text, self._pending = self._pending, None
        if text is None:
            return
        try:
            reply = self._respond(text)
        except MockReplyError:
            self.reply.setPlainText("The mock reply could not be generated. Try sending again.")
            activity = AssistantActivity.ERROR
        else:
            self.reply.setPlainText(reply)
            self.prompt.clear()
            activity = AssistantActivity.SUCCESS
        self._update_controls()
        self._set_activity(activity)

    def _cancel(self) -> None:
        self._reply_timer.stop()
        if self._pending is not None:
            self._pending = None
            self._update_controls()
            self._set_activity(AssistantActivity.CANCELED)

    def done(self, result: int) -> None:
        self._cancel()
        super().done(result)
