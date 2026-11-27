"""Propagation control: band selector, overlay legend and model status."""
from __future__ import annotations

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QLinearGradient, QPen, QColor

from .. import theme
from ..services import propagation as P
from .base import Panel


class PropPanel(Panel):
    title = "Propagation Map"

    def __init__(self, hub, parent=None):
        super().__init__(hub, parent)
        self._buttons: list[tuple[QRectF, str]] = []
        self._toggle = QRectF()
        self.on_toggle_overlay = None   # set by the app when a map panel exists
        hub.band_changed.connect(lambda _b: self.update())
        hub.prop_changed.connect(self.update)
        hub.solar_changed.connect(self.update)
        self.setCursor(Qt.PointingHandCursor)

    def paint_body(self, p, r):
        hub = self.hub
        # 3 x 3 band buttons
        gap = self.s(8)
        bh = self.s(48)
        bw = (r.width() - 2 * gap) / 3
        self._buttons = []
        for i, band in enumerate(P.BAND_ORDER):
            rr = QRectF(r.left() + (i % 3) * (bw + gap), r.top() + (i // 3) * (bh + gap), bw, bh)
            col = theme.BAND_COLORS[band]
            sel = band == hub.band
            p.setPen(QPen(col if sel else theme.FRAME, self.s(3) if sel else self.s(1.5)))
            p.setBrush(col.darker(330) if sel else theme.BG)
            p.drawRoundedRect(rr, self.s(6), self.s(6))
            self.text(p, rr, band, 26, theme.TEXT if sel else col, Qt.AlignCenter, True)
            self._buttons.append((rr, band))
        y = r.top() + 3 * (bh + gap) + self.s(6)

        # Legend
        bar = QRectF(r.left(), y, r.width(), self.s(22))
        grad = QLinearGradient(bar.topLeft(), bar.topRight())
        for v, c in P.REL_STOPS:
            grad.setColorAt(v / 100, QColor(*c))
        p.fillRect(bar, grad)
        y = bar.bottom() + self.s(2)
        lab = QRectF(r.left(), y, r.width(), self.s(22))
        for v in (0, 25, 50, 75, 100):
            x = r.left() + r.width() * v / 100
            al = Qt.AlignLeft if v == 0 else Qt.AlignRight if v == 100 else Qt.AlignHCenter
            box = QRectF(x - self.s(40) if v else x, y, self.s(80) if 0 < v < 100 else self.s(60),
                         self.s(22))
            if v == 100:
                box = QRectF(x - self.s(60), y, self.s(60), self.s(22))
            self.text(p, box, f"{v}%", 16, theme.TEXT_DIM, al | Qt.AlignVCenter)
        y = lab.bottom() + self.s(4)

        pc = hub.prop
        lines = [
            (f"{pc.mode}  {pc.tx_power_w:g} W  dipole @ {pc.antenna_height_m:g} m", theme.TEXT),
            (f"SSN(eff) {hub.ssn_for_prop():.0f}   Kp {hub.kp():.1f}", theme.TEXT_DIM),
            (f"{hub.prop_source}, hourly", theme.TEXT_DIM),
        ]
        for s, col in lines:
            self.text(p, QRectF(r.left(), y, r.width(), self.s(26)), s, 19, col,
                      Qt.AlignLeft | Qt.AlignVCenter)
            y += self.s(26)
        self._toggle = QRectF(r.left(), r.bottom() - self.s(32), r.width(), self.s(32))
        p.setPen(QPen(theme.FRAME, self.s(1.5)))
        p.setBrush(theme.BG)
        p.drawRoundedRect(self._toggle, self.s(6), self.s(6))
        self.text(p, self._toggle, "Overlay on / off  (P)", 18, theme.TEXT_DIM, Qt.AlignCenter)

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            ev.ignore()
            return
        for rr, band in self._buttons:
            if rr.contains(ev.pos()):
                self.hub.set_band(band)
                return
        if self._toggle.contains(ev.pos()) and self.on_toggle_overlay:
            self.on_toggle_overlay()
