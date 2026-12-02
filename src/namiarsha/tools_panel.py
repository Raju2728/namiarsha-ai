"""Trusted Qt controls for reviewing and stopping mock tool requests."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from namiarsha.consent import REVIEW_TTL_SECONDS, ToolReview
from namiarsha.tool_policy import ToolId, ToolRequest
from namiarsha.tool_workflow import AuditUnavailable, MockResult, MockToolWorkflow


class ToolsPanel(QWidget):
    def __init__(self, workflow: MockToolWorkflow) -> None:
        super().__init__()
        self._workflow = workflow
        self._review_dialog: QDialog | None = None

        self.status_button = QPushButton("Preview status", self)
        self.review_button = QPushButton("Review Calculator", self)
        self.stop_button = QPushButton("Emergency stop", self)
        self.reset_button = QPushButton("Reset stop", self)
        self.message = QLabel("Tool previews are simulations.", self)
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.audit_log = QPlainTextEdit(self)
        self.audit_log.setObjectName("toolAudit")
        self.audit_log.setReadOnly(True)
        self.audit_log.setAccessibleName("Local tool audit")
        self.audit_log.setPlaceholderText("No tool activity yet.")

        previews = QHBoxLayout()
        previews.addWidget(self.status_button)
        previews.addWidget(self.review_button)
        stop_controls = QHBoxLayout()
        stop_controls.addWidget(self.stop_button)
        stop_controls.addWidget(self.reset_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.addLayout(previews)
        layout.addLayout(stop_controls)
        layout.addWidget(self.message)
        layout.addWidget(QLabel("Local tool audit", self))
        layout.addWidget(self.audit_log)

        for button in (self.status_button, self.review_button, self.stop_button, self.reset_button):
            button.setAutoDefault(False)
        self.status_button.clicked.connect(self._preview_status)
        self.review_button.clicked.connect(self._review_calculator)
        self.stop_button.clicked.connect(self._stop)
        self.reset_button.clicked.connect(self._reset)
        self._sync_controls()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._refresh_audit()

    def cancel_review(self) -> None:
        if self._review_dialog is not None:
            self._review_dialog.reject()

    def _sync_controls(self) -> None:
        stopped = self._workflow.stopped
        self.status_button.setEnabled(not stopped)
        self.review_button.setEnabled(not stopped and self._review_dialog is None)
        self.stop_button.setEnabled(not stopped)
        self.reset_button.setEnabled(stopped)

    def _refresh_audit(self) -> None:
        self._sync_controls()
        try:
            entries = self._workflow.audit.recent()
        except AuditUnavailable:
            self.audit_log.clear()
            self._show_audit_error()
            return
        self.audit_log.setPlainText(
            "\n".join(
                f"{event.timestamp}  {event.outcome.value}  "
                f"{event.tool.value if event.tool else ''}"
                for event in entries
            )
        )

    def _show_result(self, result: MockResult | None) -> None:
        self.message.setText(result.message if result else "Request denied or expired.")

    def _show_audit_error(self) -> None:
        self.message.setText("Local audit is unavailable. The dry run could not be verified.")

    def _preview_status(self) -> None:
        try:
            self._show_result(self._workflow.preview(ToolRequest(ToolId.ASSISTANT_STATUS)))
        except AuditUnavailable:
            self._show_audit_error()
        self._refresh_audit()

    def _review_calculator(self) -> None:
        if self._review_dialog is not None:
            return
        try:
            review = self._workflow.request_review(ToolRequest(ToolId.OPEN_CALCULATOR))
        except AuditUnavailable:
            self._show_audit_error()
            return
        if review is None:
            self.message.setText("Review unavailable.")
        else:
            self._show_review(review)
        self._refresh_audit()

    def _show_review(self, review: ToolReview) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Review Calculator dry run")
        layout = QFormLayout(dialog)
        layout.addRow("Tool", QLabel(review.request.tool.value, dialog))
        layout.addRow("Arguments", QLabel("None", dialog))
        layout.addRow("Effect", QLabel("Simulation only", dialog))
        layout.addRow("Expires", QLabel(f"{REVIEW_TTL_SECONDS} seconds after opening", dialog))
        approve = QPushButton("Approve dry run", dialog)
        approve.setObjectName("approveDryRun")
        approve.setAutoDefault(False)
        deny = QPushButton("Deny", dialog)
        deny.setAutoDefault(False)
        buttons = QHBoxLayout()
        buttons.addWidget(deny)
        buttons.addWidget(approve)
        layout.addRow(buttons)
        approve.clicked.connect(dialog.accept)
        deny.clicked.connect(dialog.reject)
        expiry = QTimer(dialog)
        expiry.setSingleShot(True)
        expiry.timeout.connect(dialog.reject)
        dialog.finished.connect(expiry.stop)
        dialog.finished.connect(lambda result: self._finish_review(review, result))
        dialog.finished.connect(dialog.deleteLater)
        expiry.start(REVIEW_TTL_SECONDS * 1000)
        self._review_dialog = dialog
        dialog.show()
        deny.setFocus()

    def _finish_review(self, review: ToolReview, result: int) -> None:
        self._review_dialog = None
        try:
            if result == QDialog.DialogCode.Accepted:
                self._show_result(self._workflow.approve(review))
            else:
                self._workflow.deny(review)
                self.message.setText("Review closed without approval.")
        except AuditUnavailable:
            self._show_audit_error()
        self._refresh_audit()

    def _stop(self) -> None:
        status = "Emergency stop is active. New dry runs are blocked."
        try:
            self._workflow.stop()
        except AuditUnavailable:
            status += " Local audit is unavailable."
        self.cancel_review()
        self._refresh_audit()
        self.message.setText(status)

    def _reset(self) -> None:
        try:
            self._workflow.reset_stop()
        except AuditUnavailable:
            self._show_audit_error()
        else:
            self.message.setText("Emergency stop reset. New reviews are available.")
        self._refresh_audit()
