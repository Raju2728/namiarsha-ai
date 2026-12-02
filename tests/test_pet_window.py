import os
import socket
from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from namiarsha.pet.paint import AMBER, CYAN, RED, SIZE, draw_robot
from namiarsha.pet.state import PetState
from namiarsha.pet.window import PetOverlay, configure_controls, fit_to_work_area


@pytest.fixture(scope="module")
def app() -> QApplication:
    platform = os.environ.get("NAMIARSHA_QT_PLATFORM", "offscreen")
    application = QApplication(["test-pet", "-platform", platform])
    application.setQuitOnLastWindowClosed(False)
    return application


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
