"""Nonactivating overlay, event-driven animation and local pet controls."""

from dataclasses import replace

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QActionGroup,
    QCloseEvent,
    QGuiApplication,
    QHideEvent,
    QIcon,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
    QScreen,
    QShowEvent,
)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from namiarsha.pet.paint import SIZE, draw_robot
from namiarsha.pet.state import PetState, Presentation

SIZES = (88, SIZE, 144)


def fit_to_work_area(position: QPoint, rect: QRect, size: QSize) -> QPoint:
    return QPoint(
        max(rect.x(), min(position.x(), rect.x() + rect.width() - size.width())),
        max(rect.y(), min(position.y(), rect.y() + rect.height() - size.height())),
    )


class PetOverlay(QWidget):
    status_changed = Signal(str)

    def __init__(self, settings: QSettings) -> None:
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        super().__init__(None, flags)
        self.setWindowTitle("Namiarsha Pet")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName("Namiarsha desktop pet")
        self.setAccessibleDescription(PetState.IDLE.value)

        self._settings = settings
        self._presentation = Presentation(
            reduced_motion=settings.value("pet/reduced_motion", False, type=bool) is True,
        )
        self._requested_visible = False
        self._drag_offset: QPoint | None = None
        self._frame: int | None = None
        self._frames_timer = QTimer(self)
        self._frames_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._frames_timer.timeout.connect(self._advance_frame)
        self._delay_timer = QTimer(self)
        self._delay_timer.setSingleShot(True)
        self._delay_timer.timeout.connect(self._begin_animation)

        side = settings.value("pet/size", SIZE, type=int)
        if not isinstance(side, int) or side not in SIZES:
            side = SIZE
        self.setFixedSize(side, side)
        saved = settings.value("pet/position")
        primary = QGuiApplication.primaryScreen()
        if isinstance(saved, QPoint):
            self.move(self._fitted_position(saved))
        elif primary is not None:
            bottom_right = primary.availableGeometry().bottomRight()
            self.move(self._fitted_position(bottom_right - QPoint(side + 23, side + 23)))

        for screen in QGuiApplication.screens():
            self._watch_screen(screen)
        app = QGuiApplication.instance()
        assert isinstance(app, QApplication)
        app.screenAdded.connect(self._watch_screen)
        app.screenRemoved.connect(self._reclamp)

    @property
    def presentation(self) -> Presentation:
        return self._presentation

    @property
    def animation_scheduled(self) -> bool:
        return self._delay_timer.isActive() or self._frames_timer.isActive()

    def set_pet_state(self, state: PetState) -> None:
        if self._presentation.state is state:
            return
        self._presentation = replace(self._presentation, state=state)
        self.setAccessibleDescription(state.value)
        self.status_changed.emit(state.value)
        self._reset_animation()

    def set_size(self, side: int) -> None:
        if side not in SIZES:
            raise ValueError("Unsupported pet size.")
        self.setFixedSize(side, side)
        self._reclamp()
        self._settings.setValue("pet/size", side)

    def set_reduced_motion(self, enabled: bool) -> None:
        self._presentation = replace(self._presentation, reduced_motion=enabled)
        self._settings.setValue("pet/reduced_motion", enabled)
        self._reset_animation()

    def set_focus_mode(self, enabled: bool) -> None:
        self._presentation = replace(self._presentation, focus_mode=enabled)
        self._reset_animation()

    def set_gaming_mode(self, enabled: bool, restore_from_tray: bool) -> None:
        self._presentation = replace(self._presentation, gaming=enabled)
        self._apply_visibility(restore_from_tray)
        self._reset_animation()

    def set_requested_visible(self, visible: bool) -> None:
        self._requested_visible = visible
        self._apply_visibility(restore_from_tray=True)

    def _apply_visibility(self, restore_from_tray: bool) -> None:
        self.setVisible(
            self._requested_visible and not (self._presentation.gaming and restore_from_tray)
        )

    def _watch_screen(self, screen: QScreen) -> None:
        screen.availableGeometryChanged.connect(self._reclamp)

    def _reclamp(self) -> None:
        self.move(self._fitted_position(self.pos()))

    def _fitted_position(self, position: QPoint, cursor: QPoint | None = None) -> QPoint:
        center = position + QPoint(self.width() // 2, self.height() // 2)
        screen = QGuiApplication.screenAt(cursor if cursor is not None else center)
        screen = screen or self.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return position
        return fit_to_work_area(position, screen.availableGeometry(), self.size())

    def _sync_visibility(self) -> None:
        visible = self.isVisible() and not self.isMinimized()
        if self._presentation.visible != visible:
            self._presentation = replace(self._presentation, visible=visible)
            self._reset_animation()

    def _reset_animation(self) -> None:
        self._frames_timer.stop()
        self._delay_timer.stop()
        self._frame = None
        if self._presentation.visible:
            self.update()
        animation = self._presentation.animation
        if animation is not None:
            if animation.delay_ms:
                self._delay_timer.start(animation.delay_ms)
            else:
                self._begin_animation()

    def _begin_animation(self) -> None:
        animation = self._presentation.animation
        if animation is not None:
            self._frame = 0
            self._frames_timer.start(animation.interval_ms)
            self.update()

    def _advance_frame(self) -> None:
        animation = self._presentation.animation
        if animation is None or self._frame is None:
            self._frames_timer.stop()
            return
        self._frame += 1
        if self._frame >= animation.frames:
            self._frames_timer.stop()
            self._frame = None
            if animation.delay_ms:
                self._delay_timer.start(animation.delay_ms)
        self.update()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._sync_visibility()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._drag_offset = None
        self._sync_visibility()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_visibility()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._frames_timer.stop()
        self._delay_timer.stop()
        super().closeEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        with QPainter(self) as painter:
            draw_robot(painter, QRectF(self.rect()), self._presentation.state, self._frame)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            cursor = event.globalPosition().toPoint()
            self.move(self._fitted_position(cursor - self._drag_offset, cursor))
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            self._settings.setValue("pet/position", self.pos())
            event.accept()
        else:
            super().mouseReleaseEvent(event)


def configure_controls(pet: PetOverlay, app: QApplication) -> QSystemTrayIcon | None:
    has_tray = QSystemTrayIcon.isSystemTrayAvailable()
    menu = QMenu(pet)
    if has_tray:
        visibility = menu.addAction("Show pet")
        visibility.triggered.connect(
            lambda: pet.set_requested_visible(not pet.presentation.visible)
        )

        def update_visibility_action() -> None:
            visibility.setText("&Hide pet" if pet.presentation.visible else "&Show pet")
            visibility.setEnabled(not pet.presentation.gaming)

        menu.aboutToShow.connect(update_visibility_action)

    sleep = menu.addAction("&Sleep")
    sleep.setCheckable(True)
    sleep.toggled.connect(
        lambda enabled: pet.set_pet_state(PetState.SLEEPING if enabled else PetState.IDLE)
    )
    focus = menu.addAction("&Focus mode")
    focus.setCheckable(True)
    focus.toggled.connect(pet.set_focus_mode)
    gaming = menu.addAction("&Gaming mode")
    gaming.setCheckable(True)
    gaming.toggled.connect(lambda enabled: pet.set_gaming_mode(enabled, has_tray))
    reduced = menu.addAction("&Reduced motion")
    reduced.setCheckable(True)
    reduced.setChecked(pet.presentation.reduced_motion)
    reduced.toggled.connect(pet.set_reduced_motion)

    size_menu = menu.addMenu("Si&ze")
    sizes = QActionGroup(size_menu)
    for label, side in zip(("Small", "Medium", "Large"), SIZES, strict=True):
        action = size_menu.addAction(label)
        sizes.addAction(action)
        action.setCheckable(True)
        action.setChecked(pet.width() == side)
        action.setData(side)
    sizes.triggered.connect(lambda action: pet.set_size(int(action.data())))
    menu.addSeparator()
    menu.addAction("&Quit Namiarsha").triggered.connect(app.quit)
    pet.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    pet.customContextMenuRequested.connect(lambda pos: menu.popup(pet.mapToGlobal(pos)))

    if not has_tray:
        return None
    art = QPixmap(64, 64)
    art.fill(Qt.GlobalColor.transparent)
    with QPainter(art) as painter:
        draw_robot(painter, QRectF(0, 0, art.width(), art.height()))
    tray = QSystemTrayIcon(pet)
    tray.setIcon(QIcon(art))
    tray.setContextMenu(menu)
    tray.setToolTip(f"Namiarsha · {pet.presentation.state.value}")
    pet.status_changed.connect(lambda value: tray.setToolTip(f"Namiarsha · {value}"))
    tray.show()
    return tray


def run_pet() -> int:
    app = QApplication(["Namiarsha"])
    settings = QSettings("Namiarsha", "DesktopPet")
    pet = PetOverlay(settings)
    tray = configure_controls(pet, app)
    app.setQuitOnLastWindowClosed(tray is None)
    pet.set_requested_visible(True)
    return app.exec()
