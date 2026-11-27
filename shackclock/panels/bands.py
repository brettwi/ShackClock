"""HF band conditions 160-10 m: classic Day/Night rating plus 'now' world coverage."""
from __future__ import annotations

from PyQt5.QtCore import QRectF, Qt

from .. import theme
from ..services.propagation import BAND_ORDER
from .base import Panel

RATING_COLORS = {"Good": theme.GOOD, "Fair": theme.FAIR, "Poor": theme.POOR,
                 "Closed": theme.CLOSED}


class BandsPanel(Panel):
    title = "HF Band Conditions"

    def __init__(self, hub, parent=None):
        super().__init__(hub, parent)
        hub.prop_changed.connect(self.update)
        hub.band_changed.connect(lambda _b: self.update())

    def paint_body(self, p, r):
        hub = self.hub
        cols = [0.0, 0.22, 0.47, 0.72, 1.0]
        hdr_h = self.s(26)

        def cell(i, row_rect):
            return QRectF(r.left() + cols[i] * r.width(), row_rect.top(),
                          (cols[i + 1] - cols[i]) * r.width(), row_rect.height())

        hdr = QRectF(r.left(), r.top(), r.width(), hdr_h)
        for i, name in enumerate(("Band", "Day", "Night", "Now")):
            self.text(p, cell(i, hdr), name, 19, theme.LABEL, Qt.AlignCenter, bold=True)
        rh = (r.height() - hdr_h) / len(BAND_ORDER)
        for k, band in enumerate(BAND_ORDER):
            rr = QRectF(r.left(), r.top() + hdr_h + k * rh, r.width(), rh)
            if band == hub.band:
                p.fillRect(rr, theme.SELECT.darker(400))
            self.text(p, cell(0, rr), band, 22, theme.BAND_COLORS[band], Qt.AlignCenter, True)
            dn = hub.band_daynight.get(band)
            for i, rating in ((1, dn[0] if dn else "--"), (2, dn[1] if dn else "--")):
                self.text(p, cell(i, rr), rating, 21, RATING_COLORS.get(rating, theme.TEXT_DIM),
                          Qt.AlignCenter, True)
            now = hub.band_now.get(band)
            c = cell(3, rr).adjusted(self.s(4), rh * 0.22, -self.s(4), -rh * 0.22)
            if now is not None:
                p.fillRect(c, theme.CLOSED.darker(250))
                frac = min(1.0, now / 40.0)  # 40% of the globe open = full bar
                p.fillRect(QRectF(c.left(), c.top(), c.width() * frac, c.height()),
                           theme.reliability_color(min(100, 30 + now * 1.6)))
                self.text(p, c, f"{now:.0f}%", 16, theme.TEXT, Qt.AlignCenter, True)
