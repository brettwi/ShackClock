"""NCDXF/IBP beacon schedule: who is transmitting on each band now, and who is next."""
from __future__ import annotations

from datetime import datetime, timezone

from PyQt5.QtCore import QRectF, Qt

from .. import theme
from ..services import beacons as B
from .base import Panel


class BeaconPanel(Panel):
    title = "NCDXF Beacons"

    def __init__(self, hub, parent=None):
        super().__init__(hub, parent)
        self.now = datetime.now(timezone.utc)
        hub.tick.connect(self._tick)

    def _tick(self, now):
        self.now = now
        self.update()

    def paint_body(self, p, r):
        slot, left = B.slot_info(self.now)
        bar = QRectF(r.left(), r.bottom() - self.s(26), r.width(), self.s(26))
        rows = QRectF(r.left(), r.top(), r.width(), r.height() - bar.height() - self.s(6))
        hdr_h = self.s(24)
        hdr = QRectF(rows.left(), rows.top(), rows.width(), hdr_h)
        self.text(p, hdr, "MHz", 18, theme.LABEL, Qt.AlignLeft | Qt.AlignVCenter, True)
        self.text(p, hdr.adjusted(rows.width() * 0.25, 0, 0, 0), "Now", 18, theme.LABEL,
                  Qt.AlignLeft | Qt.AlignVCenter, True)
        self.text(p, hdr, "Next", 18, theme.LABEL, Qt.AlignRight | Qt.AlignVCenter, True)
        rh = (rows.height() - hdr_h) / len(B.BANDS)
        for b, (name, freq, cur, nxt) in enumerate(B.schedule(self.now)):
            rr = QRectF(rows.left(), rows.top() + hdr_h + b * rh, rows.width(), rh)
            col = theme.BEACON_BAND_COLORS[b]
            top = QRectF(rr.left(), rr.top(), rr.width(), rh * 0.6)
            bot = QRectF(rr.left(), rr.top() + rh * 0.56, rr.width(), rh * 0.42)
            self.text(p, top, f"{freq:.2f}", 20, col, Qt.AlignLeft | Qt.AlignVCenter)
            self.text(p, top.adjusted(rr.width() * 0.25, 0, 0, 0), cur[0], 26, col,
                      Qt.AlignLeft | Qt.AlignVCenter, True)
            self.text(p, top, nxt[0], 20, theme.TEXT_DIM, Qt.AlignRight | Qt.AlignVCenter)
            self.text(p, bot.adjusted(rr.width() * 0.25, 0, 0, 0), cur[1], 16, theme.TEXT_DIM,
                      Qt.AlignLeft | Qt.AlignVCenter)
        # Slot progress bar: 10 s per beacon.
        p.fillRect(bar, theme.CLOSED.darker(250))
        done = (B.SLOT_S - left) / B.SLOT_S
        p.fillRect(QRectF(bar.left(), bar.top(), bar.width() * done, bar.height()),
                   theme.TITLE.darker(160))
        self.text(p, bar, f"slot {slot + 1}/18   next in {left:.0f} s", 17, theme.TEXT,
                  Qt.AlignCenter)
