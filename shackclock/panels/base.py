"""Base class for all dashboard panels.

A panel is a self-contained QWidget: it gets the shared DataHub, subscribes to the signals
it cares about, and paints itself. Add or remove panels in ``app.LAYOUT``.
"""
from __future__ import annotations

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QPainter, QPen
from PyQt5.QtWidgets import QWidget

from .. import theme


class Panel(QWidget):
    title: str = ""
    title_color = theme.TITLE
    framed = True

    def __init__(self, hub, parent=None):
        super().__init__(parent)
        self.hub = hub
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setAutoFillBackground(False)

    # Design units are pixels on a 1920x1080 screen; s() converts to real pixels.
    def s(self, v: float) -> float:
        return v * self.hub.scale

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.fillRect(self.rect(), theme.BG)
        r = QRectF(self.rect())
        if self.framed:
            p.setPen(QPen(theme.FRAME, max(1.0, self.s(1.5))))
            p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
        body = r.adjusted(self.s(8), self.s(4), -self.s(8), -self.s(6))
        if self.title:
            p.setFont(theme.font(self.s(24), bold=True))
            p.setPen(self.title_color)
            th = self.s(32)
            p.drawText(QRectF(body.left(), body.top(), body.width(), th),
                       Qt.AlignHCenter | Qt.AlignVCenter, self.title)
            body.setTop(body.top() + th + self.s(4))
        self.paint_body(p, body)
        p.end()

    def paint_body(self, p: QPainter, r: QRectF):  # pragma: no cover - abstract
        raise NotImplementedError

    # ------------------------------------------------------------------ helpers
    def text(self, p, rect, s, px, color, align=Qt.AlignLeft | Qt.AlignVCenter, bold=False):
        p.setFont(theme.font(self.s(px), bold))
        p.setPen(color)
        p.drawText(QRectF(rect), int(align), s)
