"""Desktop branding with a fallback for source snapshots without the artwork."""

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import QLabel, QWidget

from namiarsha.pet.paint import draw_robot

_LOGO_PATH = Path(__file__).resolve().parents[2] / "assets" / "branding" / "namiarsha-logo.png"


@lru_cache(maxsize=12)
def brand_pixmap(side: int, device_ratio: float) -> QPixmap:
    pixels = round(side * device_ratio)
    reader = QImageReader(str(_LOGO_PATH))
    reader.setScaledSize(QSize(pixels, pixels))
    pixmap = QPixmap.fromImage(reader.read())
    if pixmap.isNull():
        pixmap = QPixmap(pixels, pixels)
        pixmap.fill(Qt.GlobalColor.transparent)
        with QPainter(pixmap) as painter:
            draw_robot(painter, QRectF(pixmap.rect()))
    pixmap.setDevicePixelRatio(device_ratio)
    return pixmap


class BrandMark(QLabel):
    def __init__(self, parent: QWidget, side: int, inset: int) -> None:
        super().__init__(parent)
        self._side = side
        self.setObjectName("brandMark")
        self.setAccessibleName("Namiarsha logo")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(side + inset * 2, side + inset * 2)
        self._refresh()

    def event(self, event: QEvent) -> bool:
        handled = super().event(event)
        if event.type() in (QEvent.Type.Show, QEvent.Type.DevicePixelRatioChange):
            self._refresh()
        return handled

    def _refresh(self) -> None:
        self.setPixmap(brand_pixmap(self._side, self.devicePixelRatioF()))
