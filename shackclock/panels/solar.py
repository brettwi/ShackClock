"""Solar indices from NOAA: SFI, sunspot number, A and K, with short history plots."""
from __future__ import annotations

from datetime import datetime, timezone

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainterPath, QPen

from .. import theme
from .base import Panel


def _sfi_color(v):
    return theme.GOOD if v >= 120 else theme.FAIR if v >= 85 else theme.POOR


def _ssn_color(v):
    return theme.GOOD if v >= 100 else theme.FAIR if v >= 40 else theme.POOR


class SolarPanel(Panel):
    title = "Solar / Geomagnetic"

    def __init__(self, hub, parent=None):
        super().__init__(hub, parent)
        hub.solar_changed.connect(self.update)

    def paint_body(self, p, r):
        d = self.hub.solar
        cells = [
            ("SFI", d.sfi, _sfi_color),
            ("SSN", d.ssn, _ssn_color),
            ("A", d.a_index, lambda v: theme.severity_color(v, 15, 30)),
            ("Kp", d.k_index, lambda v: theme.severity_color(v, 4, 5)),
        ]
        top_h = r.height() * 0.46
        cw = r.width() / 2
        ch = top_h / 2
        for i, (name, val, colfn) in enumerate(cells):
            cell = QRectF(r.left() + (i % 2) * cw, r.top() + (i // 2) * ch, cw, ch)
            self.text(p, cell.adjusted(self.s(4), 0, 0, 0), name, 24, theme.LABEL,
                      Qt.AlignLeft | Qt.AlignVCenter, bold=True)
            if val is None:
                s, col = "--", theme.TEXT_DIM
            else:
                s = f"{val:.1f}" if name == "Kp" and val != int(val) else f"{val:.0f}"
                col = colfn(val)
            self.text(p, cell.adjusted(0, 0, -self.s(10), 0), s, 50, col,
                      Qt.AlignRight | Qt.AlignVCenter, bold=True)

        plots = QRectF(r.left(), r.top() + top_h + self.s(6), r.width(),
                       r.height() - top_h - self.s(32))
        half = plots.width() / 2 - self.s(6)
        self._sfi_plot(p, QRectF(plots.left(), plots.top(), half, plots.height()), d)
        self._kp_plot(p, QRectF(plots.left() + half + self.s(12), plots.top(), half,
                                plots.height()), d)

        foot = QRectF(r.left(), r.bottom() - self.s(24), r.width(), self.s(24))
        if d.fetched:
            age = (datetime.now(timezone.utc) - d.fetched).total_seconds() / 60
            msg = f"NOAA {d.fetched:%H:%MZ}"
            if d.sfi_mean90:
                msg += f"   90-day SFI {d.sfi_mean90:.0f}"
            col = theme.TEXT_DIM if age < 15 and not d.errors else theme.FAIR
            if d.errors:
                msg += "   (missing: " + ", ".join(d.errors) + ")"
        else:
            msg, col = "Fetching NOAA data...", theme.FAIR
        self.text(p, foot, msg, 18, col, Qt.AlignHCenter | Qt.AlignVCenter)

    def _frame(self, p, r, caption):
        self.text(p, QRectF(r.left(), r.top(), r.width(), self.s(22)), caption, 18,
                  theme.TEXT_DIM, Qt.AlignHCenter | Qt.AlignVCenter)
        box = QRectF(r.left(), r.top() + self.s(24), r.width(), r.height() - self.s(24))
        p.setPen(QPen(theme.FRAME, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(box)
        return box.adjusted(self.s(3), self.s(3), -self.s(3), -self.s(3))

    def _sfi_plot(self, p, r, d):
        box = self._frame(p, r, "SFI, 30 days")
        vals = [v for _, v in d.sfi_history]
        if len(vals) < 2:
            return
        lo, hi = min(vals) - 5, max(vals) + 5
        path = QPainterPath()
        for i, v in enumerate(vals):
            x = box.left() + box.width() * i / (len(vals) - 1)
            y = box.bottom() - (v - lo) / (hi - lo) * box.height()
            path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
        p.setPen(QPen(theme.GOOD, self.s(2)))
        p.drawPath(path)
        self.text(p, box, f"{hi - 5:.0f}", 15, theme.TEXT_DIM, Qt.AlignLeft | Qt.AlignTop)
        self.text(p, box, f"{lo + 5:.0f}", 15, theme.TEXT_DIM, Qt.AlignLeft | Qt.AlignBottom)

    def _kp_plot(self, p, r, d):
        box = self._frame(p, r, "Kp, 3 days")
        vals = [v for _, v in d.kp_history]
        if not vals:
            return
        bw = box.width() / len(vals)
        for i, v in enumerate(vals):
            h = max(1.0, box.height() * min(v, 9) / 9)
            col = theme.severity_color(v, 4, 5)
            p.fillRect(QRectF(box.left() + i * bw + 1, box.bottom() - h, bw - 2, h), col)
        # storm threshold line at Kp 5
        y = box.bottom() - box.height() * 5 / 9
        p.setPen(QPen(QColor(255, 80, 80, 140), 1, Qt.DashLine))
        p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
