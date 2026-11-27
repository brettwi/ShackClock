"""Live DX cluster spots. Click a row to make it the DX target; click the header to
toggle between all bands and the selected propagation band."""
from __future__ import annotations

from PyQt5.QtCore import QRectF, Qt

from .. import theme
from .base import Panel


class SpotsPanel(Panel):
    title = "DX Cluster"

    def __init__(self, hub, parent=None):
        super().__init__(hub, parent)
        self.filter_band = False
        self._rows: list[tuple[QRectF, object]] = []
        self._header = QRectF()
        hub.spot_added.connect(lambda _s: self.update())
        hub.cluster_status.connect(lambda _s: self.update())
        hub.band_changed.connect(lambda _b: self.update())
        hub.dx_changed.connect(self.update)
        self.setCursor(Qt.PointingHandCursor)

    def _visible(self):
        hub = self.hub
        if self.filter_band:
            return [s for s in hub.spots if s.band == hub.band]
        return list(hub.spots)

    def paint_body(self, p, r):
        hub = self.hub
        cols = [("UTC", 0.0, Qt.AlignLeft), ("kHz", 0.09, Qt.AlignRight),
                ("DX", 0.25, Qt.AlignLeft), ("Entity", 0.44, Qt.AlignLeft),
                ("Spotter", 0.70, Qt.AlignLeft), ("", 0.87, Qt.AlignLeft)]
        hdr_h = self.s(28)
        self._header = QRectF(r.left(), r.top(), r.width(), hdr_h)
        for i, (name, x, al) in enumerate(cols[:-1]):
            w = (cols[i + 1][1] - x) * r.width() - self.s(10)
            self.text(p, QRectF(r.left() + x * r.width(), r.top(), w, hdr_h), name, 19,
                      theme.LABEL, al | Qt.AlignVCenter, True)
        filt = f"[{hub.band} only]" if self.filter_band else "[all bands]"
        self.text(p, self._header, filt, 17, theme.TITLE, Qt.AlignRight | Qt.AlignVCenter)

        foot_h = self.s(26)
        area = QRectF(r.left(), r.top() + hdr_h, r.width(), r.height() - hdr_h - foot_h)
        rh = self.s(31)
        n = int(area.height() // rh)
        self._rows = []
        sel = hub.dx.spot if hub.dx else None
        for k, s in enumerate(self._visible()[:n]):
            rr = QRectF(area.left(), area.top() + k * rh, area.width(), rh)
            if s is sel:
                p.fillRect(rr, theme.DX_COLOR.darker(500))
            elif k % 2:
                p.fillRect(rr, theme.BG.lighter(130) if theme.BG.lightness() else
                           theme.FRAME.darker(560))
            col = theme.BAND_COLORS.get(s.band, theme.TEXT_DIM)
            ent = hub.cty.lookup(s.dx)
            vals = [f"{s.time_utc}", f"{s.freq_khz:,.1f}", s.dx, ent.name if ent else "",
                    s.spotter, s.comment]
            colors = [theme.TEXT_DIM, col, theme.TEXT, theme.TEXT_DIM, theme.TEXT_DIM,
                      theme.LABEL]
            sizes = [21, 23, 24, 20, 20, 18]
            for i, (name, x, al) in enumerate(cols):
                end = cols[i + 1][1] if i + 1 < len(cols) else 1.0
                cell = QRectF(r.left() + x * r.width(), rr.top(),
                              (end - x) * r.width() - self.s(10), rh)
                p.setFont(theme.font(self.s(sizes[i]), i == 2))
                txt = p.fontMetrics().elidedText(vals[i], Qt.ElideRight, int(cell.width()))
                p.setPen(colors[i])
                p.drawText(cell, int(al | Qt.AlignVCenter), txt)
            self._rows.append((rr, s))

        foot = QRectF(r.left(), r.bottom() - foot_h, r.width(), foot_h)
        state = hub.cluster_state
        col = theme.GOOD if ":" in state and "retry" not in state else theme.FAIR
        self.text(p, foot, f"{state}", 17, col, Qt.AlignLeft | Qt.AlignVCenter)
        self.text(p, foot, f"{len(hub.spots)} spots", 17, theme.TEXT_DIM,
                  Qt.AlignRight | Qt.AlignVCenter)

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            ev.ignore()
            return
        pos = ev.pos()
        if self._header.contains(pos):
            self.filter_band = not self.filter_band
            self.update()
            return
        for rr, spot in self._rows:
            if rr.contains(pos):
                self.hub.select_spot(spot)
                return
