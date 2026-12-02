"""A local, mock-only text entry point for the mini assistant."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from math import ceil

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPainter, QPixmap, QTextOption
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from namiarsha.desktop_style import CHAT_STYLE
from namiarsha.pet.paint import draw_robot

MAX_MESSAGES = 64


class ChatRole(StrEnum):
    USER = "You"
    ASSISTANT = "Namiarsha"
    ERROR = "Reply failed"


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: ChatRole
    text: str


def _robot_pixmap(side: int) -> QPixmap:
    pixmap = QPixmap(side, side)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as painter:
        draw_robot(painter, QRectF(pixmap.rect()))
    return pixmap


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
        self.setWindowIcon(QIcon(_robot_pixmap(48)))
        self.setObjectName("chatWindow")
        self.resize(790, 610)
        self.setMinimumSize(520, 430)
        self.setStyleSheet(CHAT_STYLE)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame(self)
        header.setObjectName("chatHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 14, 24, 14)
        header_layout.setSpacing(12)
        mark = QFrame(header)
        mark.setObjectName("brandMark")
        mark_layout = QVBoxLayout(mark)
        mark_layout.setContentsMargins(4, 4, 4, 4)
        avatar = QLabel(mark)
        avatar.setPixmap(_robot_pixmap(32))
        mark_layout.addWidget(avatar)
        title = QLabel("Namiarsha", header)
        title.setObjectName("chatTitle")
        badge = QLabel("MOCK MODE", header)
        badge.setObjectName("modeBadge")
        self.new_chat = QPushButton("&New chat", header)
        self.new_chat.setAutoDefault(False)
        for widget in (mark, title, badge):
            header_layout.addWidget(widget)
        header_layout.addStretch()
        header_layout.addWidget(self.new_chat)
        root.addWidget(header)

        self.transcript = QScrollArea(self)
        self.transcript.setObjectName("transcript")
        self.transcript.setAccessibleName("Conversation")
        self.transcript.setWidgetResizable(True)
        self.transcript.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        conversation = QWidget()
        conversation.setObjectName("conversation")
        self._feed = QVBoxLayout(conversation)
        self._feed.setContentsMargins(28, 18, 28, 18)
        self._feed.setSpacing(15)
        self._welcome = self._make_welcome(conversation)
        self._feed.addWidget(self._welcome, 1)
        self._feed.addStretch()
        self.transcript.setWidget(conversation)
        scrollbar = self.transcript.verticalScrollBar()
        scrollbar.rangeChanged.connect(lambda _minimum, maximum: scrollbar.setValue(maximum))
        root.addWidget(self.transcript, 1)

        footer = QVBoxLayout()
        footer.setContentsMargins(24, 4, 24, 18)
        composer = QFrame(self)
        composer.setObjectName("composerPanel")
        composer_layout = QVBoxLayout(composer)
        composer_layout.setContentsMargins(12, 11, 12, 9)
        composer_layout.setSpacing(7)

        self.prompt = QLineEdit(composer)
        self.prompt.setObjectName("chatInput")
        self.prompt.setMaxLength(512)
        self.prompt.setAccessibleName("Message")
        self.prompt.setPlaceholderText("Message Namiarsha…")
        self.send = QPushButton("&Send", composer)
        self.send.setObjectName("sendButton")
        self.cancel = QPushButton("&Cancel", composer)
        self.send.setAutoDefault(False)
        self.cancel.setAutoDefault(False)
        self._respond = respond
        self._activity = AssistantActivity.READY
        self.status = QLabel(self._activity.value, composer)
        self.status.setObjectName("muted")

        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.addWidget(self.prompt, 1)
        controls.addWidget(self.cancel)
        controls.addWidget(self.send)
        composer_layout.addLayout(controls)
        composer_layout.addWidget(self.status)
        footer.addWidget(composer)
        root.addLayout(footer)

        self._entries: list[tuple[ChatMessage, QWidget]] = []
        self._pending: str | None = None
        self._reply_timer = QTimer(self)
        self._reply_timer.setSingleShot(True)
        self._reply_timer.timeout.connect(self._finish)
        self.prompt.returnPressed.connect(self._submit)
        self.prompt.textChanged.connect(self._update_controls)
        self.send.clicked.connect(self._submit)
        self.cancel.clicked.connect(self._cancel)
        self.new_chat.clicked.connect(self._clear)
        self._update_controls()

    @staticmethod
    def _make_welcome(parent: QWidget) -> QWidget:
        welcome = QWidget(parent)
        layout = QVBoxLayout(welcome)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)
        robot = QLabel(welcome)
        robot.setPixmap(_robot_pixmap(84))
        title = QLabel("Start a conversation", welcome)
        title.setObjectName("welcomeTitle")
        hint = QLabel("Type a message below and press Enter.", welcome)
        hint.setObjectName("muted")
        for widget in (robot, title, hint):
            widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(widget, alignment=Qt.AlignmentFlag.AlignHCenter)
        return welcome

    @property
    def messages(self) -> tuple[ChatMessage, ...]:
        return tuple(message for message, _ in self._entries)

    def _append_message(self, role: ChatRole, text: str) -> None:
        row = QWidget(self.transcript.widget())
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        content = QWidget(row)
        content.setMaximumWidth(470)
        content.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(5)
        author = QLabel(role.value, content)
        author.setObjectName("messageRole")
        if role is ChatRole.USER:
            author.setAlignment(Qt.AlignmentFlag.AlignRight)
        content_layout.addWidget(author)
        bubble = QFrame(content)
        bubble.setObjectName(
            {
                ChatRole.USER: "userBubble",
                ChatRole.ASSISTANT: "assistantBubble",
                ChatRole.ERROR: "errorBubble",
            }[role]
        )
        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(13, 10, 13, 10)
        body = QTextEdit(bubble)
        body.setObjectName("messageText")
        body.setReadOnly(True)
        body.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        body.setFrameShape(QFrame.Shape.NoFrame)
        body.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        body.document().setDocumentMargin(0)
        body.ensurePolished()
        width = max(
            (body.fontMetrics().horizontalAdvance(line) for line in text.splitlines()), default=0
        )
        body_width = max(32, min(420, width + 4))
        body.setFixedWidth(body_width)
        body.setPlainText(text)
        body.document().setTextWidth(body_width)
        body.setFixedHeight(ceil(body.document().size().height()) + 2)
        bubble_layout.addWidget(body)
        content_layout.addWidget(bubble)
        if role is ChatRole.USER:
            row_layout.addStretch(1)
        row_layout.addWidget(content)
        if role is not ChatRole.USER:
            row_layout.addStretch(1)
        self._welcome.hide()
        self._feed.insertWidget(self._feed.count() - 1, row)
        self._entries.append((ChatMessage(role, text), row))
        scrollbar = self.transcript.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _remove_message(self, index: int) -> None:
        _, row = self._entries.pop(index)
        self._feed.removeWidget(row)
        row.hide()
        row.deleteLater()
        self._welcome.setVisible(not self._entries)

    def _clear(self) -> None:
        self._cancel()
        while self._entries:
            self._remove_message(-1)
        self.prompt.clear()
        self._set_activity(AssistantActivity.READY)
        self.prompt.setFocus()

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
        self.cancel.setVisible(busy)

    def _submit(self) -> None:
        text = self.prompt.text().strip()
        if self._pending is not None or not text:
            return
        self._pending = text
        self._append_message(ChatRole.USER, text)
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
            self._append_message(
                ChatRole.ERROR, "The mock reply could not be generated. Try again."
            )
            activity = AssistantActivity.ERROR
        else:
            self._append_message(ChatRole.ASSISTANT, reply)
            self.prompt.clear()
            activity = AssistantActivity.SUCCESS
        while len(self._entries) > MAX_MESSAGES:
            self._remove_message(0)
        self._update_controls()
        self._set_activity(activity)

    def _cancel(self) -> None:
        self._reply_timer.stop()
        if self._pending is not None:
            self._pending = None
            self._remove_message(-1)
            self._update_controls()
            self._set_activity(AssistantActivity.CANCELED)
            self.prompt.setFocus()

    def done(self, result: int) -> None:
        self._cancel()
        super().done(result)


def run_chat() -> int:
    app = QApplication(["Namiarsha Chat"])
    panel = AssistantPanel()
    panel.show_for_input()
    return app.exec()
