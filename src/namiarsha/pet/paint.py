"""Original vector art for the rounded antenna robot."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF

from namiarsha.pet.state import PetState

SIZE = 112
CYAN = QColor("#67E8F9")
NAVY = QColor("#0B1726")
SILVER = QColor("#D5E7F2")
BLUE = QColor("#6A8AA7")
AMBER = QColor("#F7BF69")
RED = QColor("#FC858B")


def _metal(top: float, bottom: float, light: QColor = SILVER) -> QLinearGradient:
    fill = QLinearGradient(24, top, 83, bottom)
    fill.setColorAt(0, light)
    fill.setColorAt(1, BLUE)
    return fill


def _stroke(color: QColor, width: float) -> QPen:
    pen = QPen(color)
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    return pen


def _face(painter: QPainter, state: PetState, frame: int | None) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(CYAN)
    if state is PetState.THINKING:
        for index, x in enumerate((44, 56, 68)):
            radius = 3.1 if frame is None or (frame // 3) % 3 == index else 2.0
            painter.drawEllipse(QPointF(x, 53), radius, radius)
        return

    if state is PetState.SUCCESS:
        painter.setPen(_stroke(CYAN, 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for x in (41, 71):
            eye = QPainterPath(QPointF(x - 5, 50))
            eye.quadTo(x, 42, x + 5, 50)
            painter.drawPath(eye)
    else:
        open_height = 9 if state is PetState.LISTENING else 6.5
        blink = state is PetState.IDLE and frame in (2, 3)
        height = 1.7 if blink or state is PetState.SLEEPING else open_height
        for x in (41, 71):
            box = QRectF(x - 6.5, 48 - height / 2, 13, height)
            painter.drawRoundedRect(box, height / 2, height / 2)

    painter.setPen(_stroke(CYAN, 1.8))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if state is PetState.SLEEPING:
        painter.drawLine(QPointF(53, 58), QPointF(59, 58))
        return
    concern = state in (PetState.ERROR, PetState.WARNING)
    mouth = QPainterPath(QPointF(51.5, 59))
    mouth.quadTo(56, 54 if concern else 64.5, 60.5, 59)
    painter.drawPath(mouth)


def draw_robot(
    painter: QPainter, canvas: QRectF, state: PetState = PetState.IDLE, frame: int | None = None
) -> None:
    painter.save()
    scale = min(canvas.width(), canvas.height()) / SIZE
    painter.translate(canvas.center())
    painter.scale(scale, scale)
    painter.translate(-SIZE / 2, -SIZE / 2)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if frame is not None and state in (PetState.IDLE, PetState.SUCCESS):
        length = 5 if state is PetState.IDLE else 15
        painter.translate(
            0, -(2.0 if state is PetState.IDLE else 4.0) * math.sin(math.pi * frame / length)
        )

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(_metal(69, 104))
    painter.drawEllipse(QRectF(28, 66, 56, 39))
    painter.setBrush(_metal(69, 98, QColor("#A8C8DF")))
    for x, angle in ((32, 22), (80, -22)):
        painter.save()
        painter.translate(x, 79)
        swing = 5 * math.sin(math.pi * frame / 5) if state is PetState.WORKING and frame else 0
        painter.rotate(angle + swing)
        painter.drawEllipse(QRectF(-6.5, -4, 13, 27))
        painter.restore()

    painter.setBrush(NAVY)
    painter.drawRoundedRect(QRectF(50.5, 85.5, 11, 10), 3, 3)
    chest = {
        PetState.PERMISSION: AMBER,
        PetState.WARNING: AMBER,
        PetState.ERROR: RED,
        PetState.SLEEPING: BLUE,
    }.get(state, CYAN)
    painter.setBrush(chest)
    painter.drawPolygon(
        QPolygonF([QPointF(56, 87), QPointF(59.5, 90.5), QPointF(56, 94), QPointF(52.5, 90.5)])
    )

    painter.setPen(_stroke(QColor("#AAC8DC"), 2.6))
    painter.drawLine(QPointF(56, 22), QPointF(56, 9))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(CYAN)
    pulse = 0.65 * math.sin(math.pi * frame / 5) if state is PetState.LISTENING and frame else 0
    painter.drawEllipse(QPointF(56, 8), 4 + pulse, 4 + pulse)

    painter.setBrush(BLUE)
    for x in (13, 92):
        painter.drawRoundedRect(QRectF(x, 40, 7, 17), 3.5, 3.5)
    painter.setBrush(_metal(20, 74))
    painter.drawRoundedRect(QRectF(18, 20, 76, 59), 24, 24)
    painter.setBrush(NAVY)
    painter.setPen(_stroke(QColor("#58758E"), 0.9))
    painter.drawRoundedRect(QRectF(24, 26.5, 64, 44.5), 19, 19)
    _face(painter, state, frame)
    painter.restore()
