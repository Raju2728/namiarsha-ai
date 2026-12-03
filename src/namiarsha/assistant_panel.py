"""Native chat with mock replies by default and opt-in local Ollama."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from math import ceil
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QKeyEvent, QTextOption
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from namiarsha.desktop_brand import BrandMark, brand_pixmap
from namiarsha.desktop_style import CHAT_STYLE
from namiarsha.ollama_chat import LocalProposal, LocalReply, OllamaChat
from namiarsha.tool_policy import Decision, ToolId, ToolRequest, decide
from namiarsha.tool_workflow import AuditUnavailable, MockToolWorkflow, ToolAudit

MAX_MESSAGES = 64
_MOCK_CHOICE = "Mock replies"
_STATUS_SHORTCUT = "/status"
_PROPOSE_SHORTCUT = "/propose"


class ChatRole(StrEnum):
    USER = "You"
    ASSISTANT = "Namiarsha"
    ERROR = "Reply failed"


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: ChatRole
    text: str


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


class _ChatInput(QLineEdit):
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not self.isReadOnly():
                self.returnPressed.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class AssistantPanel(QDialog):
    activity_changed = Signal(object)

    def __init__(
        self,
        respond: Callable[[str], str] = mock_reply,
        *,
        workflow: MockToolWorkflow | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Namiarsha Assistant")
        self.setWindowIcon(QIcon(brand_pixmap(64, self.devicePixelRatioF())))
        self.setObjectName("chatWindow")
        self.resize(860, 660)
        self.setMinimumSize(520, 430)
        self.setStyleSheet(CHAT_STYLE)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame(self)
        header.setObjectName("chatHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(22, 12, 22, 12)
        header_layout.setSpacing(12)
        mark = BrandMark(header, 36, 4)
        title = QLabel("Namiarsha AI", header)
        title.setObjectName("chatTitle")
        self._mode_badge = QLabel("Mock mode", header)
        self._mode_badge.setObjectName("modeBadge")
        self.model_button = QPushButton("&Model…", header)
        self.model_button.setAutoDefault(False)
        self.new_chat = QPushButton("&New chat", header)
        self.new_chat.setObjectName("newChat")
        self.new_chat.setAutoDefault(False)
        header_layout.addWidget(mark)
        header_layout.addWidget(title)
        header_layout.addStretch()
        header_layout.addWidget(self._mode_badge)
        header_layout.addWidget(self.model_button)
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

        footer = QHBoxLayout()
        footer.setContentsMargins(24, 4, 24, 19)
        composer = QFrame(self)
        composer.setObjectName("composerPanel")
        composer.setMaximumWidth(800)
        composer_layout = QVBoxLayout(composer)
        composer_layout.setContentsMargins(14, 12, 14, 10)
        composer_layout.setSpacing(9)

        self.prompt = _ChatInput(composer)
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
        self._workflow = workflow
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
        self._ollama: OllamaChat | None = None
        self._model: str | None = None
        self._listing = False
        self._model_dialog: QInputDialog | None = None
        self._reply_timer = QTimer(self)
        self._reply_timer.setSingleShot(True)
        self._reply_timer.timeout.connect(self._finish)
        self.prompt.returnPressed.connect(self._submit)
        self.prompt.textChanged.connect(self._update_controls)
        self.send.clicked.connect(self._submit)
        self.cancel.clicked.connect(self._cancel)
        self.new_chat.clicked.connect(self._clear)
        self.model_button.clicked.connect(self._list_models)
        self._update_controls()

    def _make_welcome(self, parent: QWidget) -> QWidget:
        welcome = QWidget(parent)
        layout = QVBoxLayout(welcome)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch()

        card = QFrame(welcome)
        card.setObjectName("welcomeCard")
        card.setMaximumWidth(630)
        card_layout = QHBoxLayout(card)
        card_layout.setContentsMargins(20, 15, 20, 15)
        card_layout.setSpacing(20)
        card_layout.addWidget(BrandMark(card, 104, 8), alignment=Qt.AlignmentFlag.AlignVCenter)

        intro = QVBoxLayout()
        intro.setSpacing(8)
        intro.addStretch()
        title = QLabel("How can I help?", card)
        title.setObjectName("welcomeTitle")
        hint = QLabel("Write a message or start with an idea below.", card)
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        intro.addWidget(title)
        intro.addWidget(hint)
        intro.addStretch()
        card_layout.addLayout(intro, 1)

        card_row = QHBoxLayout()
        card_row.addWidget(card)
        layout.addLayout(card_row)

        starters = QHBoxLayout()
        starters.setSpacing(8)
        starters.addStretch()
        for label, draft in (
            ("Plan my day", "Help me plan the rest of my day."),
            ("Draft a message", "Help me write a short message about "),
            ("Assistant status", _STATUS_SHORTCUT),
        ):
            button = QPushButton(label, welcome)
            button.setProperty("starter", True)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _checked=False, text=draft: self._start_draft(text))
            starters.addWidget(button)
        starters.addStretch()
        layout.addSpacing(12)
        layout.addLayout(starters)
        layout.addStretch()
        return welcome

    def _start_draft(self, text: str) -> None:
        if not self.prompt.isReadOnly() and not self.prompt.text():
            self.prompt.setText(text)
        self.prompt.setFocus()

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

    @property
    def activity_text(self) -> str:
        return self.status.text()

    def _set_activity(self, activity: AssistantActivity, message: str | None = None) -> None:
        self._activity = activity
        local_text = {
            AssistantActivity.READY: "Ready for local replies",
            AssistantActivity.WORKING: "Waiting for local Ollama…",
            AssistantActivity.SUCCESS: "Local reply ready",
            AssistantActivity.ERROR: "Local reply failed",
        }
        self.status.setText(
            message or (local_text.get(activity, activity.value) if self._model else activity.value)
        )
        self.activity_changed.emit(activity)

    def _list_models(self) -> None:
        if self._pending is not None or self._listing or self._model_dialog is not None:
            return
        if self._ollama is None:
            self._ollama = OllamaChat(self)
            self._ollama.models_found.connect(self._show_model_picker)
            self._ollama.reply_received.connect(self._complete_local_reply)
            self._ollama.proposal_received.connect(self._complete_proposal)
            self._ollama.failed.connect(self._local_error)
        self._listing = True
        self._update_controls()
        self.status.setText("Looking for installed local models…")
        self._ollama.list_models()

    def _show_model_picker(self, models: tuple[str, ...]) -> None:
        self._listing = False
        dialog = QInputDialog(self)
        dialog.setWindowTitle("Choose chat model")
        dialog.setLabelText("Choose an installed local model or mock replies.")
        dialog.setComboBoxEditable(False)
        dialog.setComboBoxItems([_MOCK_CHOICE, *models])
        initial = self._model if self._model is not None and self._model in models else _MOCK_CHOICE
        dialog.setTextValue(initial)

        def close_picker(result: int) -> None:
            value = dialog.textValue()
            if result == QDialog.DialogCode.Accepted and (value == _MOCK_CHOICE or value in models):
                self._model = None if value == _MOCK_CHOICE else value
                self._mode_badge.setText("Local Ollama" if self._model else "Mock mode")
                self.model_button.setToolTip(self._model or _MOCK_CHOICE)
            self._model_dialog = None
            self._update_controls()
            self._set_activity(AssistantActivity.READY)
            self.prompt.setFocus()
            dialog.deleteLater()

        dialog.finished.connect(close_picker)
        self._model_dialog = dialog
        self._update_controls()
        dialog.open()

    def _local_error(self, message: str) -> None:
        if self._listing:
            self._listing = False
            if self._model is not None:
                self._show_model_picker(())
            else:
                self._update_controls()
            self.status.setText(message)
        elif self._pending is not None:
            self._complete_reply(message, ChatRole.ERROR)

    def show_for_input(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self.prompt.setFocus()

    def _update_controls(self) -> None:
        busy = self._pending is not None or self._listing
        self.prompt.setReadOnly(busy)
        self.send.setEnabled(
            not busy and self._model_dialog is None and bool(self.prompt.text().strip())
        )
        self.model_button.setEnabled(not busy and self._model_dialog is None)
        self.cancel.setEnabled(busy)
        self.cancel.setVisible(busy)

    def _submit(self) -> None:
        text = self.prompt.text().strip()
        if self._pending is not None or self._listing or self._model_dialog is not None or not text:
            return
        self._pending = text
        self._append_message(ChatRole.USER, text)
        self._update_controls()
        if text == _STATUS_SHORTCUT:
            self._preview_status()
            return
        command, _, request = text.partition(" ")
        if command == _PROPOSE_SHORTCUT:
            self._submit_proposal(request.strip())
            return
        self._set_activity(AssistantActivity.WORKING)
        if self._model is not None and self._ollama is not None:
            self._ollama.send(self._model, text)
        else:
            self._reply_timer.start(200)

    def _preview_status(self) -> None:
        if self._workflow is None:
            self._complete_reply("The local tool workflow is unavailable.", ChatRole.ERROR)
            return
        try:
            result = self._workflow.preview(ToolRequest(ToolId.ASSISTANT_STATUS))
        except AuditUnavailable:
            self._complete_reply("The local audit is unavailable.", ChatRole.ERROR)
            return
        if result is None:
            self._complete_reply("The tool policy denied the status preview.", ChatRole.ERROR)
            return
        self._complete_reply(result.message, status="Status preview · 0 model tokens")

    def _submit_proposal(self, request: str) -> None:
        if not request:
            self._complete_reply("Enter a request after /propose.", ChatRole.ERROR)
        elif self._workflow is None or self._workflow.stopped:
            self._complete_reply("Tool proposals are unavailable or stopped.", ChatRole.ERROR)
        elif self._model is None or self._ollama is None:
            self._complete_reply("Choose a local model before using /propose.", ChatRole.ERROR)
        else:
            self._set_activity(AssistantActivity.WORKING, "Checking local proposal…")
            self._ollama.send(self._model, request, proposal=True)

    def _complete_proposal(self, proposal: LocalProposal) -> None:
        if self._pending is None:
            return
        request = proposal.request
        if self._workflow is None or self._workflow.stopped:
            self._complete_reply("Tool proposals are unavailable or stopped.", ChatRole.ERROR)
            return
        if request is None:
            message = "No supported action matches this request."
        else:
            decision = decide(request)
            if decision is Decision.DENIED:
                self._complete_reply("The tool policy denied the proposal.", ChatRole.ERROR)
                return
            message = f"Proposed {request.tool.value} · {decision.value}. Preview only."
        self._complete_reply(
            message, status=_usage(proposal.prompt_tokens, proposal.generated_tokens)
        )

    def _finish(self) -> None:
        text = self._pending
        if text is None:
            return
        try:
            reply = self._respond(text)
        except MockReplyError:
            self._complete_reply(
                "The mock reply could not be generated. Try again.", ChatRole.ERROR
            )
        else:
            self._complete_reply(reply)

    def _complete_local_reply(self, reply: LocalReply) -> None:
        self._complete_reply(reply.text, status=_usage(reply.prompt_tokens, reply.generated_tokens))

    def _complete_reply(
        self, reply: str, role: ChatRole = ChatRole.ASSISTANT, *, status: str | None = None
    ) -> None:
        if self._pending is None:
            return
        self._pending = None
        self._append_message(role, reply)
        if role is ChatRole.ASSISTANT:
            self.prompt.clear()
        while len(self._entries) > MAX_MESSAGES:
            self._remove_message(0)
        self._update_controls()
        self._set_activity(
            AssistantActivity.SUCCESS if role is ChatRole.ASSISTANT else AssistantActivity.ERROR,
            status,
        )

    def _cancel(self) -> None:
        self._reply_timer.stop()
        if self._ollama is not None:
            self._ollama.cancel()
        if self._listing:
            self._listing = False
            self._update_controls()
            self._set_activity(AssistantActivity.CANCELED)
        if self._pending is not None:
            self._pending = None
            self._remove_message(-1)
            self._update_controls()
            self._set_activity(AssistantActivity.CANCELED)
            self.prompt.setFocus()

    def done(self, result: int) -> None:
        self._cancel()
        if self._model_dialog is not None:
            self._model_dialog.reject()
        super().done(result)


def _usage(prompt_tokens: int | None, generated_tokens: int | None) -> str:
    prompt = prompt_tokens if prompt_tokens is not None else "unavailable"
    generated = generated_tokens if generated_tokens is not None else "unavailable"
    return f"Tokens · Prompt {prompt} · Generated {generated}"


def desktop_tool_workflow() -> MockToolWorkflow | None:
    local_data = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppLocalDataLocation
    )
    if not local_data:
        return None
    return MockToolWorkflow(ToolAudit(Path(local_data) / "tool-audit.sqlite3"))


def run_chat() -> int:
    app = QApplication(["Namiarsha Chat"])
    panel = AssistantPanel(workflow=desktop_tool_workflow())
    panel.show_for_input()
    return app.exec()
