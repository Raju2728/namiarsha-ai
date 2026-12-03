"""Trusted desktop controls for reviewed app launches and sandbox text files."""

from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QStandardPaths, Qt, QTimer
from PySide6.QtGui import QHideEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from namiarsha.consent import REVIEW_TTL_SECONDS
from namiarsha.tool_workflow import AuditUnavailable, MockToolWorkflow
from namiarsha.windows_apps import AppTarget, WindowsApp, find_app, start_app
from namiarsha.windows_sandbox import SandboxFolder, WindowsSandbox, text_filename


@dataclass(frozen=True, slots=True)
class FileAction:
    folder: SandboxFolder
    name: str
    create: bool


class ActionsPanel(QWidget):
    def __init__(self, workflow: MockToolWorkflow) -> None:
        super().__init__()
        self._workflow = workflow
        self._review: QDialog | None = None
        self._folder: SandboxFolder | None = None
        try:
            self._sandbox: WindowsSandbox | None = WindowsSandbox()
        except OSError:
            self._sandbox = None
        local_data = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.GenericDataLocation
        )
        self._user_data = Path(local_data) if local_data else None

        self.app = QComboBox(self)
        self.app.setAccessibleName("Application")
        self.app.addItems([app.value for app in WindowsApp])
        self.launch = QPushButton("Review launch", self)
        self.folder_label = QLabel("No folder selected", self)
        self.folder_label.setTextFormat(Qt.TextFormat.PlainText)
        self.folder_label.setWordWrap(True)
        self.choose_folder = QPushButton("Choose sandbox folder…", self)
        self.filename = QLineEdit(self)
        self.filename.setMaxLength(64)
        self.filename.setPlaceholderText("example.txt")
        self.filename.setAccessibleName("Text filename")
        self.preview = QPushButton("Review text preview", self)
        self.create_file = QPushButton("Review empty file creation", self)
        self.status = QLabel("", self)
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.output = QPlainTextEdit(self)
        self.output.setReadOnly(True)
        self.output.setAccessibleName("Sandbox text preview")
        self.output.setPlaceholderText("Text preview")

        apps = QHBoxLayout()
        apps.addWidget(self.app, 1)
        apps.addWidget(self.launch)
        files = QFormLayout()
        files.addRow(self.choose_folder, self.folder_label)
        files.addRow("Text file", self.filename)
        file_buttons = QHBoxLayout()
        file_buttons.addWidget(self.preview)
        file_buttons.addWidget(self.create_file)
        layout = QVBoxLayout(self)
        layout.addLayout(apps)
        layout.addLayout(files)
        layout.addLayout(file_buttons)
        layout.addWidget(self.status)
        layout.addWidget(self.output)

        for button in (self.launch, self.choose_folder, self.preview, self.create_file):
            button.setAutoDefault(False)
        self.launch.clicked.connect(self._review_app)
        self.choose_folder.clicked.connect(self._choose_folder)
        self.preview.clicked.connect(lambda: self._review_file(create=False))
        self.create_file.clicked.connect(lambda: self._review_file(create=True))

    def _choose_folder(self) -> None:
        if self._sandbox is None:
            self.status.setText("Windows file access is unavailable.")
            return
        chosen = QFileDialog.getExistingDirectory(self, "Approve a local sandbox folder")
        if not chosen:
            return
        self._folder = None
        self.folder_label.setText("No folder selected")
        self.output.clear()
        try:
            self._folder = self._sandbox.select(Path(chosen))
        except OSError as error:
            self.status.setText(str(error))
            return
        self.folder_label.setText(str(self._folder.path))
        self.status.clear()

    def _review_app(self) -> None:
        target = find_app(WindowsApp(self.app.currentText()), self._user_data)
        if target is None:
            self.status.setText("No supported installation was found for this application.")
            return
        self._open_review(target, f"Launch {target.app.value}", target.path)

    def _review_file(self, *, create: bool) -> None:
        folder, name = self._folder, self.filename.text()
        if folder is None or not text_filename(name):
            self.status.setText("Select a local sandbox folder and enter a simple .txt filename.")
            return
        action = FileAction(folder, name, create)
        label = "Create an empty text file" if create else "Preview UTF-8 text"
        self.output.clear()
        self._open_review(action, label, folder.path / name)

    def _open_review(self, action: AppTarget | FileAction, label: str, path: Path) -> None:
        epoch = self._workflow.desktop_review_epoch()
        if epoch is None or self._review is not None:
            self.status.setText("Emergency Stop is active or an action review is already open.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Review Windows action")
        target = QLabel(str(path), dialog)
        target.setTextFormat(Qt.TextFormat.PlainText)
        target.setWordWrap(True)
        confirm, cancel = QPushButton("Confirm", dialog), QPushButton("Cancel", dialog)
        confirm.setAutoDefault(False)
        cancel.setAutoDefault(False)
        confirm.clicked.connect(dialog.accept)
        cancel.clicked.connect(dialog.reject)
        buttons = QHBoxLayout()
        buttons.addWidget(cancel)
        buttons.addWidget(confirm)
        layout = QFormLayout(dialog)
        layout.addRow("Action", QLabel(label, dialog))
        layout.addRow("Target", target)
        layout.addRow("Review expires", QLabel(f"In {REVIEW_TTL_SECONDS} seconds", dialog))
        layout.addRow(buttons)
        expiry = QTimer(dialog)
        expiry.setSingleShot(True)
        expiry.timeout.connect(dialog.reject)
        deadline = monotonic() + REVIEW_TTL_SECONDS
        dialog.finished.connect(expiry.stop)
        dialog.finished.connect(
            lambda result: self._finish(dialog, action, deadline, epoch, result)
        )
        dialog.finished.connect(dialog.deleteLater)
        self._review = dialog
        expiry.start(REVIEW_TTL_SECONDS * 1000)
        dialog.open()
        cancel.setFocus()

    def _finish(
        self,
        dialog: QDialog,
        action: AppTarget | FileAction,
        deadline: float,
        epoch: int,
        result: int,
    ) -> None:
        if self._review is not dialog:
            return
        self._review = None
        if (
            result != QDialog.DialogCode.Accepted
            or monotonic() >= deadline
            or self._workflow.stopped
        ):
            self.status.setText("Action canceled, expired, or blocked.")
            return
        try:
            with self._workflow.approved_desktop_action(epoch) as allowed:
                if not allowed:
                    self.status.setText("Emergency Stop invalidated the review. Open a new review.")
                    return
                self._execute(action)
        except AuditUnavailable:
            self.status.setText("Local audit is unavailable. The action did not run.")
        except OSError as error:
            self.status.setText(error.strerror or str(error))

    def _execute(self, action: AppTarget | FileAction) -> None:
        if isinstance(action, AppTarget):
            start_app(action, self._user_data)
            self.status.setText("Windows accepted the launch request.")
        elif self._sandbox is not None and self._folder == action.folder:
            value = self._sandbox.operate(action.folder, action.name, create=action.create)
            if action.create:
                self.status.setText(value)
            else:
                self.output.setPlainText(value)
                self.status.setText("Text loaded." if value else "The text file is empty.")

    def cancel_review(self) -> None:
        if self._review is not None:
            self._review.reject()

    def hideEvent(self, event: QHideEvent) -> None:
        self.cancel_review()
        super().hideEvent(event)
