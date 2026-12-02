"""App-lifetime Windows shortcut, with no keyboard hook."""

import ctypes
import sys
from collections.abc import Callable
from ctypes.wintypes import BOOL, HWND, MSG, UINT

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray, QTimer
from PySide6.QtWidgets import QApplication, QWidget

ASSISTANT_SHORTCUT = "Ctrl+Shift+F10"
_HOTKEY_ID = 0x4E41
_WM_HOTKEY = 0x0312
_MOD_CONTROL = 0x0002
_MOD_SHIFT = 0x0004
_MOD_NOREPEAT = 0x4000
_VK_F10 = 0x79


class WindowsAssistantShortcut(QAbstractNativeEventFilter):
    def __init__(
        self, app: QApplication, receiver: QWidget, open_assistant: Callable[[], None]
    ) -> None:
        super().__init__()
        self._app = app
        self._open_assistant = open_assistant
        self._registered = False
        self._user32 = (
            ctypes.WinDLL("user32", use_last_error=True)
            if sys.platform == "win32" and app.platformName() == "windows"
            else None
        )
        self._window = int(receiver.winId()) if self._user32 is not None else 0
        if self._user32 is not None:
            self._user32.RegisterHotKey.argtypes = [HWND, ctypes.c_int, UINT, UINT]
            self._user32.RegisterHotKey.restype = BOOL
            self._user32.UnregisterHotKey.argtypes = [HWND, ctypes.c_int]
            self._user32.UnregisterHotKey.restype = BOOL

    @property
    def registered(self) -> bool:
        return self._registered

    def set_enabled(self, enabled: bool) -> None:
        if self._user32 is None or enabled == self._registered:
            return
        if enabled:
            self._registered = bool(
                self._user32.RegisterHotKey(
                    self._window, _HOTKEY_ID, _MOD_CONTROL | _MOD_SHIFT | _MOD_NOREPEAT, _VK_F10
                )
            )
            if self._registered:
                self._app.installNativeEventFilter(self)
        else:
            self._registered = False
            self._app.removeNativeEventFilter(self)
            self._user32.UnregisterHotKey(self._window, _HOTKEY_ID)

    def nativeEventFilter(
        self, eventType: QByteArray | bytes | bytearray | memoryview, message: int, /
    ) -> tuple[bool, int]:
        if not self._registered or eventType != b"windows_generic_MSG":
            return False, 0
        address = int(message)
        if address == 0:
            return False, 0
        event = MSG.from_address(address)
        if event.message != _WM_HOTKEY or event.wParam != _HOTKEY_ID or event.hWnd != self._window:
            return False, 0
        QTimer.singleShot(0, self._dispatch)
        return True, 0

    def _dispatch(self) -> None:
        if self._registered:
            self._open_assistant()
