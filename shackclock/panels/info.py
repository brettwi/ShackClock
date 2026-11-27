"""DE (home station) and DX (selected target) info panels."""
from __future__ import annotations

from datetime import datetime, timezone

from PyQt5.QtCore import QRectF, Qt

from .. import astro, theme
from ..geo import distance_bearing, format_latlon, latlon_to_grid
from .base import Panel


def _countdown(delta_s: float) -> str:
    m = int(delta_s // 60)
    return f"{m // 60}h {m % 60:02d}m"


class DEPanel(Panel):
    def __init__(self, hub, parent=None):
        super().__init__(hub, parent)
        self.now = datetime.now(timezone.utc)
        hub.tick.connect(self._tick)

    def _tick(self, now):
        self.now = now
        if now.second % 5 == 0:
            self.update()

    def paint_body(self, p, r):
        hub = self.hub
        row = self.s(40)
        y = r.top()

        def line(label, value, px=28, color=theme.TEXT, h=row):
            nonlocal y
            rr = QRectF(r.left(), y, r.width(), h)
            if label:
                self.text(p, rr, label, 22, theme.LABEL, Qt.AlignLeft | Qt.AlignVCenter)
            self.text(p, rr, value, px, color, Qt.AlignRight | Qt.AlignVCenter)
            y += h

        hdr = QRectF(r.left(), y, r.width(), self.s(56))
        self.text(p, hdr, "DE:", 40, theme.DE_COLOR, Qt.AlignLeft | Qt.AlignVCenter, bold=True)
        self.text(p, hdr, hub.callsign, 40, theme.DE_COLOR, Qt.AlignRight | Qt.AlignVCenter,
                  bold=True)
        y += self.s(60)
        line("Grid", hub.grid, 32, theme.TEXT)
        line("Lat/Lon", format_latlon(hub.lat, hub.lon), 26)
        line("", hub.cfg["station"].get("place", ""), 20, theme.TEXT_DIM, self.s(30))
        y += self.s(8)

        now = self.now
        rise, set_ = astro.sun_rise_set(hub.lat, hub.lon, hub.local_now(now))
        nrise, nset = astro.next_sun_events(hub.lat, hub.lon, now)
        elev = astro.solar_elevation(hub.lat, hub.lon, now)

        def fmt(t):
            if t is None:
                return "--"
            return f"{t:%H:%M}Z  {hub.local_now(t):%H:%M}"

        line("Sunrise", fmt(rise), 28, theme.FAIR)
        line("Sunset", fmt(set_), 28, theme.DE_COLOR)
        nxt = []
        if nrise:
            nxt.append((nrise, "Rise"))
        if nset:
            nxt.append((nset, "Set"))
        if nxt:
            t, what = min(nxt)
            line(f"{what} in", _countdown((t - now).total_seconds()), 26)
        line("Sun elev.", f"{elev:+.1f}°", 26, theme.FAIR if elev > 0 else theme.TEXT_DIM)


class DXPanel(Panel):
    title = ""

    def __init__(self, hub, parent=None):
        super().__init__(hub, parent)
        hub.dx_changed.connect(self.update)
        hub.tick.connect(lambda now: self.update() if now.second == 0 else None)

    def paint_body(self, p, r):
        hub = self.hub
        dx = hub.dx
        hdr = QRectF(r.left(), r.top(), r.width(), self.s(56))
        self.text(p, hdr, "DX:", 40, theme.DX_COLOR, Qt.AlignLeft | Qt.AlignVCenter, bold=True)
        if dx is None:
            self.text(p, r.adjusted(0, self.s(70), 0, 0),
                      "Click a spot or a point\non the map to set\nthe DX target",
                      24, theme.TEXT_DIM, Qt.AlignHCenter | Qt.AlignTop)
            return
        # Callsign sized to fit.
        px = 40
        while px > 18:
            p.setFont(theme.font(self.s(px), True))
            if p.fontMetrics().horizontalAdvance(dx.label) < r.width() - self.s(80):
                break
            px -= 2
        self.text(p, hdr, dx.label, px, theme.DX_COLOR, Qt.AlignRight | Qt.AlignVCenter, True)
        y = r.top() + self.s(60)
        row = self.s(36)

        def line(label, value, px=26, color=theme.TEXT):
            nonlocal y
            rr = QRectF(r.left(), y, r.width(), row)
            self.text(p, rr, label, 21, theme.LABEL, Qt.AlignLeft | Qt.AlignVCenter)
            self.text(p, rr, value, px, color, Qt.AlignRight | Qt.AlignVCenter)
            y += row

        if dx.entity:
            line("Entity", dx.entity[:24], 24)
        dist, brg = distance_bearing(hub.lat, hub.lon, dx.lat, dx.lon)
        line("Grid", latlon_to_grid(dx.lat, dx.lon, 4) + "  (approx.)" if dx.spot else
             latlon_to_grid(dx.lat, dx.lon, 6), 24)
        line("Short path", f"{brg:.0f}°   {hub.fmt_dist(dist)}", 26, theme.DX_COLOR)
        line("Long path", f"{(brg + 180) % 360:.0f}°   {hub.fmt_dist(40030 - dist)}", 24,
             theme.TEXT_DIM)
        now = datetime.now(timezone.utc)
        rise, set_ = astro.sun_rise_set(dx.lat, dx.lon, now)
        line("Sun rise/set",
             f"{rise:%H:%M}Z  {set_:%H:%M}Z" if rise and set_ else "polar", 24)
        if dx.spot:
            s = dx.spot
            line("Freq", f"{s.freq_khz:,.1f} kHz  {s.band}", 24,
                 theme.BAND_COLORS.get(s.band, theme.TEXT))
            line("Spotted", f"{s.time_utc[:2]}:{s.time_utc[2:]}Z by {s.spotter}", 22)
