"""Call sign banner and the big UTC / local clock."""
from __future__ import annotations

from datetime import datetime, timezone

import math

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPen

from .. import theme
from .base import Panel


class CallsignPanel(Panel):
    framed = False

    def __init__(self, hub, parent=None):
        super().__init__(hub, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click for Settings (or right-click anywhere)")

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.hub.settings_requested.emit()
        else:
            ev.ignore()

    def paint_body(self, p, r):
        d = self.hub.cfg["display"]
        p.fillRect(self.rect(), QColor(d["callsign_bg"]))
        full = QRectF(self.rect())
        # Fit the callsign to the banner.
        px = full.height() * 0.80 / self.hub.scale
        call = self.hub.callsign
        while px > 20:
            f = theme.font(self.s(px), bold=True)
            p.setFont(f)
            if p.fontMetrics().horizontalAdvance(call) <= full.width() * 0.86:
                break
            px -= 2
        self.text(p, full, call, px, QColor(d["callsign_fg"]), Qt.AlignCenter, bold=True)
        # Small gear in the corner: a visible way into Settings.
        fg = QColor(d["callsign_fg"])
        fg.setAlpha(120)
        rad = self.s(9)
        cx, cy = full.right() - self.s(16), full.top() + self.s(16)
        p.setPen(QPen(fg, self.s(4), Qt.SolidLine, Qt.FlatCap))
        for k in range(8):
            a = k * math.pi / 4
            p.drawLine(QPointF(cx + rad * 0.7 * math.cos(a), cy + rad * 0.7 * math.sin(a)),
                       QPointF(cx + rad * 1.25 * math.cos(a), cy + rad * 1.25 * math.sin(a)))
        p.setPen(QPen(fg, self.s(3)))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), rad * 0.7, rad * 0.7)


class ClockPanel(Panel):
    framed = False

    def __init__(self, hub, parent=None):
        super().__init__(hub, parent)
        self.now = datetime.now(timezone.utc)
        hub.tick.connect(self._tick)

    def _tick(self, now):
        self.now = now
        self.update()

    def paint_body(self, p, r):
        full = QRectF(self.rect()).adjusted(self.s(10), 0, -self.s(10), 0)
        h = full.height()
        utc = self.now
        loc = self.hub.local_now(utc)
        h24 = self.hub.cfg["display"]["clock_24h"]
        fmt = "%H:%M:%S"                      # UTC is always 24-hour
        lfmt = fmt if h24 else "%I:%M:%S"

        # UTC: very large digits with a small label, then the UTC date.
        row1 = QRectF(full.left(), full.top(), full.width(), h * 0.48)
        p.setFont(theme.font(self.s(118), bold=False))
        digits = utc.strftime(fmt)
        p.setPen(theme.CLOCK)
        p.drawText(row1, Qt.AlignLeft | Qt.AlignVCenter, digits)
        dw = p.fontMetrics().horizontalAdvance(digits)
        lab = QRectF(full.left() + dw + self.s(12), row1.top(), full.width() - dw, row1.height())
        self.text(p, lab.adjusted(0, 0, 0, -row1.height() * 0.45), "UTC", 30, theme.TITLE,
                  Qt.AlignLeft | Qt.AlignBottom, bold=True)
        self.text(p, lab.adjusted(0, row1.height() * 0.55, 0, 0), utc.strftime("%a"), 26,
                  theme.TEXT_DIM, Qt.AlignLeft | Qt.AlignTop)

        row2 = QRectF(full.left(), row1.bottom(), full.width(), h * 0.14)
        self.text(p, row2, utc.strftime("%A, %d %B %Y").replace(" 0", " "), 28, theme.TEXT,
                  Qt.AlignLeft | Qt.AlignVCenter)

        # Local time: large, in the DE color.
        row3 = QRectF(full.left(), row2.bottom(), full.width(), h * 0.30)
        p.setFont(theme.font(self.s(76)))
        ldigits = loc.strftime(lfmt)
        p.setPen(theme.DE_COLOR)
        p.drawText(row3, Qt.AlignLeft | Qt.AlignVCenter, ldigits)
        lw = p.fontMetrics().horizontalAdvance(ldigits)
        off = loc.utcoffset()
        hours = off.total_seconds() / 3600 if off is not None else 0
        tzname = f"UTC{hours:+g}"
        info = QRectF(full.left() + lw + self.s(14), row3.top(), full.width() - lw, row3.height())
        self.text(p, info.adjusted(0, 0, 0, -row3.height() * 0.5), "Local " + tzname, 24,
                  theme.DE_COLOR, Qt.AlignLeft | Qt.AlignBottom, bold=True)
        ldate = loc.strftime("%a %d %b") if h24 else loc.strftime("%p  %a %d %b")
        self.text(p, info.adjusted(0, row3.height() * 0.5, 0, 0), ldate, 24,
                  theme.TEXT_DIM, Qt.AlignLeft | Qt.AlignTop)
