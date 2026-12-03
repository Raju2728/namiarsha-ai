import ctypes
import os
import socket
from collections.abc import Callable, Iterator
from pathlib import Path
from threading import Event

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QInputDialog,
    QLabel,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QTextEdit,
)
from pytestqt.qtbot import QtBot

from namiarsha import actions_panel, assistant_panel, desktop_brand, metrics_panel
from namiarsha.assistant_panel import (
    AssistantActivity,
    AssistantPanel,
    ChatMessage,
    ChatRole,
    MockReplyError,
)
from namiarsha.control_center import ControlCenter
from namiarsha.desktop_brand import BrandMark, brand_pixmap
from namiarsha.diagnostics_panel import DiagnosticsPanel
from namiarsha.network_evidence import NetworkEvidence
from namiarsha.ollama_chat import OllamaChat
from namiarsha.ollama_client import OllamaUnavailable
from namiarsha.pet.paint import AMBER, CYAN, RED, SIZE, draw_robot
from namiarsha.pet.state import PetState
from namiarsha.pet.window import (
    PetOverlay,
    configure_controls,
    connect_pet_feedback,
    fit_to_work_area,
)
from namiarsha.system_events import Coverage, EventEvidence
from namiarsha.system_metrics import CpuTimes, PhysicalMemory
from namiarsha.tool_policy import ToolId, ToolRequest
from namiarsha.tool_workflow import AuditOutcome, MockToolWorkflow, ToolAudit
from namiarsha.windows_apps import AppTarget, WindowsApp
from namiarsha.windows_shortcut import ASSISTANT_SHORTCUT, WindowsAssistantShortcut


@pytest.fixture(scope="session")
def qapp_args() -> list[str]:
    platform = os.environ.get("NAMIARSHA_QT_PLATFORM", "offscreen")
    return ["test-pet", "-platform", platform]


@pytest.fixture(scope="module")
def app(qapp: QApplication) -> QApplication:
    qapp.setQuitOnLastWindowClosed(False)
    return qapp


@pytest.fixture
def settings(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "pet.ini"), QSettings.Format.IniFormat)


@pytest.fixture
def pet(app: QApplication, settings: QSettings) -> Iterator[PetOverlay]:
    overlay = PetOverlay(settings)
    overlay.set_requested_visible(True)
    app.processEvents()
    yield overlay
    overlay.close()
    overlay.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_state_updates_accessible_status_and_active_animation_finishes(pet: PetOverlay) -> None:
    changes: list[str] = []
    pet.status_changed.connect(changes.append)
    assert pet.animation_scheduled
    pet.set_pet_state(PetState.WORKING)
    assert pet.animation_scheduled
    assert changes == ["Working"]
    assert pet.accessibleDescription() == "Working"
    QTest.qWait(950)
    assert not pet.animation_scheduled
    pet.set_pet_state(PetState.IDLE)
    assert pet.animation_scheduled


def test_hidden_sleeping_gaming_and_reduced_motion_stop_timers(pet: PetOverlay) -> None:
    assert len(pet.findChildren(QTimer)) == 2
    pet.set_requested_visible(False)
    assert not pet.isVisible() and not pet.animation_scheduled
    pet.set_pet_state(PetState.THINKING)
    assert not pet.animation_scheduled
    pet.set_requested_visible(True)
    assert pet.animation_scheduled
    pet.set_pet_state(PetState.SLEEPING)
    assert not pet.animation_scheduled
    pet.set_pet_state(PetState.IDLE)
    assert pet.animation_scheduled
    pet.set_focus_mode(True)
    assert pet.isVisible() and not pet.animation_scheduled
    pet.set_focus_mode(False)
    pet.set_reduced_motion(True)
    assert pet.isVisible() and not pet.animation_scheduled
    pet.set_reduced_motion(False)
    pet.set_gaming_mode(True, restore_from_tray=True)
    assert not pet.isVisible() and not pet.animation_scheduled
    pet.set_gaming_mode(False, restore_from_tray=True)
    assert pet.isVisible() and pet.animation_scheduled
    pet.set_gaming_mode(True, restore_from_tray=False)
    assert pet.isVisible() and not pet.animation_scheduled
    assert len(pet.findChildren(QTimer)) == 2


def test_gaming_mode_does_not_unhide_manually_hidden_pet(pet: PetOverlay) -> None:
    pet.set_requested_visible(False)
    pet.set_gaming_mode(True, restore_from_tray=True)
    pet.set_gaming_mode(False, restore_from_tray=True)
    assert not pet.isVisible() and not pet.animation_scheduled


def test_minimizing_pauses_motion_until_restored(app: QApplication, pet: PetOverlay) -> None:
    pet.showMinimized()
    app.processEvents()
    assert pet.isMinimized() and not pet.animation_scheduled
    pet.showNormal()
    app.processEvents()
    assert pet.isVisible() and pet.animation_scheduled


def test_focus_and_transparency_window_hints(pet: PetOverlay) -> None:
    assert pet.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert pet.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    assert pet.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert pet.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert pet.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)


def test_clamp_respects_available_geometry_and_negative_monitor_coordinates() -> None:
    work_area = QRect(-1600, 0, 1600, 860)
    assert fit_to_work_area(QPoint(-1800, 900), work_area, QSize(144, 144)) == QPoint(-1600, 716)
    assert fit_to_work_area(QPoint(100, -10), work_area, QSize(88, 88)) == QPoint(-88, 0)
    assert fit_to_work_area(QPoint(-900, 200), work_area, QSize(112, 112)) == QPoint(-900, 200)


def test_drag_clamps_and_saves_the_position(pet: PetOverlay, settings: QSettings) -> None:
    clicks: list[bool] = []
    pet.clicked.connect(lambda: clicks.append(True))
    area = pet.screen().availableGeometry()
    pet.move(area.topLeft() + QPoint(20, 20))
    anchor = QPointF(20, 20)
    origin = QPointF(pet.pos()) + anchor
    target = QPointF(area.bottomRight())
    left = Qt.MouseButton.LeftButton
    none = Qt.MouseButton.NoButton
    mods = Qt.KeyboardModifier.NoModifier
    QApplication.sendEvent(
        pet, QMouseEvent(QEvent.Type.MouseButtonPress, anchor, origin, left, left, mods)
    )
    QApplication.sendEvent(
        pet, QMouseEvent(QEvent.Type.MouseMove, anchor, target, none, left, mods)
    )
    QApplication.sendEvent(
        pet, QMouseEvent(QEvent.Type.MouseButtonRelease, anchor, target, left, none, mods)
    )
    assert pet.pos() == fit_to_work_area(target.toPoint() - anchor.toPoint(), area, pet.size())
    assert settings.value("pet/position") == pet.pos()
    assert not clicks


def test_restores_size_and_reduced_motion_and_recovers_offscreen_position(
    app: QApplication, settings: QSettings
) -> None:
    first = PetOverlay(settings)
    first.set_size(144)
    first.set_reduced_motion(True)
    first.close()
    settings.setValue("pet/position", QPoint(-99999, -99999))
    settings.sync()
    restarted = PetOverlay(QSettings(settings.fileName(), QSettings.Format.IniFormat))
    restarted.set_requested_visible(True)
    app.processEvents()
    assert restarted.size() == QSize(144, 144)
    assert restarted.presentation.reduced_motion and not restarted.animation_scheduled
    assert restarted.screen().availableGeometry().contains(restarted.geometry())
    restarted.close()


@pytest.mark.parametrize(
    "state,color",
    [
        (PetState.IDLE, CYAN),
        (PetState.WARNING, AMBER),
        (PetState.ERROR, RED),
    ],
)
def test_renderer_preserves_transparency_and_uses_state_colors(
    state: PetState, color: QColor
) -> None:
    image = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        draw_robot(painter, QRectF(image.rect()), state)
    assert image.pixelColor(0, 0).alpha() == 0
    assert image.pixelColor(56, 8) == CYAN
    assert image.pixelColor(56, 90) == color


def test_no_tray_fallback_keeps_controls_reachable(
    app: QApplication, pet: PetOverlay, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    assert configure_controls(pet, app) is None
    menu = pet.findChild(QMenu)
    assert menu is not None
    actions = {action.text().replace("&", ""): action for action in menu.actions()}
    assert "Hide pet" not in actions and "Show pet" not in actions
    actions["Gaming mode"].trigger()
    assert pet.isVisible() and not pet.animation_scheduled


def test_idle_animation_never_needs_a_network_connection(
    pet: PetOverlay, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbid_connection(*args: object, **kwargs: object) -> None:
        pytest.fail("The desktop pet attempted a network connection.")

    monkeypatch.setattr(socket.socket, "connect", forbid_connection)
    delay = next(timer for timer in pet.findChildren(QTimer) if timer.isSingleShot())
    delay.start(1)
    QTest.qWait(900)
    assert delay.isActive()  # The blink ended and returned to the idle delay.


@pytest.fixture
def assistant(app: QApplication) -> Iterator[AssistantPanel]:
    panel = AssistantPanel()
    panel.show_for_input()
    app.processEvents()
    yield panel
    panel.close()
    panel.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_deliberate_click_opens_the_assistant(
    app: QApplication, pet: PetOverlay, assistant: AssistantPanel
) -> None:
    assistant.close()
    configure_controls(pet, app, assistant.show_for_input)
    previous_position = pet.pos()
    QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert assistant.isVisible()
    assert assistant.focusWidget() is assistant.prompt
    assert not pet.isActiveWindow()
    assert pet.pos() == previous_position


def test_gaming_mode_blocks_the_assistant_entry_point(
    app: QApplication, pet: PetOverlay, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    opened: list[bool] = []
    configure_controls(pet, app, lambda: opened.append(True))
    menu = pet.findChild(QMenu)
    assert menu is not None
    action = menu.actions()[0]
    action.trigger()
    assert opened == [True]
    pet.set_gaming_mode(True, restore_from_tray=False)
    menu.aboutToShow.emit()
    assert not action.isEnabled()
    QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
    assert opened == [True]


def test_assistant_submits_by_keyboard_and_shows_plain_text(assistant: AssistantPanel) -> None:
    assistant.prompt.setText("  ")
    assert not assistant.send.isEnabled()
    assistant.prompt.setText("  <b>hello</b>  ")
    QTest.keyClick(assistant.prompt, Qt.Key.Key_Return)
    assert assistant.cancel.isEnabled() and assistant.prompt.isReadOnly()
    assert not assistant.send.isEnabled()
    QTest.qWait(350)
    assert assistant.messages == (
        ChatMessage(ChatRole.USER, "<b>hello</b>"),
        ChatMessage(ChatRole.ASSISTANT, "Mock received: <b>hello</b>"),
    )
    assert assistant.prompt.text() == "" and not assistant.cancel.isEnabled()


def test_cancel_and_close_stop_pending_reply(assistant: AssistantPanel) -> None:
    (timer,) = assistant.findChildren(QTimer)
    assert timer.isSingleShot() and not timer.isActive()
    assistant.prompt.setText("keep the draft")
    assistant.send.click()
    assert timer.isActive()
    assistant.cancel.click()
    assert not timer.isActive()
    assert assistant.prompt.text() == "keep the draft" and assistant.send.isEnabled()
    assert assistant.status.text() == "Canceled"
    assistant.send.click()
    QTest.keyClick(assistant.prompt, Qt.Key.Key_Escape)
    assert not assistant.isVisible()
    assert not timer.isActive()
    QTest.qWait(350)
    assistant.show_for_input()
    assert not assistant.messages
    assert assistant.prompt.text() == "keep the draft"
    assert assistant.send.isEnabled() and not assistant.cancel.isEnabled()


def test_chat_keeps_recent_turns_and_new_chat_cancels_pending_reply(
    assistant: AssistantPanel, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(assistant_panel, "MAX_MESSAGES", 4)
    for text in ("first", "second", "third"):
        assistant.prompt.setText(text)
        with qtbot.waitSignal(
            assistant.activity_changed,
            timeout=2000,
            check_params_cb=lambda activity: activity is AssistantActivity.SUCCESS,
        ):
            assistant.send.click()

    assert [message.text for message in assistant.messages] == [
        "second",
        "Mock received: second",
        "third",
        "Mock received: third",
    ]
    assistant.prompt.setText("pending")
    assistant.send.click()
    assert assistant.cancel.isVisible()
    assistant.new_chat.click()
    QTest.qWait(300)
    assert not assistant.messages and assistant.prompt.text() == ""
    assert assistant.activity is AssistantActivity.READY
    assert assistant.focusWidget() is assistant.prompt


def test_starter_fills_only_an_empty_draft(assistant: AssistantPanel) -> None:
    buttons = assistant.findChildren(QPushButton)
    starters = [button for button in buttons if button.property("starter")]
    assert len(starters) == 3
    starters[0].click()
    draft = assistant.prompt.text()
    assert draft == "Help me plan the rest of my day."
    assert assistant.focusWidget() is assistant.prompt and not assistant.messages
    starters[1].click()
    assert assistant.prompt.text() == draft and not assistant.messages


def test_status_shortcut_obeys_stop_and_skips_selected_model(
    pet: PetOverlay,
    qtbot: QtBot,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[str] = []

    def queue(
        transport: OllamaChat,
        path: str,
        payload: dict[str, object] | None,
        deadline_ms: int,
        received: Callable[[dict[str, object]], None],
    ) -> None:
        requests.append(path)
        if len(requests) == 1:
            received({"models": [{"name": "local:1b", "size": 100}]})

    monkeypatch.setattr(OllamaChat, "_request", queue)
    workflow = MockToolWorkflow(ToolAudit(tmp_path / "tool-audit.sqlite3"))
    panel = AssistantPanel(workflow=workflow)
    center = ControlCenter(pet, panel, workflow)
    qtbot.addWidget(panel)
    qtbot.addWidget(center)
    panel.show_for_input()
    panel.model_button.click()
    dialog = panel.findChild(QInputDialog)
    assert dialog is not None
    dialog.setTextValue("local:1b")
    dialog.accept()
    assert panel.activity_text == "Ready for local replies"

    starter = next(
        button for button in panel.findChildren(QPushButton) if button.text() == "Assistant status"
    )
    starter.click()
    assert panel.prompt.text() == "/status" and not panel.messages
    QTest.keyClick(panel.prompt, Qt.Key.Key_Return)
    assert panel.activity_text == "Status preview · 0 model tokens"
    assert panel.messages[-1] == ChatMessage(ChatRole.ASSISTANT, "Mock assistant status: ready.")
    assert not panel.cancel.isEnabled() and panel.focusWidget() is panel.prompt
    assert requests == ["/tags"]

    assert center.tools is not None
    center.show_center()
    center.tabs.setCurrentWidget(center.tools)
    assert "assistant.status" in center.tools.audit_log.toPlainText()
    center.tools.stop_button.click()
    panel.show_for_input()
    panel.prompt.setText("  /status  ")
    QTest.keyClick(panel.prompt, Qt.Key.Key_Return)
    assert panel.messages[-1].role is ChatRole.ERROR
    assert "denied" in panel.messages[-1].text
    assert panel.prompt.text() == "  /status  " and requests == ["/tags"]
    assert [(entry.outcome, entry.tool) for entry in workflow.audit.recent()] == [
        (AuditOutcome.DENIED, None),
        (AuditOutcome.STOPPED, None),
        (AuditOutcome.SIMULATED, ToolId.ASSISTANT_STATUS),
    ]

    panel.prompt.setText("/status please")
    panel.send.click()
    assert requests == ["/tags", "/tags"]
    panel.cancel.click()


def test_status_shortcut_fails_closed_without_audit(
    app: QApplication, qtbot: QtBot, tmp_path: Path
) -> None:
    unusable = tmp_path / "not-a-directory"
    unusable.write_text("test", encoding="utf-8")
    workflow = MockToolWorkflow(ToolAudit(unusable / "tool-audit.sqlite3"))
    for backend, error in (
        (None, "The local tool workflow is unavailable."),
        (workflow, "The local audit is unavailable."),
    ):
        panel = AssistantPanel(workflow=backend)
        qtbot.addWidget(panel)
        panel.show_for_input()
        panel.prompt.setText("/status")
        panel.send.click()
        assert panel.messages[-1] == ChatMessage(ChatRole.ERROR, error)
        assert panel.prompt.text() == "/status" and not panel.cancel.isEnabled()


def test_proposal_previews_only_and_rechecks_stop(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests: list[tuple[str, dict[str, object] | None, Callable[[dict[str, object]], None]]] = []
    simulated: list[ToolRequest] = []

    def queue(
        transport: OllamaChat,
        path: str,
        payload: dict[str, object] | None,
        deadline_ms: int,
        received: Callable[[dict[str, object]], None],
    ) -> None:
        requests.append((path, payload, received))

    def adapter(request: ToolRequest) -> None:
        simulated.append(request)

    monkeypatch.setattr(OllamaChat, "_request", queue)
    workflow = MockToolWorkflow(ToolAudit(tmp_path / "audit.sqlite3"), adapter=adapter)
    panel = AssistantPanel(workflow=workflow)
    qtbot.addWidget(panel)
    panel.show_for_input()
    panel.prompt.setText("/propose Open Calculator")
    panel.send.click()
    assert "Choose a local model" in panel.messages[-1].text and not requests

    panel.model_button.click()
    tag, _, receive = requests.pop()
    assert tag == "/tags"
    inventory: dict[str, object] = {"models": [{"name": "local:1b", "size": 100}]}
    receive(inventory)
    dialog = panel.findChild(QInputDialog)
    assert dialog is not None
    dialog.setTextValue("local:1b")
    dialog.accept()

    def reach_chat() -> tuple[dict[str, object], Callable[[dict[str, object]], None]]:
        panel.send.click()
        tag, _, respond = requests.pop()
        assert tag == "/tags"
        respond(inventory)
        show, _, respond = requests.pop()
        assert show == "/show"
        respond({})
        chat, payload, respond = requests.pop()
        assert chat == "/chat" and payload is not None
        return payload, respond

    payload, receive = reach_chat()
    assert "tools" not in payload and "format" in payload
    result: dict[str, object] = {
        "model": "local:1b",
        "done": True,
        "message": {
            "role": "assistant",
            "content": '{"tool":"app.open_calculator","arguments":{}}',
        },
    }
    receive(result)
    assert panel.messages[-1].text == (
        "Proposed app.open_calculator · consent required. Preview only."
    )
    assert not simulated and not workflow.audit.recent()

    panel.prompt.setText("Quote /propose Open Calculator")
    payload, _ = reach_chat()
    assert "format" not in payload
    panel.cancel.click()

    panel.prompt.setText("/propose Open Calculator")
    _, receive = reach_chat()
    panel.cancel.click()
    before = panel.messages
    receive(result)
    assert panel.messages == before and not simulated

    _, receive = reach_chat()
    workflow.stop()
    receive(result)
    assert panel.messages[-1].role is ChatRole.ERROR
    assert panel.prompt.text() == "/propose Open Calculator" and not simulated
    assert [entry.outcome for entry in workflow.audit.recent()] == [AuditOutcome.STOPPED]


def test_brand_loads_artwork_and_falls_back(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    logo = tmp_path / "logo.png"
    artwork = QImage(64, 64, QImage.Format.Format_RGB32)
    artwork.fill(QColor("#f01780"))
    assert artwork.save(str(logo))

    brand_pixmap.cache_clear()
    try:
        monkeypatch.setattr(desktop_brand, "_LOGO_PATH", logo)
        scaled = brand_pixmap(32, 1.5)
        assert scaled.deviceIndependentSize().width() == 32
        assert scaled.toImage().pixelColor(0, 0).name() == "#f01780"
        monkeypatch.setattr(desktop_brand, "_LOGO_PATH", tmp_path / "missing.png")
        fallback = brand_pixmap(40, 1.0)
        assert not fallback.isNull()
        assert fallback.toImage().pixelColor(0, 0).alpha() == 0
    finally:
        brand_pixmap.cache_clear()


def test_long_message_fits_narrow_chat(assistant: AssistantPanel, qtbot: QtBot) -> None:
    assistant.resize(520, 430)
    text = "X" * 512
    assistant.prompt.setText(text)
    with qtbot.waitSignal(
        assistant.activity_changed,
        timeout=2000,
        check_params_cb=lambda activity: activity is AssistantActivity.SUCCESS,
    ):
        assistant.send.click()

    assert assistant.messages[0].text == text
    bubbles = assistant.transcript.findChildren(QTextEdit, "messageText")
    assert len(bubbles) == 2 and bubbles[0].toPlainText() == text
    for bubble in bubbles:
        assert bubble.width() < assistant.transcript.viewport().width()
        assert bubble.height() > bubble.fontMetrics().height() * 2


def test_local_chat_checks_selected_tag_and_keeps_mock_as_default(
    assistant: AssistantPanel, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests: list[tuple[str, dict[str, object] | None, Callable[[dict[str, object]], None]]] = []

    def queue(
        self: OllamaChat,
        path: str,
        payload: dict[str, object] | None,
        deadline_ms: int,
        received: Callable[[dict[str, object]], None],
    ) -> None:
        requests.append((path, payload, received))

    monkeypatch.setattr(OllamaChat, "_request", queue)
    assert not requests and assistant.activity_text == "Ready in mock mode"
    assistant.model_button.click()
    path, _, respond = requests.pop()
    assert path == "/tags"
    inventory: dict[str, object] = {"models": [{"name": "local:1b", "size": 100}]}
    respond(inventory)
    dialog = assistant.findChild(QInputDialog)
    assert dialog is not None and dialog.textValue() == "Mock replies"
    dialog.setTextValue("local:1b")
    dialog.accept()
    assert assistant.activity_text == "Ready for local replies"

    assistant.prompt.setText("hello")
    QTest.keyClick(assistant.prompt, Qt.Key.Key_Return)
    path, _, respond = requests.pop()
    assert path == "/tags" and assistant.cancel.isEnabled()
    respond(inventory)
    path, payload, respond = requests.pop()
    assert path == "/show" and payload == {"model": "local:1b"}
    respond({})
    path, payload, respond = requests.pop()
    assert path == "/chat" and payload is not None
    assert payload["messages"] == [{"role": "user", "content": "hello"}]
    respond(
        {
            "done": True,
            "model": "local:1b",
            "message": {"role": "assistant", "content": "hi"},
            "prompt_eval_count": 12,
            "eval_count": 3,
        }
    )
    assert assistant.messages[-1] == ChatMessage(ChatRole.ASSISTANT, "hi")
    assert assistant.activity_text == "Tokens · Prompt 12 · Generated 3"

    assistant.prompt.setText("keep this draft")
    assistant.send.click()
    assert requests[0][0] == "/tags" and assistant.cancel.isEnabled()
    assistant.cancel.click()
    assert assistant.prompt.text() == "keep this draft"
    assert assistant.messages[-1] == ChatMessage(ChatRole.ASSISTANT, "hi")
    assert assistant.activity is AssistantActivity.CANCELED
    assert "Tokens" not in assistant.activity_text

    requests.clear()
    assistant.send.click()
    _, _, respond = requests.pop()
    respond(inventory)
    path, _, respond = requests.pop()
    assert path == "/show"
    with pytest.raises(OllamaUnavailable, match="remote backend"):
        respond({"remote_host": "https://example.invalid"})
    assert not requests
    assistant.cancel.click()


@pytest.fixture
def center(pet: PetOverlay, assistant: AssistantPanel, qtbot: QtBot) -> ControlCenter:
    dashboard = ControlCenter(pet, assistant)
    qtbot.addWidget(dashboard)
    connect_pet_feedback(pet, assistant)
    dashboard.show_center()
    return dashboard


def test_system_tab_samples_only_on_refresh_and_cancels_on_hide(
    assistant: AssistantPanel, pet: PetOverlay, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    times = iter(CpuTimes(100 + 30 * i, 200 + 100 * i, 50) for i in range(4))

    class Source:
        def cpu_times(self) -> CpuTimes | None:
            calls.append("cpu")
            return next(times, None)

        def physical_memory(self) -> PhysicalMemory:
            calls.append("memory")
            return PhysicalMemory(16 * 1024**3, 10 * 1024**3)

        def windows_storage(self) -> PhysicalMemory:
            calls.append("storage")
            return PhysicalMemory(128 * 1024**3, 80 * 1024**3)

    monkeypatch.setattr(metrics_panel, "WindowsMetrics", Source)
    dashboard = ControlCenter(pet, assistant)
    qtbot.addWidget(dashboard)
    dashboard.show_center()
    panel = dashboard.metrics
    dashboard.tabs.setCurrentWidget(panel)
    assert calls == []

    panel.refresh.setFocus()
    QTest.keyClick(panel.refresh, Qt.Key.Key_Space)
    assert calls == ["cpu"] and panel.refresh.text() == "&Cancel"
    dashboard.tabs.setCurrentIndex(0)
    assert "canceled" in panel.status.text()
    dashboard.tabs.setCurrentWidget(panel)
    panel.refresh.click()
    panel.refresh.click()
    assert calls == ["cpu", "cpu"] and panel.refresh.text() == "&Refresh"
    timer = panel.findChild(QTimer)
    assert timer is not None
    with qtbot.waitSignal(timer.timeout, timeout=1500):
        panel.refresh.click()
    assert calls == ["cpu", "cpu", "cpu", "cpu", "memory", "storage"]
    assert panel.cpu.text() == "70.0%"
    assert panel.memory.text() == "6.0 of 16.0 GiB used"
    assert panel.storage.text() == "80.0 of 128.0 GiB free"
    assert "CPU 70.0%" in dashboard.diagnostics.assessment.text()
    assert "memory 10.00 GiB available" in dashboard.diagnostics.assessment.text()
    assert "Windows volume 80.00 GiB free" in dashboard.diagnostics.assessment.text()
    assert panel.refresh.text() == "&Refresh"

    panel.refresh.click()
    assert panel.cpu.text() == "Unavailable"
    assert panel.memory.text() == "6.0 of 16.0 GiB used"
    assert "unavailable" in panel.status.text()
    assert "CPU unavailable" in dashboard.diagnostics.assessment.text()


@pytest.mark.parametrize(
    ("evidence", "summary"),
    [
        (EventEvidence(0, Coverage.COMPLETE), "Matching events: 0."),
        (
            EventEvidence(32, Coverage.CAPPED),
            "Matching events: at least 32 (sample limit reached).",
        ),
        (EventEvidence(4, Coverage.PARTIAL), "Matching events: at least 4 (incomplete read)."),
        (EventEvidence(0, Coverage.UNAVAILABLE), "Windows event evidence is unavailable."),
    ],
)
def test_diagnostics_presents_coverage(
    app: QApplication, qtbot: QtBot, evidence: EventEvidence, summary: str
) -> None:
    panel = DiagnosticsPanel(lambda _: evidence, lambda: NetworkEvidence(2, 1, 0))
    qtbot.addWidget(panel)
    panel.show()
    panel.refresh.click()
    qtbot.waitUntil(lambda: panel.summary.text() == summary)
    assert panel.network.text() == (
        "Operational interfaces: 1 of 2\nOperational with a non-link-local unicast address: 0"
    )
    assert "cause undetermined" in panel.assessment.text()


def test_diagnostics_retains_event_evidence_when_network_read_fails(
    app: QApplication, qtbot: QtBot
) -> None:
    def network() -> NetworkEvidence:
        raise OSError("network inventory unavailable")

    panel = DiagnosticsPanel(lambda _: EventEvidence(3, Coverage.COMPLETE), network)
    qtbot.addWidget(panel)
    panel.show()
    panel.refresh.click()
    qtbot.waitUntil(lambda: panel.summary.text() == "Matching events: 3.")
    assert panel.network.text() == "Local network evidence is unavailable."


@pytest.mark.parametrize("hide", [True, False])
def test_diagnostics_discards_canceled_read_and_accepts_next_refresh(
    app: QApplication, qtbot: QtBot, hide: bool
) -> None:
    started, finish = Event(), Event()
    checks: list[Callable[[], bool]] = []
    network_reads = 0

    def read(cancelled: Callable[[], bool]) -> EventEvidence:
        checks.append(cancelled)
        if len(checks) == 1:
            started.set()
            if not finish.wait(5):
                raise OSError("Fixture read did not finish.")
            return EventEvidence(15, Coverage.COMPLETE)
        return EventEvidence(0, Coverage.COMPLETE)

    def network() -> NetworkEvidence:
        nonlocal network_reads
        network_reads += 1
        return NetworkEvidence(0, 0, 0)

    panel = DiagnosticsPanel(read, network)
    qtbot.addWidget(panel)
    panel.show()
    assert not checks
    panel.refresh.setFocus()
    QTest.keyClick(panel.refresh, Qt.Key.Key_Space)
    try:
        qtbot.waitUntil(started.is_set)
        assert panel.refresh.text() == "&Cancel" and panel.focusWidget() is panel.refresh
        if hide:
            panel.hide()
            panel.show()
        else:
            QTest.keyClick(panel.refresh, Qt.Key.Key_Space)
        assert checks[0]() and not panel.refresh.isEnabled()
        panel.refresh.click()
        assert len(checks) == 1
    finally:
        finish.set()
    qtbot.waitUntil(lambda: panel.summary.text() == "Refresh canceled.")
    assert network_reads == 0 and panel.network.text() == "Refresh canceled."
    panel.refresh.click()
    qtbot.waitUntil(lambda: panel.summary.text() == "Matching events: 0.")
    assert len(checks) == 2 and not checks[1]()
    assert network_reads == 1 and "Operational interfaces: 0 of 0" in panel.network.text()


def test_diagnostics_links_to_separate_resource_snapshot(center: ControlCenter) -> None:
    center.tabs.setCurrentWidget(center.diagnostics)
    center.diagnostics.resources.click()
    assert center.tabs.currentWidget() is center.metrics
    assert center.metrics.refresh is center.focusWidget()
    assert center.metrics.cpu.text() == "—"


def test_desktop_launch_requires_fresh_confirmation_and_honors_stop(
    assistant: AssistantPanel, pet: PetOverlay, qtbot: QtBot, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 100.0
    calls: list[AppTarget] = []
    target = AppTarget(WindowsApp.CALCULATOR, tmp_path / "calc.exe", (1, 2, 3, 4))
    monkeypatch.setattr(actions_panel, "find_app", lambda *_: target)
    monkeypatch.setattr(actions_panel, "start_app", lambda reviewed, _: calls.append(reviewed))
    monkeypatch.setattr(actions_panel, "monotonic", lambda: now)
    workflow = MockToolWorkflow(ToolAudit(tmp_path / "audit.sqlite3"))
    dashboard = ControlCenter(pet, assistant, workflow)
    qtbot.addWidget(dashboard)
    dashboard.show_center()
    panel = dashboard.actions_panel
    assert panel is not None
    dashboard.tabs.setCurrentWidget(panel)

    def review() -> QDialog:
        panel.launch.click()
        dialog = next(dialog for dialog in panel.findChildren(QDialog) if dialog.isVisible())
        assert calls == []
        return dialog

    review().reject()
    expired = review()
    now += 60
    expired.accept()
    stopped = review()
    workflow.stop()
    workflow.reset_stop()
    stopped.accept()
    assert calls == []
    valid = review()
    valid.accept()
    valid.accept()
    assert calls == [target]
    assert [event.outcome for event in workflow.audit.recent()] == [
        AuditOutcome.DESKTOP_APPROVED, AuditOutcome.RESET, AuditOutcome.STOPPED,
    ]


def test_center_menu_and_shared_appearance(
    app: QApplication,
    pet: PetOverlay,
    assistant: AssistantPanel,
    center: ControlCenter,
    settings: QSettings,
) -> None:
    center.close()
    configure_controls(pet, app, center.open_assistant, center.show_center)
    menu = pet.findChild(QMenu)
    assert menu is not None
    action = next(action for action in menu.actions() if action.text() == "&Control center")
    action.trigger()
    assert center.isVisible()
    for dialog in (assistant, center):
        mark = dialog.findChild(BrandMark, "brandMark")
        assert mark is not None and mark.accessibleName() == "Namiarsha logo"
        assert not mark.pixmap().isNull() and not dialog.windowIcon().isNull()

    center.tabs.setCurrentIndex(1)
    center.pet_size.setFocus()
    QTest.keyClick(center.pet_size, Qt.Key.Key_End)
    assert pet.width() == 144 and settings.value("pet/size", type=int) == 144
    QTest.keyClick(center.reduced_motion, Qt.Key.Key_Space)
    assert pet.presentation.reduced_motion and not pet.animation_scheduled
    menu.aboutToShow.emit()
    reducer = next(action for action in menu.actions() if action.text() == "&Reduced motion")
    assert reducer.isChecked()
    reducer.trigger()
    assert not pet.presentation.reduced_motion and not center.reduced_motion.isChecked()
    pet.set_size(88)
    assert center.pet_size.currentText() == "Small"


def test_pet_feedback_and_sleep_override(
    pet: PetOverlay, assistant: AssistantPanel, center: ControlCenter, qtbot: QtBot
) -> None:
    assistant.prompt.setText("hello")
    with qtbot.waitSignal(
        assistant.activity_changed,
        timeout=2000,
        check_params_cb=lambda activity: activity is AssistantActivity.SUCCESS,
    ):
        assistant.send.click()
        assert center.assistant_status.text() == AssistantActivity.WORKING.value
        assert pet.presentation.state is PetState.WORKING and pet.animation_scheduled
        pet.set_sleeping(True)
    assert pet.accessibleDescription() == PetState.SLEEPING.value
    assert not pet.animation_scheduled
    assert center.pet_status.text() == PetState.SLEEPING.value
    pet.set_sleeping(False)
    assert center.pet_status.text() == PetState.SUCCESS.value
    assert center.assistant_status.text() == AssistantActivity.SUCCESS.value
    assistant.close()
    assert pet.accessibleDescription() == PetState.IDLE.value


def test_mock_error_retains_draft_and_can_retry(pet: PetOverlay, qtbot: QtBot) -> None:
    attempts = 0

    def respond(text: str) -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise MockReplyError("internal mock detail")
        return text

    panel = AssistantPanel(respond)
    qtbot.addWidget(panel)
    connect_pet_feedback(pet, panel)
    panel.show_for_input()
    panel.prompt.setText("retry me")
    with qtbot.waitSignal(
        panel.activity_changed,
        timeout=2000,
        check_params_cb=lambda activity: activity is AssistantActivity.ERROR,
    ):
        panel.send.click()
    assert pet.presentation.state is PetState.ERROR and not pet.animation_scheduled
    assert panel.prompt.text() == "retry me" and panel.send.isEnabled()
    assert panel.messages[-1].role is ChatRole.ERROR
    assert "internal mock detail" not in panel.messages[-1].text

    with qtbot.waitSignal(
        panel.activity_changed,
        timeout=2000,
        check_params_cb=lambda activity: activity is AssistantActivity.SUCCESS,
    ):
        panel.send.click()
    assert panel.messages[-1] == ChatMessage(ChatRole.ASSISTANT, "retry me")
    assert pet.accessibleDescription() == PetState.SUCCESS.value


def test_gaming_dismisses_active_windows_and_cancels_mock(
    pet: PetOverlay, assistant: AssistantPanel, center: ControlCenter
) -> None:
    center.assistant_button.click()
    assistant.prompt.setText("retain this")
    assistant.send.click()
    pet.set_gaming_mode(True, restore_from_tray=False)
    assert not center.isVisible() and not assistant.isVisible()
    assert assistant.activity is AssistantActivity.CANCELED
    assert pet.presentation.state is PetState.IDLE and not pet.animation_scheduled
    center.open_assistant()
    center.show_center()
    assert not center.isVisible() and not assistant.isVisible()
    pet.set_gaming_mode(False, restore_from_tray=False)
    center.show_center()
    center.assistant_button.click()
    assert assistant.isVisible() and assistant.prompt.text() == "retain this"


def test_shortcut_status_reports_tray_fallback(center: ControlCenter) -> None:
    assert "tray menu" in center.shortcut_status.text()
    center.set_shortcut_available(True)
    assert center.shortcut_status.text() == ASSISTANT_SHORTCUT
    center.set_shortcut_available(False)
    assert "tray menu" in center.shortcut_status.text()


def test_native_shortcut_dispatch_and_release(
    app: QApplication, pet: PetOverlay, center: ControlCenter, assistant: AssistantPanel
) -> None:
    if app.platformName() != "windows":
        pytest.skip("Win32 registration requires the native Windows Qt platform")

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    post_message = user32.PostMessageW
    post_message.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    post_message.restype = ctypes.c_int
    shortcut = WindowsAssistantShortcut(app, center, center.open_assistant)
    competing = WindowsAssistantShortcut(app, center, center.open_assistant)
    pet.gaming_changed.connect(lambda enabled: shortcut.set_enabled(not enabled))
    assistant.close()

    def send_windows_notification() -> None:
        assert post_message(int(center.winId()), 0x0312, 0x4E41, (0x79 << 16) | 6)
        QTest.qWait(50)

    try:
        shortcut.set_enabled(True)
        assert shortcut.registered
        competing.set_enabled(True)
        assert not competing.registered
        send_windows_notification()
        assert assistant.isVisible() and assistant.prompt.hasFocus()
        assert not pet.isActiveWindow()

        pet.set_gaming_mode(True, restore_from_tray=False)
        assert not shortcut.registered and not assistant.isVisible()
        send_windows_notification()
        assert not assistant.isVisible()

        pet.set_gaming_mode(False, restore_from_tray=False)
        assert shortcut.registered
        send_windows_notification()
        assert assistant.isVisible()
    finally:
        shortcut.set_enabled(False)
        competing.set_enabled(False)
    competing.set_enabled(True)
    try:
        assert competing.registered
    finally:
        competing.set_enabled(False)


def test_desktop_tools_require_a_deliberate_approval(
    pet: PetOverlay, assistant: AssistantPanel, qtbot: QtBot, tmp_path: Path
) -> None:
    workflow = MockToolWorkflow(ToolAudit(tmp_path / "audit.sqlite3"))
    dashboard = ControlCenter(pet, assistant, workflow)
    qtbot.addWidget(dashboard)
    dashboard.show_center()
    tools = dashboard.tools
    assert tools is not None
    dashboard.tabs.setCurrentWidget(tools)
    tools.review_button.click()
    prompt = tools.findChild(QDialog)
    assert prompt is not None and prompt.isVisible()
    labels = {label.text() for label in prompt.findChildren(QLabel)}
    assert {"app.open_calculator", "None", "Simulation only"} <= labels
    assert prompt.focusWidget() is not None and prompt.focusWidget().objectName() != "approveDryRun"
    assert "Dry run verified" not in tools.audit_log.toPlainText()
    approve = prompt.findChild(QPushButton, "approveDryRun")
    assert approve is not None
    approve.click()
    assert not prompt.isVisible() and tools.review_button.isEnabled()
    assert "Dry run verified" in tools.message.text()
    assert "app.open_calculator" in tools.audit_log.toPlainText()


def test_desktop_stop_revokes_review_and_reset_requires_new_confirmation(
    pet: PetOverlay, assistant: AssistantPanel, qtbot: QtBot, tmp_path: Path
) -> None:
    workflow = MockToolWorkflow(ToolAudit(tmp_path / "audit.sqlite3"))
    dashboard = ControlCenter(pet, assistant, workflow)
    qtbot.addWidget(dashboard)
    dashboard.show_center()
    tools = dashboard.tools
    assert tools is not None
    dashboard.tabs.setCurrentWidget(tools)
    tools.review_button.click()
    prompt = tools.findChild(QDialog)
    assert prompt is not None and prompt.isVisible() and not prompt.isModal()
    tools.stop_button.click()
    assert not prompt.isVisible() and not tools.review_button.isEnabled()
    assert not tools.status_button.isEnabled() and tools.reset_button.isEnabled()
    tools.reset_button.click()
    assert tools.review_button.isEnabled()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    tools.review_button.click()
    new_prompt = tools.findChild(QDialog)
    assert new_prompt is not None and new_prompt.isVisible()
    pet.set_gaming_mode(True, restore_from_tray=False)
    assert not new_prompt.isVisible() and not dashboard.isVisible()
    assert all(entry.outcome is not AuditOutcome.SIMULATED for entry in workflow.audit.recent())
